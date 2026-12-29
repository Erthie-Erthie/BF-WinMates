"""Sincronizzazione delle partite con il foglio Google."""
from .checks import find_issues, summary
from .columns import EDITABLE, parse_value
from .duplicates import fill_missing, find_same, merge_duplicates
from .sheet_backup import (
    ALIASES, NICKNAMES, OFFICIAL, OTHER_MATCHES, RANKED_POINTS, SETTINGS, sync_aliases, sync_nicknames, sync_official,
    sync_other_matches, sync_ranked_points, sync_settings)
from .sheet_client import MATCHES


def synchronize(client, storage, nickname, restore=False, teammate_damage=False):
    """Allinea tutte le tabelle del foglio. Restituisce quante partite ha ripristinato."""
    remote = client.read([MATCHES, NICKNAMES, ALIASES, RANKED_POINTS, OTHER_MATCHES, OFFICIAL, SETTINGS])
    sync_nicknames(client, storage, remote[NICKNAMES.name])
    sync_aliases(client, storage, remote[ALIASES.name])
    sync_ranked_points(client, storage, remote[RANKED_POINTS.name])
    restored = _sync_matches(client, storage, nickname, remote[MATCHES.name], restore)
    sync_other_matches(client, storage, nickname, remote[OTHER_MATCHES.name])
    sync_official(client, storage, remote[OFFICIAL.name])
    sync_settings(client, teammate_damage, remote[SETTINGS.name])
    return restored


def _sync_matches(client, storage, nickname, remote, restore):
    """Riporta qui le correzioni fatte nel foglio, poi aggiorna il foglio.

    Con restore aggiunge anche le partite che sono solo nel foglio. Restituisce quante.
    """
    _link_same_matches(remote, storage)
    copies = _absorb_copies(remote, storage)
    for match_id in copies:
        del remote[match_id]
    restored = _restore_missing(remote, storage) if restore else set()
    base = storage.synced()
    for match in storage.matches():
        row = remote.get(match["id"])
        if row is None:
            continue
        if match["id"] in base:
            merged = merge(match, base[match["id"]], row)
        else:       # riga scritta da un altro PC: può contenere correzioni che qui mancano
            merged = merge(match, match, {key: text for key, text in row.items() if text != ""})
        if merged != match:
            storage.save_match(merged)

    merged_ids = merge_duplicates(storage)      # una correzione o il ripristino può rivelarne altre
    copies |= merged_ids & remote.keys()

    saved = storage.matches()
    matches = with_check(saved, find_issues(saved, nickname))
    client.write_changes(MATCHES, matches, remote, copies)
    storage.mark_synced(matches)
    return len(restored - merged_ids)


def _link_same_matches(remote, storage):
    """Se il foglio ha già una partita con un altro id, si usa quello invece di ripeterla."""
    local_ids = {match["id"] for match in storage.matches()}
    others = [merge({"id": key}, {}, row) for key, row in remote.items()
              if key not in local_ids]
    for match in storage.matches():
        same = find_same(match, others) if match["id"] not in remote else None
        if same:
            storage.change_id(match["id"], same["id"])
            others.remove(same)


def _absorb_copies(remote, storage):
    """Righe del foglio che ripetono una partita già salvata qui con un altro id.

    Restituisce i loro id, dopo averne preso i dati che qui mancano.
    """
    matches = storage.matches()
    local_ids = {match["id"] for match in matches}
    copies = set()
    for match_id, row in remote.items():
        copy = merge({"id": match_id}, {}, row) if match_id not in local_ids else None
        original = find_same(copy, matches) if copy else None
        if original:
            fill_missing(original, copy)
            storage.save_match(original)
            copies.add(match_id)
    return copies


def _restore_missing(remote, storage):
    """Ricrea le partite presenti solo nel foglio. Restituisce i loro id."""
    known = {match["id"] for match in storage.matches()}
    missing = [row for match_id, row in remote.items() if match_id not in known]
    for row in missing:      # le colonne che non si correggono a mano non passano da merge
        kept = {key: row[key] for key in ("file", "foreign_names") if row.get(key)}
        storage.save_match(merge({"id": row["id"], "file": None, **kept}, {}, row))
    return {row["id"] for row in missing}


def merge(local, base, remote):
    """Vince chi ha modificato il valore; se l'hanno fatto entrambi, vince il programma."""
    merged = dict(local)
    for column in EDITABLE:
        key = column.key
        if key not in remote or local.get(key) != base.get(key):
            continue
        try:
            merged[key] = parse_value(key, remote[key])
        except ValueError:
            pass        # testo in una colonna numerica: si tiene il valore valido
    return merged


def with_check(matches, issues):
    """Partite con la colonna "Verifica" calcolata dai problemi trovati (checks.find_issues)."""
    return [{**match, "check": summary(issues.get(match["id"], []))} for match in matches]
