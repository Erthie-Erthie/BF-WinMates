// La squadra: si sceglie chi c'era e si vede come va e chi fa cosa; le squadre più giocate sono in un elenco a
// scomparsa. Sotto, gli stessi valori per la squadra migliore.
// Si scelgono le persone e non le combinazioni, che crescono troppo in fretta.
import { donut } from '../charts.js';
import { card, el, table } from '../dom.js';
import * as format from '../format.js';
import { t } from '../i18n.js';
import { bestSquad, contributions, FREQUENT_MATCHES, players, SQUAD_SIZE, squad, teams } from '../stats.js';
import { comparison, tile } from '../tiles.js';
import { damageColumns, damageNote } from './damage.js';

const TOP_SQUADS = 8;
const COLORS = ['s1', 's2', 's3', 's4'];

// Le voci che contano per una squadra: danni e posizione media dicono quasi le stesse cose.
// count: il numero effettivo, scritto fra parentesi dopo la percentuale
const KEY_RESULTS = [
  { label: t('Vittorie'), field: 'winRate', count: 'wins', show: format.percent, icon: 'trophy' },
  { label: 'Top 3', field: 'top3Rate', count: 'top3', show: format.percent, icon: 'podium' },
  { label: t('Media kill di squadra'), field: 'squadKills', show: format.decimal, icon: 'kills' },
];
const withCount = ({ field, count, show }, row) => [show(row[field]), count ? el('small', { class: 'count' }, `(${row[count]})`) : null];

// La scelta resta la stessa quando la pagina si ridisegna
let picked = [];
let listOpen = false;

const byName = (a, b) => a.localeCompare(b);
const keyOf = (names) => [...names].sort(byName).join('\n');
// "A", "A e B", "A, B e C"
const together = (names) => (names.length > 1
  ? t('{list} e {last}', { list: names.slice(0, -1).join(', '), last: names.at(-1) }) : names.join(''));

// mates: i teammates abituali; mine: le medie dell'utente con chiunque
export function squads(me, mates, matches, mine) {
  // I posti oltre all'utente: 3 in Quad, 1 in Duo, 2 in Trio
  const slots = (SQUAD_SIZE[matches[0]?.mode] ?? Math.max(...matches.map((match) => players(match).length))) - 1;
  const names = [...mates].sort((a, b) => b.matches - a.matches).map(({ name }) => name);
  const frequent = teams(me, matches, new Set(names))
    .filter((team) => team.matches >= FREQUENT_MATCHES).slice(0, TOP_SQUADS);
  const picker = el('div', { class: 'toggles', role: 'group', 'aria-label': t('Chi c’era in squadra') });
  const head = el('div', { class: 'squad-head' });
  const result = el('div', { class: 'stack' });
  const list = el('div');
  const mostPlayed = el('details', { class: 'most-played', open: listOpen, ontoggle: () => { listOpen = mostPlayed.open; } },
    el('summary', {}, t('Le squadre più giocate')),
    el('p', { class: 'note' }, t('Quelle con almeno {n} partite. Ogni riga conta tutte le partite in cui c’erano quei teammates, quindi le righe possono condividere delle partite. La riga in alto è la tua media con chiunque. Clicca una riga per sceglierla come squadra.', { n: FREQUENT_MATCHES })),
    list);
  const chosen = card(t('La tua squadra'), t('Scegli chi c’era insieme a te: contano tutte le partite in cui c’erano tutti quelli scelti, chiunque fosse negli altri posti. Il numero accanto a ogni nome dice quante partite restano aggiungendolo. ▲ e ▼ confrontano la squadra con la tua media con chiunque; K/D e KDA della squadra, con quelli delle altre squadre.'), head, mostPlayed, result);
  chosen.classList.add('squad');

  function pick(choice) {
    picked = [...choice].sort(byName);
    const current = squad(me, matches, picked);
    picker.replaceChildren(el('span', {}, t('Tu +')), ...names.map((name) => chip(name, current)));
    head.replaceChildren(el('div', { class: 'stack' }, picker,
      picked.length ? el('h3', {}, together([t('Tu'), ...picked])) : null), ...(picked.length ? [totals(current, otherSquads(me, matches, current))] : []));
    result.replaceChildren(...(picked.length ? squadResult(me, current, mine)
      : [el('p', { class: 'note' }, t('Scegli almeno un teammate.'))]));
    list.replaceChildren(squadTable(frequent, mine, (row) => pick(row.others)));
  }

  function chip(name, current) {
    const isPicked = picked.includes(name);
    // Con un solo posto (Duo) un nome nuovo prende il posto di quello di prima
    const kept = slots > 1 ? picked : [];
    const count = isPicked ? current.matches : squad(me, matches, [...kept, name]).matches;
    const isFull = !isPicked && slots > 1 && picked.length >= slots;
    const button = el('button', {
      type: 'button', 'aria-pressed': String(isPicked), disabled: !isPicked && (isFull || !count),
      onclick: () => pick(isPicked ? picked.filter((other) => other !== name) : [...kept, name]),
    }, name, isFull ? null : el('small', {}, ` ${count}`));
    if (button.disabled) button.title = isFull ? t('La squadra è completa') : t('Mai in squadra con quelli scelti');
    return button;
  }

  // La scelta di prima, se ha ancora partite; altrimenti la squadra più giocata
  const isValid = picked.length && picked.every((name) => names.includes(name)) && squad(me, matches, picked).matches;
  pick(isValid ? picked : (frequent[0]?.others ?? names.slice(0, 1)));
  return el('div', { class: 'stack' }, chosen, bestCard(me, matches, bestSquad(me, matches, new Set(names), slots, mine), mine));
}

// Gli stessi valori della squadra scelta, per quella con i risultati migliori
function bestCard(me, matches, best, mine) {
  const section = card(t('La tua miglior squadra'), t('Quella con la media di kill di squadra e la percentuale di vittorie più alte, fra le squadre con almeno {n} partite. Si guardano prima le squadre al completo e, solo se non ce ne sono, quelle con un teammate in meno. Si sommano le posizioni nelle due classifiche; a parità contano le kill. Chi ha poche partite viene avvicinato alla tua media.', { n: FREQUENT_MATCHES }),
    ...(best ? [
      el('div', { class: 'squad-head' }, el('h3', {}, together([t('Tu'), ...best.others])), totals(best, otherSquads(me, matches, best))),
      el('div', { class: 'stack' }, squadResult(me, best, mine, 'squadra-migliore-giocatori')),
    ] : [el('p', { class: 'note' }, t('In questo periodo nessuna squadra ha almeno {n} partite.', { n: FREQUENT_MATCHES }))]));
  section.classList.add('squad');
  return section;
}

// Le partite dell'utente con le altre squadre: quelle in cui non c'erano tutti quelli di "current"
function otherSquads(me, matches, current) {
  const inSquad = new Set(current.games.map(({ match }) => match));
  return squad(me, matches.filter((match) => !inSquad.has(match)), []);
}

// I totali di tutta la squadra nelle partite scelte. K/D e KDA con "(▲ 12%)": lo scarto da quelli delle altre
// squadre, cioè delle partite dell'utente senza tutti quelli scelti
function totals(current, rest) {
  const { matches, squadKillsTotal, squadDeathsTotal } = current;
  const figure = (value, label, change = null) => el('div', {}, el('strong', {}, value, change), el('span', {}, label));
  const ratio = (field, label) => figure(format.ratio(current[field]), label,
    rest.matches ? comparison(current[field] / rest[field], 1, { show: format.percent, inline: true }) : null);
  return el('div', { class: 'figures squad-totals' },
    figure(format.whole(matches), matches === 1 ? t('partita giocata') : t('partite giocate')),
    figure(format.whole(squadKillsTotal), t('kill della squadra')),
    figure(format.whole(squadDeathsTotal), t('morti della squadra')),
    ratio('squadKillDeath', t('K/D della squadra')),
    ratio('squadKda', t('KDA della squadra')));
}

function squadResult(me, current, mine, tableId = 'squadra-giocatori') {
  const members = [me, ...current.others];
  // Il colore segue il giocatore, uguale nei due grafici; l'ordine va dal valore più alto, con "Altri" in fondo
  const share = (title, field, total) => el('div', {}, el('h3', {}, title),
    donut(contributions(current.games, members, field)
      .map(({ name, value }, i) => ({ label: name ?? t('Altri'), value, color: name ? COLORS[i] : 'others' }))
      .filter(({ color, value }) => color !== 'others' || value > 0)     // "Altri" solo se qualcuno ha riempito la squadra
      .sort((a, b) => (a.color === 'others') - (b.color === 'others') || (b.value || 0) - (a.value || 0)),
    { format: format.decimal, total }));
  const people = members.map((name) => ({ name, ...squad(name, current.games.map(({ match }) => match), []) }));
  return [
    el('div', { class: 'tiles' }, KEY_RESULTS.map((result) => tile({
      icon: result.icon, label: result.label, value: withCount(result, current),
      comparison: versusUsual(current[result.field], mine[result.field], result.show),
    }))),
    el('div', { class: 'grid' },
      share(t('Chi fa le kill'), 'kills', t('kill a partita')),
      share(t('Chi fa gli assist'), 'assists', t('assist a partita'))),
    el('details', {}, el('summary', {}, t('Tutti i numeri dei giocatori')), table([
      { label: t('Giocatore'), text: true, get: (row) => row.name },
      { label: t('Kill'), get: (row) => row.kills, show: format.decimal, best: 'max' },
      { label: t('Assist'), get: (row) => row.assists, show: format.decimal, best: 'max' },
      { label: t('Morti'), get: (row) => row.deaths, show: format.decimal, best: 'min' },
      { label: 'K/D', get: (row) => row.killDeath, show: format.ratio, best: 'max' },
      { label: 'KDA', get: (row) => row.kda, show: format.ratio, best: 'max' },
      { label: t('Punteggio'), get: (row) => row.score, show: format.whole, best: 'max' },
      ...damageColumns(),
    ], people, { id: tableId }), damageNote(people)),
  ];
}

function versusUsual(value, usual, show) {
  const shownUsual = show(usual);
  let text;
  if (show(value) === shownUsual) text = t('uguale alla tua media ({value})', { value: shownUsual });
  else if (value > usual) text = t('sopra la tua media ({value})', { value: shownUsual });
  else text = t('sotto la tua media ({value})', { value: shownUsual });
  return comparison(value, usual, { show, text });
}

function squadTable(rows, mine, onRowClick) {
  if (!rows.length) {
    return el('p', { class: 'note' }, t('In questo periodo nessuna squadra ha almeno {n} partite.', { n: FREQUENT_MATCHES }));
  }
  const usual = { ...mine, others: [t('chiunque')], isUsual: true };
  const selected = rows.find(({ others }) => keyOf(others) === keyOf(picked));
  return el('div', { class: 'ranking teams' }, table([
    {
      label: t('Tu con'), text: true, get: (row) => together(row.others),
      show: (label, row) => [label, el('small', {}, format.matchCount(row.matches))],
    },
    ...KEY_RESULTS.map((result) => ({
      label: result.label, get: (row) => row[result.field],
      show: (value, row) => [...withCount(result, row),
        row.isUsual ? null : comparison(value, mine[result.field], { show: result.show })],
    })),
  ], rows, { id: 'squadre', selected, onRowClick, pinned: usual }));
}
