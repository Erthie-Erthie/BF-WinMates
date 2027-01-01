// Scheda Partite: tutte le partite, con le loro scelte della modalità; elenco delle partite e finestra per correggerle.
import { readOnly, screenshotUrl, send } from '../data.js';
import { card, closeButton, el, table } from '../dom.js';
import * as format from '../format.js';
import { t, translated } from '../i18n.js';
import {
  CASUAL, filterMatches, isRanked, isWin, MULTIPLAYER_MODES, players, RANKED, SCREENSHOT_MODES, SQUAD_SIZE,
} from '../stats.js';
import { teammateDamages } from './damage.js';
import { matchBadge, playedOn } from './overview.js';
import { rankedSeason } from './ranked.js';

// Le battle royale, ranked e amatoriali comprese ('Solo' come in recorder.mode_label); tutto il resto è multiplayer
const BATTLE_ROYALE = [...SCREENSHOT_MODES, 'Solo', RANKED, CASUAL];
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
  search: '',     // la ricerca dei giocatori resta finché la pagina è aperta, non nel browser
};

// Ricerca dei giocatori: nomi separati da virgole, restano le partite in cui c'erano tutti. Un nome scritto per intero
// vale solo per quel giocatore, un pezzo di nome per chiunque lo contenga; maiuscole e minuscole non contano.
const SUGGESTIONS = 8;
const lower = (name) => name.toLocaleLowerCase();
const termsOf = (text) => text.split(',').map((term) => lower(term.trim())).filter(Boolean);
const hasAll = (terms, names, known) => {
  const present = names.map(lower);
  return terms.every((term) => (known.has(term) ? present.includes(term) : present.some((name) => name.includes(term))));
};

// I suggerimenti per l'ultimo nome scritto: i giocatori delle partite che hanno già gli altri nomi, prima quelli
// che cominciano così, poi i più frequenti
function suggestionsFor(text, pool, known) {
  const parts = text.split(',');
  const typed = lower(parts.pop().trim());
  if (!typed) return [];
  const terms = termsOf(parts.join(','));
  const counts = new Map();
  pool.filter((names) => hasAll(terms, names, known)).flat()
    .filter((name) => !terms.includes(lower(name)) && lower(name).includes(typed))
    .forEach((name) => counts.set(name, (counts.get(name) ?? 0) + 1));
  const starts = (name) => Number(!lower(name).startsWith(typed));
  return [...counts].sort(([a, x], [b, y]) => starts(a) - starts(b) || y - x || a.localeCompare(b)).slice(0, SUGGESTIONS);
}

// Le scelte si aggiungono accanto al periodo; si ridisegna solo l'elenco, che resta figlio di #view (classe "fill")
export function matchesPage(context) {
  const { allMatches, others = [], filters, filterBar, config } = context;
  const screenshots = filterMatches(allMatches, { days: filters.days });
  const records = filterMatches(others, { days: filters.days });
  // Le partite senza screenshot hanno solo l'utente, con il nome mostrato nella tabella
  const recorded = new Set(others);
  const namesOf = (match) => (recorded.has(match)
    ? [config.nickname].filter(Boolean)
    : players(match).map(({ name }) => name));
  // Le modalità di tutte le partite, non solo del periodo: cambiando periodo la scelta non sparisce
  const known = modesOf([...allMatches, ...others]);
  const knownNames = new Set([...allMatches, ...others].flatMap(namesOf).filter(Boolean).map(lower));
  const buttons = el('div', { class: 'segmented', role: 'group', 'aria-label': t('Modalità') });
  const picker = el('select', { onchange: ({ target }) => choose('mode', target.value) });
  const search = playerSearch(() => pool, knownNames, () => draw());
  filterBar.append(buttons, el('label', {}, t('Modalità'), picker), search);
  let shown = null;
  let pool = [];     // i nomi delle partite rimaste dopo modalità e periodo, per i suggerimenti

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
    const [listed, listedRecords] = [screenshots.filter(wanted), records.filter(wanted)];
    pool = [...listed, ...listedRecords].map(namesOf);
    const terms = termsOf(choice.search);
    const found = (match) => hasAll(terms, namesOf(match), knownNames);
    const [matches, chosenRecords] = [listed.filter(found), listedRecords.filter(found)];
    const next = matches.length || chosenRecords.length
      ? matchList({ ...context, matches, others: chosenRecords })
      : el('p', { class: 'empty' }, terms.length && pool.length
        ? t('Nessuna partita con questi giocatori.')
        : t('Nessuna partita con questi filtri in questo periodo.'));
    shown?.replaceWith(next);
    shown = next;
  }
  draw();
  return shown;
}

// La casella di ricerca con i suggerimenti sotto: frecce per sceglierne uno, Invio o clic per usarlo, Esc per chiuderli.
// Scelto un nome si aggiunge la virgola, pronta per il successivo.
function playerSearch(poolOf, known, changed) {
  const list = el('ul', { id: 'player-suggestions', class: 'suggestions', role: 'listbox', hidden: true });
  const input = el('input', {
    type: 'search', value: choice.search, autocomplete: 'off', spellcheck: false, role: 'combobox',
    'aria-autocomplete': 'list', 'aria-controls': list.id, 'aria-expanded': 'false',
    placeholder: t('Nickname, separati da virgole'),
    title: t('Restano le partite in cui c’erano tutti i giocatori scritti. Basta una parte del nome. Il clic destro cancella i nomi.'),
    oninput: () => { choice.search = input.value; changed(); open(); },
    oncontextmenu: (event) => { event.preventDefault(); clear(); },
    onfocus: () => open(),
    onblur: () => close(),
    onkeydown: keys,
  });
  let options = [];
  let active = 0;

  function open() {
    options = suggestionsFor(input.value, poolOf(), known);
    active = 0;
    paint();
  }

  function close() {
    options = [];
    paint();
  }

  function paint() {
    const optionId = (i) => `player-suggestion-${i}`;
    list.replaceChildren(...options.map(([name, count], i) => el('li', {
      id: optionId(i), role: 'option', 'aria-selected': String(i === active),
      onpointerdown: (event) => { event.preventDefault(); use(name); },
    }, el('span', {}, name), el('small', {}, format.matchCount(count)))));
    list.hidden = !options.length;
    input.setAttribute('aria-expanded', String(!list.hidden));
    if (list.hidden) input.removeAttribute('aria-activedescendant');
    else input.setAttribute('aria-activedescendant', optionId(active));
  }

  function use(name) {
    const chosen = input.value.split(',').slice(0, -1).map((part) => part.trim()).filter(Boolean);
    input.value = `${[...chosen, name].join(', ')}, `;
    choice.search = input.value;
    changed();
    close();
  }

  function clear() {
    input.value = '';
    choice.search = '';
    changed();
    input.focus();
    open();
  }

  function keys(event) {
    if (list.hidden) return;
    const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
    if (step) active = (active + step + options.length) % options.length;
    else if (event.key === 'Enter') use(options[active][0]);
    else if (event.key === 'Escape') close();
    else return;
    event.preventDefault();
    if (step) paint();
  }

  return el('label', { class: 'player-search' }, t('Giocatori'), el('div', { class: 'combo' }, input, list));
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
    // Lo sfondo cambia a ogni giorno, per riconoscere a colpo d'occhio le partite della stessa giornata
    { label: t('Data'), text: true, bands: true, get: dayOf, show: (_, match) => playedOn(match) },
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
  // In alto a destra quante partite ci sono nella tabella (chiesto dall'utente il 22/12): una riga senza screenshot
  // può contenerne più d'una, giocate fra due letture dei totali ufficiali
  const count = matches.length + others.reduce((sum, record) => sum + record.matches, 0);
  section.append(el('span', { class: 'count' }, format.matchCount(count)));
  section.classList.add('fill', 'counted');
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

  const wrong = (key) => (found.some((issue) => issue.field === key) ? 'wrong' : '');
  // I nomi in cinese, giapponese o coreano che il programma ha riconosciuto ma non ha potuto leggere (foreign_names)
  const foreign = String(match.foreign_names ?? '').split(',').map((slot) => `p${slot.trim()}_name`);
  const input = (column, label) => {
    const box = el('input', {
      value: String(match[column.key] ?? ''), inputmode: column.kind === 'number' ? 'numeric' : 'text', 'aria-label': label,
      placeholder: foreign.includes(column.key) ? t('Alfabeto non latino') : '',
    });
    inputs.set(column.key, box);
    return box;
  };

  const editable = columns.filter((column) => column.editable && column.key !== 'confirmed');
  const slots = Array.from({ length: SQUAD_SIZE[match.mode] ?? 4 }, (_, i) => i + 1);
  // Gli RP ricevuti servono solo nelle ranked
  const matchFields = editable.filter(({ key }) => !/^p\d_/.test(key) && (key !== 'ranked_points' || isRanked(match)));
  // I danni dei compagni solo se attivati nelle Impostazioni (le caselle nascoste non si salvano: i valori restano)
  const shown = (key, slot) => slot === 1 || teammateDamages().length || !/_damage$/.test(key);
  const playerColumn = (slot, field) => editable.find(({ key }) => key === `p${slot}_${field}` && shown(key, slot));
  // I giocatori in una tabella: una riga per giocatore, le voci in colonna (prima ognuno occupava due o tre righe e
  // durante la compilazione lo screenshot usciva dalla finestra). Una casella che manca lascia la cella vuota
  const fields = [...new Set(slots.flatMap((slot) => editable
    .filter(({ key }) => key.startsWith(`p${slot}_`) && shown(key, slot)).map(({ key }) => key.slice(3))))];
  const headers = fields.map((name) => translated(editable.find(({ key }) => key.slice(3) === name && /^p\d_/.test(key)).short));
  const playerName = (slot) => (slot === 1 ? t('I tuoi dati') : t('Compagno {n}', { n: slot - 1 }));
  // Nickname e specialità sono testi: colonne più larghe
  const widths = fields.map((name) => (['name', 'highlight'].includes(name) ? 'minmax(0, 1.7fr)' : 'minmax(0, 1fr)'));
  const players = el('div', { class: 'player-fields', style: `grid-template-columns: max-content ${widths.join(' ')}` },
    el('span', {}), headers.map((label) => el('span', { class: 'head' }, label)),
    slots.flatMap((slot) => [
      el('span', { class: 'who' }, playerName(slot)),
      ...fields.map((name, i) => {
        const column = playerColumn(slot, name);
        return el('div', { class: column ? wrong(column.key) : '' },
          column ? input(column, `${playerName(slot)}: ${headers[i]}`) : null);
      }),
    ]));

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

  const image = el('img', { src: screenshotUrl(match.id), alt: t('Screenshot della partita'), onerror: noScreenshot });
  const shot = magnified(image);
  const fit = () => fitShot(dialog, image);
  const dialog = el('dialog', { class: 'edit', onclose: () => { resized.disconnect(); removeEventListener('resize', fit); dialog.remove(); } },
    closeButton(() => dialog.close()),
    el('h2', {}, `${match.file} – ${format.date(match.date)}, ${format.hour(match.time)}`),
    found.length ? el('ul', {}, found.map(({ message }) => el('li', {}, translated(message)))) : null,
    shot,
    el('form', { onsubmit: (event) => { event.preventDefault(); save(); } },
      el('fieldset', {}, el('legend', {}, t('Partita')), el('div', { class: 'fields' },
        matchFields.map((column) => {
          const label = translated(column.label);
          return el('label', { class: wrong(column.key) }, label, input(column, label));
        }))),
      el('fieldset', {}, el('legend', {}, t('Giocatori')), players),
      error,
      // Con gli avvisi i pulsanti sono due: si spiega la differenza
      found.length ? el('p', { class: 'note' }, t('«{save}» registra le modifiche: se qualcosa non torna ancora, la partita resta fra quelle da controllare. «{ignore}» la segna come corretta così com’è e non verrà più segnalata: usalo quando i valori corrispondono allo screenshot.', {
        save: t('Salva'), ignore: t('Salva e ignora gli avvisi'),
      })) : null,
      el('div', { class: 'actions' },
        el('button', { class: 'primary' }, t('Salva')),
        found.length ? el('button', { type: 'button', onclick: () => save({ confirmed: 'Sì' }) }, t('Salva e ignora gli avvisi')) : null,
        el('button', { type: 'button', onclick: () => dialog.close() }, t('Annulla')))));
  // Si ricalcola quando cambiano finestra del browser, screenshot (caricato) o modulo (errori, righe che vanno a capo);
  // al fotogramma dopo, perché cambiare misure dentro il ResizeObserver lo fa protestare ("loop completed…")
  const resized = new ResizeObserver(() => requestAnimationFrame(fit));
  document.body.append(dialog);
  dialog.showModal();
  [dialog, shot, dialog.querySelector('form')].forEach((box) => resized.observe(box));
  addEventListener('resize', fit);      // una finestra del browser più alta non cambia la misura della finestra di correzione
}

// Screenshot e caselle sempre tutti in vista, senza barra di scorrimento (chiesto dall'utente il 22/12): lo screenshot
// prende l'altezza che resta sotto la massima della finestra di correzione, togliendo tutto il resto (titolo, avvisi,
// caselle, pulsanti). Il resto non dipende dallo screenshot, quindi il calcolo non oscilla. Sotto MIN_SHOT lo
// screenshot non si legge più: in una finestra del browser così bassa si torna a scorrere
const MIN_SHOT = 160;
function fitShot(dialog, image) {
  if (!image.isConnected) return;      // screenshot assente (noScreenshot)
  const borders = dialog.offsetHeight - dialog.clientHeight;
  const rest = dialog.scrollHeight - image.offsetHeight;
  const room = Math.floor(parseFloat(getComputedStyle(dialog).maxHeight) - borders - rest);
  image.style.maxHeight = `${Math.max(MIN_SHOT, room)}px`;
}

// Lo screenshot con una lente che segue il mouse, come quella di ShareX ma meno forte, per leggere cifre e nomi
// piccoli. Lo zoom cresce quanto più lo screenshot è rimpicciolito rispetto alla larghezza della finestra (fitShot), così
// nella lente cifre e nomi restano grandi più o meno come prima (deciso da Claude il 22/12, l'utente ha chiesto delle
// soglie). A piena larghezza 2,5 volte la misura mostrata: con un 21:9 di 3440 px è poco meno della risoluzione
// originale (era 3, l'utente la voleva un po' meno forte). Coppie [larghezza mostrata / disponibile almeno, zoom]
const ZOOMS = [[0.9, 2.5], [0.75, 3], [0.6, 3.5], [0.45, 4], [0, 5]];
// La lente è fixed, rispetto alla finestra del browser, e sta fuori dal riquadro dello screenshot, direttamente nella
// finestra di correzione: dentro il riquadro sticky di una volta, in Firefox, la rotella lo allungava (segnalato
// dall'utente)
const LENS = 288;      // diametro in px, come in .lens di style.css
function magnified(image) {
  const lens = el('div', { class: 'lens', hidden: true });
  const move = ({ clientX, clientY }) => {
    const box = image.getBoundingClientRect();
    const [x, y] = [clientX - box.left, clientY - box.top];
    const shown = box.width / image.parentElement.clientWidth;
    const zoom = ZOOMS.find(([least]) => shown >= least)[1];
    if (!lens.isConnected) image.closest('dialog').append(lens);
    lens.hidden = false;
    Object.assign(lens.style, {
      left: `${clientX - LENS / 2}px`, top: `${clientY - LENS / 2}px`,
      backgroundImage: `url("${image.currentSrc || image.src}")`,
      backgroundSize: `${box.width * zoom}px ${box.height * zoom}px`,
      backgroundPosition: `${LENS / 2 - x * zoom}px ${LENS / 2 - y * zoom}px`,
    });
  };
  const hide = () => { lens.hidden = true; };
  image.addEventListener('mousemove', move);
  image.addEventListener('mouseleave', hide);
  image.addEventListener('wheel', hide, { passive: true });     // scorrendo l'immagine si sposta: torna al prossimo movimento
  return el('div', { class: 'shot' }, image);
}

// Succede con le partite recuperate dal foglio, che contiene solo i dati
function noScreenshot({ target }) {
  target.replaceWith(el('p', { class: 'note' }, t('Lo screenshot di questa partita non è su questo PC.')));
}
