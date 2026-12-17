// Scheda Partite: tutte le partite, con le loro scelte della modalità; elenco delle partite e finestra per correggerle.
import { readOnly, screenshotUrl, send } from '../data.js';
import { card, el, table } from '../dom.js';
import * as format from '../format.js';
import { t, translated } from '../i18n.js';
import {
  filterMatches, isRanked, isWin, MULTIPLAYER_MODES, players, RANKED, SCREENSHOT_MODES, SQUAD_SIZE,
} from '../stats.js';
import { matchBadge, playedOn } from './overview.js';
import { rankedSeason } from './ranked.js';

// Le battle royale, ranked comprese ('Solo' come in recorder.mode_label); tutto il resto è multiplayer
const BATTLE_ROYALE = [...SCREENSHOT_MODES, 'Solo', RANKED];
const isBattleRoyale = ({ mode }) => BATTLE_ROYALE.includes(mode);
const CATEGORIES = {
  all: { label: t('Tutte'), keep: () => true },
  br: { label: 'Battle royale', keep: isBattleRoyale },
  mp: { label: t('Multiplayer'), keep: (match) => !isBattleRoyale(match) },
};
const modeOrder = (mode) => [...BATTLE_ROYALE, ...MULTIPLAYER_MODES].indexOf(mode) + 1 || Infinity;
const modesOf = (list) => [...new Set(list.map(({ mode }) => mode).filter(Boolean))]
  .sort((a, b) => modeOrder(a) - modeOrder(b) || a.localeCompare(b));

// Di partenza si vedono tutte le partite; l'ultima scelta resta salvata nel browser
const CATEGORY_KEY = 'matches-category';
const MODE_KEY = 'matches-mode';
const choice = {
  category: Object.hasOwn(CATEGORIES, localStorage.getItem(CATEGORY_KEY)) ? localStorage.getItem(CATEGORY_KEY) : 'all',
  mode: localStorage.getItem(MODE_KEY) ?? '',
};

// Le scelte si aggiungono accanto al periodo; si ridisegna solo l'elenco, che resta figlio di #view (classe "fill")
export function matchesPage(context) {
  const { allMatches, others = [], filters, filterBar } = context;
  const screenshots = filterMatches(allMatches, { days: filters.days });
  const records = filterMatches(others, { days: filters.days });
  // Le modalità di tutte le partite, non solo del periodo: cambiando periodo la scelta non sparisce
  const known = modesOf([...allMatches, ...others]);
  const buttons = el('div', { class: 'segmented', role: 'group', 'aria-label': t('Modalità') });
  const picker = el('select', { onchange: ({ target }) => choose('mode', target.value) });
  filterBar.append(buttons, el('label', {}, t('Modalità'), picker));
  let shown = null;

  function choose(name, value) {
    choice[name] = value;
    if (name === 'category') choice.mode = '';
    localStorage.setItem(CATEGORY_KEY, choice.category);
    localStorage.setItem(MODE_KEY, choice.mode);
    draw();
  }

  function draw() {
    const { keep } = CATEGORIES[choice.category];
    const modes = known.filter((mode) => keep({ mode }));
    if (!modes.includes(choice.mode)) choice.mode = '';
    buttons.replaceChildren(...Object.entries(CATEGORIES).map(([key, { label }]) => el('button', {
      'aria-pressed': String(key === choice.category), onclick: () => choose('category', key),
    }, label)));
    const option = (mode) => el('option', { value: mode }, mode);
    const groups = choice.category === 'all'
      ? ['br', 'mp'].map((key) => [CATEGORIES[key].label, modes.filter((mode) => CATEGORIES[key].keep({ mode }))])
        .filter(([, list]) => list.length).map(([label, list]) => el('optgroup', { label }, list.map(option)))
      : modes.map(option);
    picker.replaceChildren(el('option', { value: '' }, t('Tutte le modalità')), ...groups);
    picker.value = choice.mode;

    const wanted = (match) => (choice.mode ? match.mode === choice.mode : keep(match));
    const [matches, chosenRecords] = [screenshots.filter(wanted), records.filter(wanted)];
    const next = matches.length || chosenRecords.length
      ? matchList({ ...context, matches, others: chosenRecords })
      : el('p', { class: 'empty' }, t('Nessuna partita con questi filtri in questo periodo.'));
    shown?.replaceWith(next);
    shown = next;
  }
  draw();
  return shown;
}

// Una riga ricavata dai totali ufficiali, con le chiavi usate dalla tabella
const officialRow = (record, name) => ({
  id: record.id, date: record.date, time: record.time, mode: record.mode, official: record,
  p1_name: name, p1_kills: record.kills,
});
const dayOf = ({ date, official }) => date ?? official?.until.slice(0, 10) ?? '';

// matches: partite con lo screenshot; others: quelle registrate dai totali ufficiali, già scelte.
// Le colonne seguono le partite presenti: posizione e totali di squadra nelle battle royale, risultato e mappa nel
// multiplayer, la modalità se ce n'è più d'una, gli RP dell'utente nella stagione in corso se ci sono ranked.
export function matchList({
  matches, others, allMatches, savedMatches, config, issues, columns, refresh, ranked_points: readings,
}) {
  const rows = [...matches, ...others.map((record) => officialRow(record, config.nickname))]
    .sort((a, b) => `${dayOf(b)}${b.time}`.localeCompare(`${dayOf(a)}${a.time}`));
  const battleRoyale = rows.some(isBattleRoyale);
  const multiplayer = rows.some((match) => !isBattleRoyale(match));
  const rankedPoints = rows.some(isRanked) ? rankedSeason(allMatches, config.nickname, readings)?.points : null;
  // Solo multiplayer: la percentuale di vittorie; altrimenti la posizione, con le vittorie multiplayer al primo posto
  const result = battleRoyale
    ? (match) => match.placement ?? (isWin(match) ? 1 : null)
    : (match) => (match.official ? match.official.wins / match.official.matches : Number(isWin(match)));
  // Si corregge la partita salvata, con i nickname del gioco e non i soprannomi
  const edit = ({ id }) => editMatch(savedMatches.find((match) => match.id === id), { issues, columns, refresh });
  const wrong = (match, key) => (issues[match.id] ?? []).some(({ field }) => field === key);
  const column = (key, label, show, options) => ({
    label, get: (match) => match[key], show: (value) => (value === null ? '–' : show(value)),
    cellClass: (match) => (wrong(match, key) ? 'wrong' : ''), ...options,
  });
  // fill: nella scheda Partite scorre solo la tabella
  const section = card(t('Partite'), readOnly
    ? t('Dalla più recente. Clicca un’intestazione per ordinare. Le partite senza screenshot vengono dai totali ufficiali: si conoscono solo i tuoi dati, e quelle giocate fra due letture restano insieme.')
    : t('Dalla più recente. Clicca un’intestazione per ordinare, una riga per vedere lo screenshot e correggere i dati. Le partite senza screenshot vengono dai totali ufficiali: si conoscono solo i tuoi dati, e quelle giocate fra due letture restano insieme.'),
  table([
    { label: t('Data'), text: true, get: dayOf, show: (_, match) => playedOn(match) },
    column('time', t('Ora'), format.hour, { text: true }),
    ...(new Set(rows.map(({ mode }) => mode)).size > 1 ? [column('mode', t('Modalità'), (value) => value, { text: true })] : []),
    {
      label: multiplayer ? t('Risultato') : t('Posizione'), get: result,
      cellClass: (match) => (wrong(match, 'placement') || wrong(match, 'outcome') ? 'wrong' : ''),
      show: (_, match) => matchBadge(match),
    },
    // Nelle ranked, gli RP dell'utente in ogni partita
    ...(rankedPoints ? [{
      label: 'RP', get: (match) => rankedPoints.get(match.id) ?? null,
      show: (value) => (value === null ? '–' : format.signed(value)), best: 'max',
    }] : []),
    column('duration', t('Durata'), (value) => value),
    ...(multiplayer ? [column('map', t('Mappa'), (value) => value, { text: true })] : []),
    ...(battleRoyale ? [
      column('squad_kills', t('Kill squadra'), format.whole, { best: 'max' }),
      column('squad_damage', t('Danni squadra'), format.whole, { best: 'max' }),
    ] : []),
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
  section.classList.add('fill');
  return section;
}

const ownFigures = ({ deaths, assists, score }) => t('{deaths} morti, {assists} assist, {score} punti · senza screenshot', {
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
