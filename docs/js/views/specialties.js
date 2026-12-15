// Specialità: la statistica che il gioco mette in evidenza a fine partita,
// per il giocatore scelto e per i compagni con cui ha giocato di più. Solo battle royale (Quad o Duo, come nel filtro):
// quelle del multiplayer sono nella sua scheda.
import { chartGrid, horizontalBars } from '../charts.js';
import { card, el, table } from '../dom.js';
import * as format from '../format.js';
import {
  compareHighlight, FREQUENT_MATCHES, frequentTeammates, gamesOf, highlights,
} from '../stats.js';

// Usate anche dalla scheda Multiplayer, che ha le sue specialità
export const COLUMNS = [
  { label: 'Specialità', text: true, get: (row) => row.label },
  { label: 'Volte', get: (row) => row.times, show: format.whole },
  { label: 'Totale', get: (row) => row.total, show: format.whole },
  { label: 'Media', get: (row) => row.average, show: format.decimal },
  { label: 'Migliore', get: (row) => row.best, show: format.whole },
];

const COMPARISON = [
  { label: 'Giocatore', text: true, get: (row) => row.name },
  { label: 'Media', get: (row) => row.average, show: format.decimal, best: 'max' },
  { label: 'Migliore', get: (row) => row.best, show: format.whole, best: 'max' },
  { label: 'Totale', get: (row) => row.total, show: format.whole, best: 'max' },
  { label: 'Volte', get: (row) => row.times, show: format.whole, best: 'max' },
  { label: 'Partite', get: (row) => row.matches, show: format.whole },
  { label: 'Frequenza', get: (row) => row.share, show: format.percent, best: 'max' },
];

const MODES = [
  { key: 'giocatori', label: 'Per giocatore', draw: byPlayer },
  { key: 'confronto', label: 'Confronta una specialità', draw: comparison },
];

// Le scelte restano le stesse quando la pagina si ridisegna
let chosenMode = MODES[0];
let chosenHighlight = '';

export function specialties({ matches, allMatches, filters }) {
  const name = filters.player;
  const mine = gamesOf(name, matches);
  const together = mine.map(({ match }) => match);
  const people = [{ name, games: mine }, ...frequentTeammates(name, matches, allMatches)
    .map((mate) => ({ name: mate.name, games: gamesOf(mate.name, together) }))];

  const content = el('div');
  const buttons = MODES.map((mode) => el('button', { type: 'button', onclick: () => choose(mode) }, mode.label));
  function choose(mode) {
    chosenMode = mode;
    buttons.forEach((button, i) => button.setAttribute('aria-pressed', String(MODES[i] === mode)));
    content.replaceChildren(mode.draw(people));
  }
  choose(chosenMode);

  return el('div', { class: 'stack' },
    el('div', {}, el('div', { class: 'segmented', role: 'group', 'aria-label': 'Come mostrare le specialità' }, buttons)),
    content,
    el('p', { class: 'note' }, `Solo le partite ${filters.mode}: le specialità del multiplayer sono nella scheda Multiplayer. `
      + 'Totale, media e migliore contano solo le partite in cui il gioco ha assegnato la specialità: '
      + `nelle altre il valore non si conosce. Compaiono i compagni con almeno ${FREQUENT_MATCHES} partite insieme a ${name} in totale.`));
}

function byPlayer(people) {
  return el('div', { class: 'grid' }, people.map(({ name, games }, i) => card(
    name, null, el('p', { class: 'note' }, `${games.length} ${i ? 'partite insieme' : 'partite'}`),
    table(COLUMNS, highlights(games), { id: `specialita-${name}` }),
  )));
}

function comparison(people) {
  const available = highlights(people.flatMap(({ games }) => games));
  if (!available.length) return el('p', { class: 'empty' }, 'Nessuna specialità in questo periodo.');

  const detail = el('div');
  const select = el('select', { 'aria-label': 'Specialità', onchange: () => choose(select.value) },
    available.map(({ label, times }) => el('option', { value: label }, `${label} · ${times} ${times === 1 ? 'volta' : 'volte'}`)));
  function choose(label) {
    chosenHighlight = available.some((each) => each.label === label) ? label : available[0].label;
    select.value = chosenHighlight;
    detail.replaceChildren(highlightDetail(chosenHighlight, compareHighlight(chosenHighlight, people)));
  }
  choose(chosenHighlight);
  return el('div', { class: 'stack' },
    el('div', { class: 'team-choice' }, el('h2', { class: 'section' }, 'Specialità'), select), detail);
}

function highlightDetail(label, rows) {
  return el('div', { class: 'stack' },
    card(label, 'Dalla media più alta. Clicca un’intestazione per ordinare; ★ indica il valore migliore.',
      table(COMPARISON, rows, { id: 'specialita-confronto' })),
    chartGrid('specialita', [
      ranking('media', 'Valore medio', 'Nelle partite in cui è stata assegnata', rows, 'average', format.decimal),
      ranking('migliore', 'Valore migliore', 'In una sola partita', rows, 'best', format.whole),
      ranking('frequenza', 'Frequenza', 'In quante partite è stata assegnata', rows, 'share', format.percent, 1),
    ]));
}

function ranking(key, title, note, rows, field, show, max) {
  const known = rows.filter((row) => row.times).sort((a, b) => (b[field] || 0) - (a[field] || 0));
  return {
    key, title, note,
    draw: () => horizontalBars(known.map((row) => ({
      label: row.name,
      value: row[field],
      title: show(row[field]),
      lines: [row.name, `Assegnata ${row.times} ${row.times === 1 ? 'volta' : 'volte'} su ${row.matches} partite`],
    })), { format: show, max }),
  };
}
