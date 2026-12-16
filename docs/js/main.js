// Avvio, navigazione e filtri. I contenuti sono in views/.
import { keepProgramOpen, loadState, readOnly, send } from './data.js';
import { attachTooltip, el } from './dom.js';
import { hero } from './hero.js';
import { language, t, translated } from './i18n.js';
import { languagePicker, themeButton } from './preferences.js';
import {
  FREQUENT_MATCHES, SCREENSHOT_MODES, filterMatches, filterOthers, isMultiplayer, playerNames, withAliases,
} from './stats.js';
import { checks } from './views/checks.js';
import { matchList } from './views/matches.js';
import { mates } from './views/mates.js';
import { multiplayer } from './views/multiplayer.js';
import { officialView } from './views/official.js';
import { overview } from './views/overview.js';
import { ranked } from './views/ranked.js';
import { settings } from './views/settings.js';
import { scriptNotice } from './views/sheet.js';
import { specialties } from './views/specialties.js';

const POLL_MS = 700;
const PERIODS = [[0, t('Sempre')], [1, t('Oggi')], [7, t('Ultimi 7 giorni')], [30, t('Ultimi 30 giorni')], [90, t('Ultimi 90 giorni')]];

// filtered: la sezione usa i filtri; player: anche la scelta del giocatore;
// others: anche le partite senza screenshot; local: solo nel programma;
// multiplayer, ranked: hanno le loro modalità, quindi dei filtri resta solo il periodo
// group: 'main' le sezioni principali, più in evidenza; 'tools' quelle di servizio, più piccole e a destra
const VIEWS = [
  {
    id: 'panoramica', label: t('Panoramica'), group: 'main', draw: overview, filtered: true, player: true, others: true,
    hero: { image: 'cover', title: t('Panoramica'), text: t('Risultati, partite migliori e andamento') },
  },
  {
    id: 'teammates', label: t('Teammates'), group: 'main', draw: mates, filtered: true,
    hero: { image: 'rescue', title: t('Teammates'), text: t('Chi gioca meglio e con chi giochi meglio anche tu') },
  },
  {
    id: 'specialita', label: t('Specialità'), draw: specialties, filtered: true, player: true,
    hero: { image: 'sniper', title: t('Specialità'), text: t('Le statistiche che il gioco mette in evidenza a fine partita, nelle battle royale') },
  },
  {
    id: 'partite', label: t('Partite'), draw: matchList, filtered: true, others: true,
    hero: { image: 'assault', title: t('Partite'), text: t('Le partite importate e quelle registrate senza screenshot') },
  },
  {
    // Ha la sua scelta della modalità: Quad, Duo e Trio non c'entrano
    id: 'multiplayer', label: t('Multiplayer'), draw: multiplayer, filtered: true, multiplayer: true,
    hero: { image: 'advance', title: t('Multiplayer'), text: t('Breakthrough, Conquest, King of the Hill e le altre modalità') },
  },
  {
    // Le ranked restano fuori dalle Quad: hanno il loro rank e i loro RP
    id: 'ranked', label: 'Ranked', draw: ranked, filtered: true, ranked: true,
    hero: { image: 'squad', title: 'Ranked', text: t('Rank, RP e teammates nelle battle royale ranked') },
  },
  {
    id: 'controlli', label: t('Controlli'), group: 'tools', draw: checks, local: true,
    hero: { image: 'trench', title: t('Controlli'), text: t('Dati da verificare e nickname') },
  },
  {
    id: 'ufficiali', label: t('Dati ufficiali'), group: 'tools', draw: officialView, local: true,
    hero: { image: 'helicopter', title: t('Dati ufficiali'), text: t('Confronto con i totali registrati dal gioco') },
  },
  {
    id: 'impostazioni', label: t('Impostazioni'), group: 'tools', draw: settings, local: true,
    hero: { image: 'tank', title: t('Impostazioni'), text: t('Screenshot, foglio Google e pagina per gli amici') },
  },
].filter((view) => !view.local || !readOnly);

let state = null;
const OTHER_MODES_KEY = 'other-modes';      // la spunta resta salvata nel browser
const filters = { mode: 'Quad', days: 0, player: '', otherModes: localStorage.getItem(OTHER_MODES_KEY) === 'true' };

const find = (id) => document.getElementById(id);
const currentView = () => VIEWS.find(({ id }) => id === location.hash.slice(1)) ?? VIEWS[0];

async function refresh() {
  try {
    state = await loadState();
  } catch (problem) {
    find('status').replaceChildren(`⚠ ${translated(problem.message)}`);
    return;
  }
  draw();
  if (state.job?.running) pollJob();
  // Gli avvisi sullo schermo del gioco li scrive il programma: gli serve la lingua scelta qui
  if (!readOnly && state.config.language !== language) send('language', { language }).catch(() => {});
}

// Durante un aggiornamento cambia solo la riga di stato; alla fine si ridisegna.
// Così una finestra aperta o un modulo a metà non vengono toccati.
let polling = false;
async function pollJob() {
  if (polling) return;
  polling = true;
  while (state.job.running) {
    await new Promise((resolve) => { setTimeout(resolve, POLL_MS); });
    try {
      state = await loadState();
    } catch (problem) {
      find('status').replaceChildren(`⚠ ${translated(problem.message)}`);
      polling = false;
      return;
    }
    drawStatus();
  }
  polling = false;
  if (!isBusy()) draw();
  else document.querySelector('.messages').replaceWith(notices());
}

// Una finestra aperta o un modulo a metà non vanno ridisegnati
const isBusy = () => Boolean(document.querySelector('dialog[open]')
  || document.activeElement?.matches('#view input') || currentView().id === 'impostazioni');

// Mentre si gioca il programma registra le partite: tornando sulla pagina si vedono quelle nuove
async function showNewMatches() {
  if (readOnly || document.hidden || !state || polling || isBusy()) return;
  const latest = await loadState().catch(() => null);
  if (!latest || isBusy() || JSON.stringify(latest.others) === JSON.stringify(state.others)) return;
  state = latest;
  draw();
}

function draw() {
  const view = currentView();
  find('tooltip').hidden = true;
  drawTabs(view);
  drawStatus();
  // Le sezioni con i filtri mostrano i soprannomi, le altre i nickname del gioco, per poterli correggere
  const allMatches = view.filtered ? withAliases(state.matches, state.aliases) : state.matches;
  if (view.filtered && !playerNames(allMatches).some(({ name }) => name === filters.player)) {
    filters.player = state.config.nickname;
  }
  const player = view.player ? filters.player : state.config.nickname;
  // Con "Conta anche le altre modalità" servono anche gli screenshot multiplayer: hanno preso il posto delle partite registrate
  const multiplayerToo = view.others && filters.otherModes && player === state.config.nickname;
  const matches = [...filterMatches(allMatches, filters),
    ...(multiplayerToo ? filterMatches(allMatches.filter(isMultiplayer), { days: filters.days }) : [])];
  find('hero').replaceChildren(...hero(view.hero));
  find('filters').replaceChildren(...(view.filtered ? filterControls(view, allMatches) : []));
  // filterBar: una sezione può aggiungere le sue scelte accanto ai filtri (il Multiplayer, la modalità)
  const context = { ...state, savedMatches: state.matches, allMatches, matches, filters, refresh, filterBar: find('filters') };
  const hasOthers = view.others && player === state.config.nickname && filterOthers(state.others, filters).length;
  const isEmpty = view.filtered && !view.multiplayer && !view.ranked && !hasOthers
    && !(view.id === 'partite' ? matches.length : playerNames(matches).some(({ name }) => name === player));
  find('view').replaceChildren(
    notices(),
    isEmpty ? el('p', { class: 'empty' }, emptyText(player)) : view.draw(context));
}

function emptyText(player) {
  if (!state.matches.length) {
    return readOnly ? t('Il foglio non contiene ancora partite.')
      : t('Nessuna partita importata. Scegli la cartella degli screenshot nelle impostazioni.');
  }
  return t('Nessuna partita {mode} di {player} in questo periodo.', { mode: filters.mode, player });
}

function notices() {
  return el('div', { class: 'messages' },
    state.script_outdated ? scriptNotice(state.config) : null,
    (state.job?.errors ?? []).map((text) => el('p', { class: 'message', role: 'alert' }, `⚠ ${translated(text)}`)));
}

function drawTabs(current) {
  const problems = Object.keys(state.issues).length + (state.rejected?.length ?? 0);
  const tab = (view) => el('button', {
    class: view.group === 'main' ? 'main' : null, 'aria-current': view === current ? 'page' : null,
    onclick: () => { location.hash = view.id; },
  }, view.label, view.id === 'controlli' && problems ? el('span', { class: 'badge' }, ` ${problems}`) : null);
  const tools = VIEWS.filter(({ group }) => group === 'tools');
  find('tabs').replaceChildren(...VIEWS.filter((view) => !tools.includes(view)).map(tab),
    tools.length ? el('div', { class: 'tools' }, tools.map(tab)) : '');
}

function drawStatus() {
  if (readOnly) {
    find('status').replaceChildren(t('Sola lettura'));
    return;
  }
  find('status').replaceChildren(
    el('span', {}, translated(state.job.text)),
    el('button', {
      class: 'primary', disabled: state.job.running,
      // Se il programma è chiuso, è refresh() a mostrare l'errore
      onclick: async () => { await send('refresh').catch(() => {}); refresh(); },
    }, state.job.running ? t('Aggiornamento…') : t('Aggiorna')));
}

function filterControls(view, allMatches) {
  const change = (name, value) => { filters[name] = value; draw(); };
  // Si sceglie solo fra chi ha abbastanza partite in questa modalità: con meno i numeri non dicono nulla
  const names = playerNames(allMatches.filter(({ mode }) => mode === filters.mode))
    .filter(({ name, matches }) => matches >= FREQUENT_MATCHES || name === state.config.nickname);
  if (!names.some(({ name }) => name === filters.player)) names.unshift({ name: filters.player, matches: 0 });
  const select = (label, name, options) => el('label', {}, label, el('select', {
    onchange: (event) => change(name, name === 'days' ? Number(event.target.value) : event.target.value),
  }, options.map(([value, text]) => el('option', { value: String(value), selected: value === filters[name] }, text))));

  if (view.multiplayer || view.ranked) return [select(t('Periodo'), 'days', PERIODS)];
  return [
    select(t('Periodo'), 'days', PERIODS),
    el('div', { class: 'segmented', role: 'group', 'aria-label': t('Modalità') }, SCREENSHOT_MODES.map((mode) => el('button', {
      'aria-pressed': String(mode === filters.mode), onclick: () => change('mode', mode),
    }, mode))),
    ...(view.player ? [select(t('Giocatore'), 'player', names.map(({ name, matches }) => [name, `${name} (${matches})`]))] : []),
    // Dei compagni si conoscono solo le partite con lo screenshot
    ...(view.others && (!view.player || filters.player === state.config.nickname) ? [otherModesControl((checked) => {
      localStorage.setItem(OTHER_MODES_KEY, String(checked));
      change('otherModes', checked);
    })] : []),
  ];
}

function otherModesControl(onChange) {
  const control = el('label', { class: 'check' },
    el('input', { type: 'checkbox', checked: filters.otherModes, onchange: ({ target }) => onChange(target.checked) }),
    t('Conta anche le altre modalità'));
  attachTooltip(control, null, [t('Aggiunge alle tue statistiche Conquest, Breakthrough, Solo e tutte le altre, ricavate dai totali ufficiali. Quad, Duo e Trio restano separate fra loro.')]);
  return control;
}

find('preferences').replaceChildren(languagePicker(), themeButton());
find('tabs').setAttribute('aria-label', t('Sezioni'));
find('footer').replaceChildren(t('Progetto amatoriale, non affiliato a Electronic Arts né approvato da EA. Immagini di Battlefield 6 © Electronic Arts, dalla pagina Steam del gioco.'));
document.addEventListener('visibilitychange', showNewMatches);
window.addEventListener('hashchange', () => { if (state) draw(); });
keepProgramOpen();
refresh();
