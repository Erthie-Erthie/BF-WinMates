// Avvio, navigazione e filtri. I contenuti sono in views/.
import { keepProgramOpen, loadState, readOnly, send } from './data.js';
import { el } from './dom.js';
import { filterMatches, playerNames } from './stats.js';
import { checks } from './views/checks.js';
import { matchList } from './views/matches.js';
import { mates } from './views/mates.js';
import { officialView } from './views/official.js';
import { overview } from './views/overview.js';
import { settings } from './views/settings.js';
import { scriptNotice } from './views/sheet.js';
import { specialties } from './views/specialties.js';

const POLL_MS = 700;
const MODES = ['Quad', 'Duo'];
const PERIODS = [[0, 'Sempre'], [1, 'Oggi'], [7, 'Ultimi 7 giorni'], [30, 'Ultimi 30 giorni'], [90, 'Ultimi 90 giorni']];

// filtered: la sezione usa i filtri; local: disponibile solo nel programma
const VIEWS = [
  { id: 'panoramica', label: 'Panoramica', draw: overview, filtered: true },
  { id: 'teammates', label: 'Teammates', draw: mates, filtered: true },
  { id: 'specialita', label: 'Specialità', draw: specialties, filtered: true },
  { id: 'partite', label: 'Partite', draw: matchList, filtered: true },
  { id: 'controlli', label: 'Controlli', draw: checks, local: true },
  { id: 'ufficiali', label: 'Dati ufficiali', draw: officialView, local: true },
  { id: 'impostazioni', label: 'Impostazioni', draw: settings, local: true },
].filter((view) => !view.local || !readOnly);

let state = null;
const filters = { mode: 'Quad', days: 0, player: '' };

const find = (id) => document.getElementById(id);
const currentView = () => VIEWS.find(({ id }) => id === location.hash.slice(1)) ?? VIEWS[0];

async function refresh() {
  try {
    state = await loadState();
  } catch (problem) {
    find('status').replaceChildren(`⚠ ${problem.message}`);
    return;
  }
  filters.player ||= state.config.nickname;
  draw();
  if (state.job?.running) pollJob();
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
      find('status').replaceChildren(`⚠ ${problem.message}`);
      polling = false;
      return;
    }
    drawStatus();
  }
  polling = false;
  if (!document.querySelector('dialog[open]') && currentView().id !== 'impostazioni') draw();
  else document.querySelector('.messages').replaceWith(notices());
}

function draw() {
  const view = currentView();
  find('tooltip').hidden = true;
  drawTabs(view);
  drawStatus();
  const matches = filterMatches(state.matches, filters);
  find('filters').replaceChildren(...(view.filtered ? filterControls() : []));
  const context = { ...state, allMatches: state.matches, matches, filters, refresh };
  const isEmpty = view.filtered
    && !(view.id === 'partite' ? matches.length : playerNames(matches).some(({ name }) => name === filters.player));
  find('view').replaceChildren(
    notices(),
    isEmpty ? el('p', { class: 'empty' }, emptyText()) : view.draw(context));
}

function emptyText() {
  if (!state.matches.length) {
    return readOnly ? 'Il foglio non contiene ancora partite.'
      : 'Nessuna partita importata. Scegli la cartella degli screenshot nelle impostazioni.';
  }
  return `Nessuna partita ${filters.mode} di ${filters.player} in questo periodo.`;
}

function notices() {
  return el('div', { class: 'messages' },
    state.script_outdated ? scriptNotice() : null,
    (state.job?.errors ?? []).map((text) => el('p', { class: 'message', role: 'alert' }, `⚠ ${text}`)));
}

function drawTabs(current) {
  const problems = Object.keys(state.issues).length + (state.rejected?.length ?? 0);
  find('tabs').replaceChildren(...VIEWS.map((view) => el('button', {
    'aria-current': view === current ? 'page' : null,
    onclick: () => { location.hash = view.id; },
  }, view.label, view.id === 'controlli' && problems ? el('span', { class: 'badge' }, ` ${problems}`) : null)));
}

function drawStatus() {
  if (readOnly) {
    find('status').replaceChildren('Sola lettura');
    return;
  }
  find('status').replaceChildren(
    el('span', {}, state.job.text),
    el('button', {
      class: 'primary', disabled: state.job.running,
      // Se il programma è chiuso, è refresh() a mostrare l'errore
      onclick: async () => { await send('refresh').catch(() => {}); refresh(); },
    }, state.job.running ? 'Aggiornamento…' : 'Aggiorna'));
}

function filterControls() {
  const change = (name, value) => { filters[name] = value; draw(); };
  const names = playerNames(state.matches.filter(({ mode }) => mode === filters.mode));
  if (!names.some(({ name }) => name === filters.player)) names.unshift({ name: filters.player, matches: 0 });
  const select = (label, name, options) => el('label', {}, label, el('select', {
    onchange: (event) => change(name, name === 'days' ? Number(event.target.value) : event.target.value),
  }, options.map(([value, text]) => el('option', { value: String(value), selected: value === filters[name] }, text))));

  return [
    select('Periodo', 'days', PERIODS),
    el('div', { class: 'segmented', role: 'group', 'aria-label': 'Modalità' }, MODES.map((mode) => el('button', {
      'aria-pressed': String(mode === filters.mode), onclick: () => change('mode', mode),
    }, mode))),
    select('Giocatore', 'player', names.map(({ name, matches }) => [name, `${name} (${matches})`])),
  ];
}

window.addEventListener('hashchange', () => { if (state) draw(); });
keepProgramOpen();
refresh();
