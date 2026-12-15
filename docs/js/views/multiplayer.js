// Multiplayer: le modalità diverse dalle battle royale, una per volta o tutte insieme.
// In alto i tuoi numeri nel periodo (screenshot e partite registrate dai totali ufficiali), confrontati con la tua
// media di sempre in quella modalità; poi tutte le modalità a confronto, dai totali ufficiali; in fondo le partite.
import { card, el, table } from '../dom.js';
import * as format from '../format.js';
import {
  filterMatches, FREQUENT_MATCHES, gamesOf, highlights, isMultiplayer, MULTIPLAYER_MODES, officialGames, summarize,
} from '../stats.js';
import { comparison, tile } from '../tiles.js';
import { matchList } from './matches.js';
import { COLUMNS as HIGHLIGHT_COLUMNS } from './specialties.js';

const ALL = 'Tutte';
let chosen = ALL;       // resta la stessa quando la pagina si ridisegna

// Le modalità che l'utente non vuole vedere: la scelta resta salvata nel browser
const HIDDEN_KEY = 'hidden-modes';
const hidden = new Set(JSON.parse(localStorage.getItem(HIDDEN_KEY) ?? '[]'));

export function multiplayer(context) {
  const { allMatches, others = [], filters, config, official } = context;
  const me = config.nickname;
  const allTotals = official?.modes ?? {};        // solo nel programma: la pagina per gli amici non li ha
  // Con meno partite le medie dipendono troppo dal caso, e prenderebbero le ★
  const lifetime = Object.fromEntries(Object.entries(allTotals).filter(([, totals]) => totals.matches >= FREQUENT_MATCHES));
  const screenshots = filterMatches(allMatches.filter(isMultiplayer), { days: filters.days });
  const records = filterMatches(others.filter(isMultiplayer), { days: filters.days });
  const recent = (mode) => [...screenshots, ...records].filter((match) => match.mode === mode).length;
  const played = (mode) => (lifetime[mode]?.matches ?? 0) + recent(mode);
  const modes = MULTIPLAYER_MODES.filter(played).sort((a, b) => played(b) - played(a));
  if (!modes.length) {
    return el('p', { class: 'empty' }, 'Nessuna partita multiplayer: arriveranno con gli screenshot della schermata '
      + '"Your squad", oppure giocando con il programma aperto.');
  }

  const root = el('div', { class: 'stack' });
  const choose = (mode) => { chosen = mode; draw(); };
  const toggle = (mode) => {
    if (!hidden.delete(mode)) hidden.add(mode);
    localStorage.setItem(HIDDEN_KEY, JSON.stringify([...hidden]));
    draw();
  };
  function draw() {
    const shown = modes.filter((mode) => !hidden.has(mode));
    if (chosen !== ALL && !shown.includes(chosen)) chosen = ALL;
    const inMode = (list) => (chosen === ALL ? list : list.filter(({ mode }) => mode === chosen));
    const games = [...gamesOf(me, inMode(screenshots)), ...officialGames(inMode(records), me)];
    const usual = officialSummary(chosen === ALL ? Object.values(allTotals) : [allTotals[chosen]].filter(Boolean));
    root.replaceChildren(
      el('div', { class: 'segmented compact', role: 'group', 'aria-label': 'Modalità' },
        [ALL, ...shown].map((mode) => el('button', {
          type: 'button', 'aria-pressed': String(mode === chosen), onclick: () => choose(mode),
        }, mode))),
      results(summarize(games), usual),
      Object.keys(lifetime).length ? modeTable(lifetime, allTotals, choose, toggle) : null,
      specialtyTable(games),
      matchList({
        ...context, matches: inMode(screenshots), others: inMode(records),
        filters: { ...filters, otherModes: true, showMode: chosen === ALL, multiplayer: true },
      }));
  }
  draw();
  return root;
}

// I tuoi numeri nel periodo; ▲ e ▼ li confrontano con la tua media di sempre nella stessa modalità
function results(summary, usual) {
  if (!summary.matches) {
    return el('p', { class: 'note' }, `Nessuna partita ${chosen === ALL ? 'multiplayer' : chosen} in questo periodo `
      + 'fra gli screenshot e quelle registrate con il programma aperto.');
  }
  const versus = (field, show) => (usual.matches ? comparison(summary[field], usual[field], {
    show, text: `${show(summary[field]) === show(usual[field]) ? 'uguale alla' : `${summary[field] > usual[field] ? 'sopra' : 'sotto'} la`} `
      + `tua media di sempre (${show(usual[field])})`,
  }) : null);
  return el('div', { class: 'tiles' },
    tile({
      lead: true, icon: 'trophy', label: 'Vittorie', value: format.percent(summary.winRate), rate: summary.winRate,
      detail: `${summary.wins} su ${summary.matches} partite`, comparison: versus('winRate', format.percent),
    }),
    tile({ icon: 'kills', label: 'Kill a partita', value: format.decimal(summary.kills), comparison: versus('kills', format.decimal) }),
    tile({
      icon: 'ratio', label: 'Kill / morti', value: format.ratio(summary.killDeath),
      detail: `${format.decimal(summary.deaths)} morti a partita`, comparison: versus('killDeath', format.ratio),
    }),
    tile({ icon: 'assists', label: 'Assist a partita', value: format.decimal(summary.assists), comparison: versus('assists', format.decimal) }),
    tile({ icon: 'score', label: 'Punteggio medio', value: format.whole(summary.score), comparison: versus('score', format.whole) }),
    Number.isFinite(summary.killsPerMinute) ? tile({
      icon: 'clock', label: 'Kill al minuto', value: format.ratio(summary.killsPerMinute),
      comparison: versus('killsPerMinute', format.ratio),
    }) : null,
    Number.isFinite(summary.scorePerMinute) ? tile({
      icon: 'clock', label: 'Punti al minuto', value: format.whole(summary.scorePerMinute),
      comparison: versus('scorePerMinute', format.whole),
    }) : null,
    summary.damageMatches ? tile({
      icon: 'damage', label: 'Danni a partita', value: format.whole(summary.damage),
      detail: `Noti in ${summary.damageMatches} ${summary.damageMatches === 1 ? 'partita' : 'partite'}`,
    }) : null);
}

// Le medie di uno o più totali ufficiali: [{ matches, wins, kills, deaths, assists, score }]
function officialSummary(totals) {
  const total = (field) => totals.reduce((sum, each) => sum + (each[field] ?? 0), 0);
  const matches = total('matches');
  const perMatch = (field) => total(field) / matches;
  const perDeath = (value) => value / Math.max(1, total('deaths'));
  // Il tempo manca in alcune stagioni: kill e punteggio al minuto contano solo quelle in cui c'è (recorder.mode_totals)
  const minutes = total('seconds') / 60 || NaN;
  return {
    matches, wins: total('wins'), winRate: perMatch('wins'), kills: perMatch('kills'), deaths: perMatch('deaths'),
    assists: perMatch('assists'), score: perMatch('score'), killDeath: perDeath(total('kills')),
    killsPerMinute: total('timed_kills') / minutes, scorePerMinute: total('timed_score') / minutes,
  };
}

// Le specialità del multiplayer, separate da quelle delle battle royale (scheda Specialità). Solo le tue:
// in multiplayer la squadra è quasi sempre casuale
function specialtyTable(games) {
  const rows = highlights(games);
  if (!rows.length) return null;
  return card('Le tue specialità', `Le statistiche che il gioco ha messo in evidenza a fine partita, nelle partite `
    + `${chosen === ALL ? 'multiplayer' : chosen} con lo screenshot. Totale, media e migliore contano solo le partite in cui `
    + 'il gioco ha assegnato quella specialità. Quelle delle battle royale sono nella scheda Specialità.',
  table(HIGHLIGHT_COLUMNS, rows, { id: 'specialita-multiplayer' }));
}

// lifetime: le modalità con abbastanza partite; allTotals: tutte, per la riga "Tutte"; toggle: mostra o nasconde
function modeTable(lifetime, allTotals, choose, toggle) {
  const all = Object.entries(lifetime).map(([mode, totals]) => ({ mode, ...officialSummary([totals]) }))
    .sort((a, b) => b.matches - a.matches);
  const rows = all.filter(({ mode }) => !hidden.has(mode));
  const selected = rows.find(({ mode }) => mode === chosen);
  return card('Le tue modalità', 'Dai totali ufficiali del tuo account, da quando giochi: tutte le partite, anche quelle '
    + 'senza screenshot. Kill, morti e punteggio sono medie a partita; Kill/min e Punti/min sono divisi per il tempo '
    + `giocato in quella modalità. Compaiono le modalità con almeno ${FREQUENT_MATCHES} `
    + 'partite. Con i pulsanti sopra la tabella nascondi quelle che non ti interessano: spariscono anche dalla scelta in '
    + 'alto, ma la riga "Tutte" le comprende sempre tutte. Clicca una riga per vedere quella modalità.',
  el('div', { class: 'toggles', role: 'group', 'aria-label': 'Modalità da mostrare' },
    el('span', {}, 'Mostra'),
    all.map(({ mode }) => el('button', {
      type: 'button', 'aria-pressed': String(!hidden.has(mode)), onclick: () => toggle(mode),
    }, mode))),
  table([
    { label: 'Modalità', text: true, get: (row) => row.mode },
    { label: 'Partite', get: (row) => row.matches, show: format.whole },
    {
      label: 'Vittorie', get: (row) => row.winRate, best: 'max',
      show: (value, row) => [format.percent(value), el('small', { class: 'count' }, ` (${format.whole(row.wins)})`)],
    },
    { label: 'Kill', get: (row) => row.kills, show: format.decimal, best: 'max' },
    { label: 'Morti', get: (row) => row.deaths, show: format.decimal, best: 'min' },
    { label: 'K/D', get: (row) => row.killDeath, show: format.ratio, best: 'max' },
    { label: 'Punteggio', get: (row) => row.score, show: format.whole, best: 'max' },
    { label: 'Kill/min', get: (row) => row.killsPerMinute, show: format.ratio, best: 'max' },
    { label: 'Punti/min', get: (row) => row.scorePerMinute, show: format.whole, best: 'max' },
  ], rows, {
    id: 'modalita', selected, onRowClick: (row) => choose(row.mode),
    pinned: { mode: ALL, ...officialSummary(Object.values(allTotals)) },
  }));
}
