// Elenco delle partite e finestra per correggerle.
import { readOnly, screenshotUrl, send } from '../data.js';
import { card, el, table } from '../dom.js';
import * as format from '../format.js';
import { t, translated } from '../i18n.js';
import { filterOthers, isRanked, isWin, players, SQUAD_SIZE, VICTORY } from '../stats.js';
import { placeBadge, playedOn, resultBadge } from './overview.js';

// Una riga ricavata dai totali ufficiali, con le chiavi usate dalla tabella
const officialRow = (record, name) => ({
  id: record.id, date: record.date, time: record.time, mode: record.mode, official: record,
  p1_name: name, p1_kills: record.kills,
});
const dayOf = ({ date, official }) => date ?? official?.until.slice(0, 10) ?? '';

// filters.multiplayer: al posto della posizione c'è il risultato, e non ci sono i totali di squadra.
// filters.rankedPoints: gli RP dell'utente per id della partita, in una colonna in più
export function matchList({ matches, savedMatches, others, filters, config, issues, columns, refresh }) {
  const { multiplayer } = filters;
  const rows = [...matches, ...filterOthers(others, filters).map((record) => officialRow(record, config.nickname))]
    .sort((a, b) => `${dayOf(b)}${b.time}`.localeCompare(`${dayOf(a)}${a.time}`));
  // Si corregge la partita salvata, con i nickname del gioco e non i soprannomi
  const edit = ({ id }) => editMatch(savedMatches.find((match) => match.id === id), { issues, columns, refresh });
  const wrong = (match, key) => (issues[match.id] ?? []).some(({ field }) => field === key);
  const column = (key, label, show, options) => ({
    label, get: (match) => match[key], show: (value) => (value === null ? '–' : show(value)),
    cellClass: (match) => (wrong(match, key) ? 'wrong' : ''), ...options,
  });
  return card(t('Partite'), readOnly
    ? t('Dalla più recente. Clicca un’intestazione per ordinare. Le partite senza screenshot vengono dai totali ufficiali: si conoscono solo i tuoi dati, e quelle giocate fra due letture restano insieme.')
    : t('Dalla più recente. Clicca un’intestazione per ordinare, una riga per vedere lo screenshot e correggere i dati. Le partite senza screenshot vengono dai totali ufficiali: si conoscono solo i tuoi dati, e quelle giocate fra due letture restano insieme.'),
  table([
    { label: t('Data'), text: true, get: dayOf, show: (_, match) => playedOn(match) },
    column('time', t('Ora'), format.hour, { text: true }),
    ...(filters.showMode ?? filters.otherModes ? [column('mode', t('Modalità'), (value) => value, { text: true })] : []),
    multiplayer ? {
      label: t('Risultato'), get: (match) => (match.official ? match.official.wins / match.official.matches : Number(isWin(match))),
      cellClass: (match) => (wrong(match, 'outcome') ? 'wrong' : ''),
      show: (_, match) => (match.official ? resultBadge(match.official) : outcomeBadge(match.outcome)),
    } : {
      label: t('Posizione'), get: (match) => match.placement, cellClass: (match) => (wrong(match, 'placement') ? 'wrong' : ''),
      // Con le altre modalità ci sono anche partite multiplayer, che hanno il risultato al posto della posizione
      show: (value, { official, outcome }) => {
        if (official) return resultBadge(official);
        return outcome ? outcomeBadge(outcome) : placeBadge(value);
      },
    },
    // Nelle ranked, gli RP dell'utente in ogni partita
    ...(filters.rankedPoints ? [{
      label: 'RP', get: (match) => filters.rankedPoints.get(match.id), show: format.signed, best: 'max',
    }] : []),
    column('duration', t('Durata'), (value) => value),
    ...(multiplayer ? [column('map', t('Mappa'), (value) => value, { text: true })] : [
      column('squad_kills', t('Kill squadra'), format.whole, { best: 'max' }),
      column('squad_damage', t('Danni squadra'), format.whole, { best: 'max' }),
    ]),
    {
      label: t('Giocatori (kill)'), text: true,
      get: (match) => players(match).map(({ name }) => name).join(', '),
      show: (_, match) => el('span', { class: 'chips' }, players(match).map(({ name, kills }) => el('span', {},
        name, el('b', {}, kills ?? '?'))), match.official ? el('small', {}, ownFigures(match.official)) : null),
    },
    { label: t('Verifica'), text: true, get: (match) => match.check ?? '', show: (_, match) => checkLabel(match) },
  ], rows, {
    id: 'partite', onRowClick: readOnly ? null : edit, canClick: ({ official }) => !official,
  }));
}

export const outcomeBadge = (outcome) => (outcome
  ? el('span', { class: `place ${outcome === VICTORY ? 'first' : ''}` }, outcome === VICTORY ? t('Vinta') : t('Persa'))
  : el('span', { class: 'place' }, '–'));

const ownFigures =({ deaths, assists, score }) => t('{deaths} morti, {assists} assist, {score} punti · senza screenshot', {
  deaths: format.whole(deaths), assists: format.whole(assists), score: format.whole(score),
});

function checkLabel(match) {
  if (match.official) return '–';
  return match.check === 'OK'
    ? el('span', { class: 'ok' }, '✓ OK')
    : el('span', { class: 'badge', title: translated(match.check ?? '') }, t('⚠ Da controllare'));
}

export function editMatch(match, { issues, columns, refresh }) {
  const found = issues[match.id] ?? [];
  const inputs = new Map();
  const error = el('p', { role: 'alert' });

  const field = (column, label) => {
    const input = el('input', {
      value: String(match[column.key] ?? ''), inputmode: column.kind === 'number' ? 'numeric' : 'text',
    });
    inputs.set(column.key, input);
    return el('label', { class: found.some((issue) => issue.field === column.key) ? 'wrong' : '' }, label, input);
  };
  const group = (title, group_, label = (column) => column.label) => el('fieldset', {},
    el('legend', {}, title), el('div', { class: 'fields' }, group_.map((c) => field(c, translated(label(c))))));

  const editable = columns.filter((column) => column.editable && column.key !== 'confirmed');
  const slots = Array.from({ length: SQUAD_SIZE[match.mode] ?? 4 }, (_, i) => i + 1);
  const playerGroup = (slot) => group(slot === 1 ? t('I tuoi dati') : t('Compagno {n}', { n: slot - 1 }),
    editable.filter(({ key }) => key.startsWith(`p${slot}_`)),
    ({ short }) => short);

  const save = async (extra = {}) => {
    const values = Object.fromEntries([...inputs].map(([key, input]) => [key, input.value]));
    try {
      await send('match', { id: match.id, values: { ...values, ...extra } });
      dialog.close();
      await refresh();
    } catch (problem) {
      error.textContent = translated(problem.message);
    }
  };

  const dialog = el('dialog', { onclose: () => dialog.remove() },
    el('h2', {}, `${match.file} – ${format.date(match.date)}, ${format.hour(match.time)}`),
    found.length ? el('ul', {}, found.map(({ message }) => el('li', {}, translated(message)))) : null,
    el('img', { src: screenshotUrl(match.id), alt: t('Screenshot della partita'), loading: 'lazy', onerror: noScreenshot }),
    el('form', { onsubmit: (event) => { event.preventDefault(); save(); } },
      // Gli RP ricevuti servono solo nelle ranked
      group(t('Partita'), editable.filter(({ key }) => !/^p\d_/.test(key) && (key !== 'ranked_points' || isRanked(match)))),
      slots.map(playerGroup),
      error,
      el('div', { class: 'actions' },
        el('button', { class: 'primary' }, t('Salva')),
        found.length ? el('button', { type: 'button', onclick: () => save({ confirmed: 'Sì' }) }, t('Salva e conferma così')) : null,
        el('button', { type: 'button', onclick: () => dialog.close() }, t('Annulla')))));
  document.body.append(dialog);
  dialog.showModal();
}

// Succede con le partite recuperate dal foglio, che contiene solo i dati
function noScreenshot({ target }) {
  target.replaceWith(el('p', { class: 'note' }, t('Lo screenshot di questa partita non è su questo PC.')));
}
