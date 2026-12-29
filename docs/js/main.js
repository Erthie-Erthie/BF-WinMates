// Avvio, navigazione e filtri. I contenuti sono in views/.
import { keepProgramOpen, loadState, readOnly, send } from './data.js';
import { attachTooltip, el } from './dom.js';
import { hero, joinTopbar, preload } from './hero.js';
import { language, t, translated } from './i18n.js';
import { languagePicker } from './preferences.js';
import {
  canCountOtherModes, CASUAL, FREQUENT_MATCHES, RANKED_CHOICES, SCREENSHOT_MODES, chosenModes, filterMatches, filterOthers,
  hasRankedChoice, modeLabel, playerNames, players, RANKED, withAliases, withoutTeammateDamage,
} from './stats.js';
import { showTeammateDamage } from './views/damage.js';
import { feedbackButton } from './views/feedback.js';
import { isFirstVisit, resumeTour, startTour } from './views/welcome.js';
import { changePage } from './transitions.js';
import { checks } from './views/checks.js';
import { editMatch, matchesPage } from './views/matches.js';
import { mates } from './views/mates.js';
import { multiplayer } from './views/multiplayer.js';
import { officialView } from './views/official.js';
import { overview } from './views/overview.js';
import { settings, setupNotice } from './views/settings.js';
import { scriptNotice } from './views/sheet.js';
import { specialties } from './views/specialties.js';

const POLL_MS = 700;
// Il programma registra partite e danni anche da solo, ogni 5 minuti (WATCH_SECONDS in bfstats/app.py)
const WATCH_MS = 60_000;
const LATEST_RELEASE = 'https://github.com/Erthie-Erthie/BF-WinMates/releases/latest';
const PERIODS = [[0, t('Sempre')], [1, t('Oggi')], [7, t('Ultimi 7 giorni')], [30, t('Ultimi 30 giorni')], [90, t('Ultimi 90 giorni')]];

// filtered: la sezione usa i filtri; player: anche la scelta del giocatore;
// others: anche le partite senza screenshot; local: solo nel programma;
// ownModes: ha le sue scelte della modalità, quindi dei filtri resta solo il periodo;
// multiplayer: accanto a Quad, Duo e Trio si può scegliere il multiplayer
// group: 'main' le sezioni principali, più in evidenza; 'tools' quelle di servizio, più piccole e a destra,
// dopo il pulsante Aggiorna; fit: la pagina sta nella finestra e scorrono solo gli elenchi (classe "fill")
const VIEWS = [
  {
    id: 'teammates', label: t('Teammates'), group: 'main', draw: mates, filtered: true,
    hero: { image: 'rescue', title: t('Teammates'), text: t('Chi gioca meglio e con chi giochi meglio anche tu') },
  },
  {
    // In italiano resta in inglese, come Teammates (chiesto dall'utente)
    id: 'personal', label: t('Personal Stats'), group: 'main', draw: overview, filtered: true, player: true, others: true,
    hero: { image: 'cover', title: t('Personal Stats'), text: t('Risultati, partite migliori e andamento') },
  },
  {
    id: 'specialita', label: t('Specialità'), draw: specialties, filtered: true, player: true, multiplayer: true,
    hero: { image: 'sniper', title: t('Specialità'), text: t('Le statistiche che il gioco mette in evidenza a fine partita') },
  },
  {
    // Ha la sua scelta della modalità: Quad, Duo e Trio non c'entrano
    id: 'multiplayer', label: t('Multiplayer'), draw: multiplayer, filtered: true, ownModes: true,
    hero: { image: 'advance', title: t('Multiplayer'), text: t('Breakthrough, Conquest, King of the Hill e le altre modalità') },
  },
  {
    id: 'controlli', label: t('Controlli'), group: 'tools', draw: checks, local: true, fit: true,
    hero: { image: 'trench', title: t('Controlli'), text: t('Dati da verificare e nickname') },
  },
  {
    // Di partenza tutte le partite, di ogni modalità: le scelte sono nella scheda (views/matches.js).
    // Non nella pagina per gli amici, che lì ha il link per scaricare il programma (chiesto dall'utente)
    id: 'partite', label: t('Partite'), group: 'tools', draw: matchesPage, filtered: true, ownModes: true, fit: true, local: true,
    hero: { image: 'assault', title: t('Partite'), text: t('Le partite importate e quelle registrate senza screenshot') },
  },
  {
    id: 'ufficiali', label: t('Dati ufficiali'), group: 'tools', draw: officialView, local: true,
    hero: { image: 'helicopter', title: t('Dati ufficiali'), text: t('Confronto con i totali registrati dal gioco') },
  },
  {
    id: 'impostazioni', label: t('Impostazioni'), group: 'tools', draw: settings, local: true,
    hero: { image: 'tank', title: t('Impostazioni'), text: t('Setup del programma e opzioni') },
  },
].filter((view) => !view.local || !readOnly);

let state = null;
let shownView = null;
let welcomed = false;
const OTHER_MODES_KEY = 'other-modes';      // la spunta resta salvata nel browser
const RANKED_KEY = 'ranked-choice';        // anche quali Quad contare
const filters = {
  mode: 'Quad', multiplayer: false, ranked: RANKED_CHOICES.find((choice) => choice === localStorage.getItem(RANKED_KEY)) ?? 'quad',
  days: 0, player: '', otherModes: localStorage.getItem(OTHER_MODES_KEY) === 'true',
};
// Accanto al pulsante Quad: le Quad non classificate si chiamano Normal
const RANKED_LABELS = { quad: 'Normal', ranked: 'Ranked', both: 'Normal + Ranked', casual: 'Casual' };

const find = (id) => document.getElementById(id);
const currentView = () => VIEWS.find(({ id }) => id === location.hash.slice(1)) ?? VIEWS[0];

// Un caricamento non riuscito: lo dice la riga di stato, finché showNewMatches non riprova e ci riesce
let failed = false;
function showFailure(problem) {
  failed = true;
  find('status').replaceChildren(`⚠ ${translated(problem.message)}`);
}

// redraw: false per cambiare solo la riga di stato
async function refresh({ redraw = true } = {}) {
  try {
    state = await loadState();
  } catch (problem) {
    showFailure(problem);
    return;
  }
  failed = false;
  if (redraw) draw();
  else drawStatus();
  if (!readOnly && !document.querySelector('.feedback')) find('preferences').prepend(feedbackButton(state.version.started));
  if (state.correction) openRequestedCorrection();
  if (state.job?.running) pollJob();
  // La prima volta, la guida iniziale (una sola volta per pagina)
  if (!readOnly && !welcomed) {
    welcomed = resumeTour(state.config);        // dopo il cambio della lingua dentro la guida
    if (!welcomed && isFirstVisit(state.config)) {
      welcomed = true;
      startTour(state.config);
    }
  }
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
      showFailure(problem);
      polling = false;
      return;
    }
    drawStatus();
  }
  polling = false;
  if (!isBusy()) draw();
  else document.querySelector('.messages').replaceWith(notices());
}

// Una finestra aperta o un modulo a metà non vanno ridisegnati; nemmeno la ricerca dei giocatori, che sta fra i filtri
const isBusy = () => Boolean(document.querySelector('dialog[open]')
  || document.activeElement?.matches('#view input, #filters input[type=search]') || currentView().id === 'impostazioni');

// Mentre si gioca il programma registra le partite e i danni e, con il tasto rapido, importa gli screenshot: si
// vedono tornando sulla pagina e, se resta in vista, entro un minuto
const played = ({ matches, others }) => JSON.stringify([matches, others]);
async function showNewMatches() {
  if (readOnly || document.hidden || polling) return;
  if (failed) {       // il programma può essere stato riaperto: si ricarica tutto
    refresh({ redraw: !isBusy() });
    return;
  }
  if (!state || isBusy()) return;
  const latest = await loadState().catch(() => null);
  if (!latest || isBusy() || played(latest) === played(state)) return;
  state = latest;
  draw();
  if (state.job.running) pollJob();
}

// "Correggi" nel post-partita (bfstats/post_match.py): il programma porta davanti questa pagina, che apre la finestra di
// correzione della partita. Lo screenshot può essere ancora da importare: si aspetta qualche secondo
const CORRECTION_ATTEMPTS = 20;
let correcting = false;
async function openRequestedCorrection() {
  // Con più schede la apre quella che si vede
  if (readOnly || correcting || document.hidden || document.querySelector('dialog[open], .tour')) return;
  correcting = true;
  for (let attempt = 0; attempt < CORRECTION_ATTEMPTS; attempt += 1) {
    const latest = await loadState().catch(() => null);
    if (!latest?.correction) break;
    const match = latest.matches.find(({ id }) => id === latest.correction.id);
    if (match) {
      state = latest;
      await send('correction-opened').catch(() => {});
      // Nelle Impostazioni non si ridisegna: un modulo a metà andrebbe perso
      const redrawn = { redraw: currentView().id !== 'impostazioni' };
      editMatch(match, { issues: state.issues, columns: state.columns, refresh: () => refresh(redrawn) });
      break;
    }
    await new Promise((resolve) => { setTimeout(resolve, 1000); });
  }
  correcting = false;
}

function draw() {
  const view = currentView();
  shownView = view;
  find('tooltip').hidden = true;
  document.body.classList.toggle('fit', Boolean(view.fit));
  drawTabs(view);
  drawStatus();
  // Le sezioni con i filtri mostrano i soprannomi, le altre i nickname del gioco, per poterli correggere.
  // Con i danni dei teammates spenti nelle Impostazioni restano solo quelli dell'utente.
  const teammateDamage = Boolean(state.config.teammate_damage);
  showTeammateDamage(teammateDamage);
  const shown = teammateDamage ? state.matches : withoutTeammateDamage(state.matches, state.config.nickname);
  const allMatches = view.filtered ? withAliases(shown, state.aliases) : state.matches;
  if (view.filtered && !allMatches.some((match) => players(match).some(({ name }) => name === filters.player))) {
    filters.player = state.config.nickname;
  }
  const player = view.player ? filters.player : state.config.nickname;
  // "Conta anche le altre modalità" vale solo per l'utente e nelle sezioni che hanno la spunta
  const otherModes = view.others && filters.otherModes && player === state.config.nickname;
  const active = activeFilters(view);
  const matches = filterMatches(allMatches, { ...active, otherModes });
  find('hero').replaceChildren(...hero(view.hero));
  find('filters').replaceChildren(...(view.filtered ? filterControls(view, allMatches) : []));
  // filterBar: una sezione può aggiungere le sue scelte accanto ai filtri (il Multiplayer, la modalità)
  const context = { ...state, savedMatches: state.matches, allMatches, matches, filters: active, refresh, filterBar: find('filters') };
  const hasOthers = view.others && player === state.config.nickname && filterOthers(state.others, active).length;
  // Le sezioni con le loro modalità dicono da sole quando non c'è nulla da mostrare, tranne senza nessuna partita
  const isEmpty = view.filtered && (view.ownModes ? !state.matches.length && !state.others?.length
    : !hasOthers && !playerNames(matches).some(({ name }) => name === player));
  find('view').replaceChildren(
    notices(),
    isEmpty ? el('p', { class: 'empty' }, emptyText(player, active)) : view.draw(context));
}

// Il multiplayer scelto in una sezione non vale nelle altre, che restano su Quad, Duo o Trio
const activeFilters = (view) => ({ ...filters, multiplayer: Boolean(view.multiplayer) && filters.multiplayer });

function emptyText(player, active) {
  if (!state.matches.length) {
    return readOnly ? t('Il foglio non contiene ancora partite.')
      : t('Nessuna partita importata. Scegli la cartella degli screenshot nelle impostazioni.');
  }
  const text = t('Nessuna partita {mode} di {player} in questo periodo.', { mode: modeLabel(active), player });
  // Una ranked o un'amatoriale letta come Quad si corregge a mano
  const special = [RANKED, CASUAL].find((mode) => chosenModes(active).includes(mode));
  return special
    ? `${text} ${t('Le partite {mode} si riconoscono dal titolo della schermata di fine partita; se una è finita fra le Quad, scrivi {mode} come modalità nella finestra di correzione.', { mode: special })}`
    : text;
}

function notices() {
  return el('div', { class: 'messages' },
    readOnly ? null : setupNotice(state.config, currentView().id === 'impostazioni'),
    state.script_outdated ? scriptNotice(state.config) : null,
    (state.job?.errors ?? []).map((text) => el('p', { class: 'message', role: 'alert' }, `⚠ ${translated(text)}`)));
}

function drawTabs(current) {
  const problems = Object.keys(state.issues).length + (state.rejected?.length ?? 0) + (state.retakes?.length ?? 0);
  const tab = (view) => el('button', {
    class: view.group === 'main' ? 'main' : '', 'aria-current': view === current ? 'page' : null,
    onclick: () => { location.hash = view.id; }, onpointerenter: () => preload(view.hero),
  }, view.label, ...(view.id === 'controlli' && problems ? [' ', el('span', { class: 'badge' }, String(problems))] : []));
  // Il pulsante Aggiorna sta fra le statistiche di gioco e le sezioni di servizio
  find('game-tabs').replaceChildren(...VIEWS.filter(({ group }) => group !== 'tools').map(tab));
  find('tool-tabs').replaceChildren(...(readOnly ? [downloadLink()]
    : VIEWS.filter(({ group }) => group === 'tools').map(tab)));
}

// Nella pagina per gli amici, al posto delle sezioni di servizio: l'ultima release, qualunque sia il suo numero
const downloadLink = () => el('a', {
  class: 'download', href: LATEST_RELEASE, target: '_blank', rel: 'noopener', title: t('Ultima versione, su GitHub'),
}, el('strong', {}, t('Scarica BF WinMates')), el('small', {}, t('Gratuito, per Windows')));

function drawStatus() {
  if (readOnly) {
    find('status').replaceChildren(t('Sola lettura'));
    return;
  }
  find('status').replaceChildren(
    el('button', {
      class: 'primary', disabled: state.job.running,
      // Se il programma è chiuso, è refresh() a mostrare l'errore
      onclick: async () => { await send('refresh').catch(() => {}); refresh({ redraw: !isBusy() }); },
    }, state.job.running ? t('Aggiornamento…') : t('Aggiorna')),
    el('span', {}, translated(state.job.text)));
}

function filterControls(view, allMatches) {
  const active = activeFilters(view);
  const choose = (values) => { Object.assign(filters, values); draw(); };
  const change = (name, value) => choose({ [name]: value });
  // Si sceglie solo fra chi ha abbastanza partite in questa modalità: con meno i numeri non dicono nulla
  const names = playerNames(filterMatches(allMatches, { ...active, days: 0, otherModes: false }))
    .filter(({ name, matches }) => matches >= FREQUENT_MATCHES || name === state.config.nickname);
  if (!names.some(({ name }) => name === filters.player)) names.unshift({ name: filters.player, matches: 0 });
  const select = (label, name, options) => el('label', {}, label, el('select', {
    onchange: (event) => change(name, name === 'days' ? Number(event.target.value) : event.target.value),
  }, options.map(([value, text]) => el('option', { value: String(value), selected: value === filters[name] }, text))));

  if (view.ownModes) return [select(t('Periodo'), 'days', PERIODS)];
  return [
    select(t('Periodo'), 'days', PERIODS),
    el('div', { class: 'segmented', role: 'group', 'aria-label': t('Modalità') }, SCREENSHOT_MODES.map((mode) => el('button', {
      'aria-pressed': String(!active.multiplayer && mode === filters.mode), onclick: () => choose({ mode, multiplayer: false }),
    }, mode)), view.multiplayer ? el('button', {
      'aria-pressed': String(active.multiplayer), onclick: () => choose({ multiplayer: true }),
    }, t('Multiplayer')) : null),
    // Le ranked sono Quad: si possono guardare da sole o insieme alle altre. Le amatoriali solo da sole
    ...(hasRankedChoice(active) ? [el('div', { class: 'segmented', role: 'group', 'aria-label': 'Normal, Ranked, Casual' },
      RANKED_CHOICES.map((choice) => el('button', {
        'aria-pressed': String(choice === filters.ranked),
        onclick: () => { localStorage.setItem(RANKED_KEY, choice); change('ranked', choice); },
      }, RANKED_LABELS[choice])))] : []),
    ...(view.player ? [select(t('Giocatore'), 'player', names.map(({ name, matches }) => [name, `${name} (${matches})`]))] : []),
    // Dei compagni si conoscono solo le partite con lo screenshot; a ranked e amatoriali non si aggiunge altro
    ...(view.others && canCountOtherModes(active) && (!view.player || filters.player === state.config.nickname) ? [otherModesControl((checked) => {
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

// Accanto alla lingua, raggiungibile da ogni sezione: la guida iniziale (non nella pagina per gli amici)
const helpButton = () => el('button', {
  type: 'button', class: 'help', title: t('Guida iniziale'), 'aria-label': t('Guida iniziale'),
  onclick: () => { if (state) startTour(state.config); },
}, '?');
find('preferences').replaceChildren(...[readOnly ? null : helpButton(), languagePicker()].filter(Boolean));
find('tabs').setAttribute('aria-label', t('Sezioni'));
find('footer').replaceChildren(t('Progetto amatoriale, non affiliato a Electronic Arts né approvato da EA. Immagini di Battlefield 6 © Electronic Arts, dalla pagina Steam del gioco.'));
document.addEventListener('visibilitychange', showNewMatches);
setInterval(showNewMatches, WATCH_MS);
document.addEventListener('visibilitychange', openRequestedCorrection);
window.addEventListener('hashchange', () => {
  if (state) changePage(draw, VIEWS.indexOf(currentView()) > VIEWS.indexOf(shownView));
});
joinTopbar(document.querySelector('.topbar'));
keepProgramOpen(openRequestedCorrection);
refresh();
