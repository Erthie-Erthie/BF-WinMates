// Specialità: la statistica che il gioco mette in evidenza a fine partita,
// per il giocatore scelto e per i compagni con cui ha giocato di più. Battle royale e multiplayer restano separati: si
// sceglie nel filtro. Nel multiplayer si può guardare anche una modalità sola.
import { card, el, table } from '../dom.js';
import * as format from '../format.js';
import { t } from '../i18n.js';
import { matrixCard } from '../matrix.js';
import {
  FREQUENT_MATCHES, frequentTeammates, gamesOf, highlights, isMultiplayer, MULTIPLAYER_MODES, modeLabel,
} from '../stats.js';

const COLUMNS = [
  { label: t('Specialità'), text: true, get: (row) => row.label },
  { label: t('Volte'), get: (row) => row.times, show: format.whole },
  { label: t('Totale'), get: (row) => row.total, show: format.whole },
  { label: t('Media'), get: (row) => row.average, show: format.decimal },
  { label: t('Migliore'), get: (row) => row.best, show: format.whole },
];

const MODES = [
  { label: t('Confronta le specialità'), draw: comparison },
  { label: t('Per giocatore'), draw: byPlayer },
];

// Le scelte restano le stesse quando la pagina si ridisegna
let chosenMode = MODES[0];
let multiplayerMode = '';       // vuoto: tutte le modalità multiplayer

export function specialties({ matches, allMatches, filters, filterBar }) {
  const name = filters.player;
  // Nel multiplayer la squadra è spesso casuale: compaiono i compagni con abbastanza partite multiplayer insieme
  const known = filters.multiplayer ? allMatches.filter(isMultiplayer) : allMatches;
  const content = el('div');
  const note = el('p', { class: 'note' });
  const buttons = MODES.map((mode) => el('button', { type: 'button', onclick: () => { chosenMode = mode; show(); } }, mode.label));
  const picker = filters.multiplayer ? multiplayerPicker(gamesOf(name, matches), show) : null;
  if (picker) filterBar.append(el('label', {}, t('Modalità'), picker));

  function show() {
    const mode = picker?.value;
    const mine = gamesOf(name, mode ? matches.filter((match) => match.mode === mode) : matches);
    const together = mine.map(({ match }) => match);
    const people = [{ name, games: mine }, ...frequentTeammates(name, together, known)
      .map((mate) => ({ name: mate.name, games: gamesOf(mate.name, together) }))];
    buttons.forEach((button, i) => button.setAttribute('aria-pressed', String(MODES[i] === chosenMode)));
    // Ordine e disposizione delle tabelle si ricordano a parte per il multiplayer, che ha altre specialità
    content.replaceChildren(chosenMode.draw(people, filters.multiplayer ? 'specialita-multiplayer' : 'specialita'));
    const values = { mode: mode || modeLabel(filters), n: FREQUENT_MATCHES, name };
    note.textContent = filters.multiplayer
      ? t('Solo le partite {mode} con lo screenshot. Totale, media e migliore contano solo le partite in cui il gioco ha assegnato la specialità: nelle altre il valore non si conosce. Compaiono i compagni con almeno {n} partite multiplayer insieme a {name} in totale.', values)
      : t('Solo le partite {mode} con lo screenshot. Totale, media e migliore contano solo le partite in cui il gioco ha assegnato la specialità: nelle altre il valore non si conosce. Compaiono i compagni con almeno {n} partite insieme a {name} in totale.', values);
  }
  show();

  return el('div', { class: 'stack' },
    el('div', {}, el('div', { class: 'segmented', role: 'group', 'aria-label': t('Come mostrare le specialità') }, buttons)),
    content, note);
}

// Tutte le modalità multiplayer insieme o una sola, fra quelle giocate nel periodo
function multiplayerPicker(games, changed) {
  const played = new Set(games.map(({ match }) => match.mode));
  const picker = el('select', { onchange: () => { multiplayerMode = picker.value; changed(); } },
    el('option', { value: '' }, t('Tutte le modalità')),
    MULTIPLAYER_MODES.filter((mode) => played.has(mode)).map((mode) => el('option', { value: mode }, mode)));
  picker.value = played.has(multiplayerMode) ? multiplayerMode : '';
  return picker;
}

function byPlayer(people, id) {
  return el('div', { class: 'grid' }, people.map(({ name, games }, i) => card(
    name, null, el('p', { class: 'note' }, gameCount(games.length, i > 0)),
    table(COLUMNS, highlights(games), { id: `${id}-${name}` }),
  )));
}

// "3 partite" per il giocatore, "3 partite insieme" per i compagni
function gameCount(n, isTogether) {
  if (isTogether) return n === 1 ? t('{n} partita insieme', { n }) : t('{n} partite insieme', { n });
  return format.matchCount(n);
}

// Una riga per specialità e una colonna per giocatore: la media e, fra parentesi, quante volte è stata assegnata e in
// quale parte delle sue partite
function comparison(people, id) {
  const available = highlights(people.flatMap(({ games }) => games));
  if (!available.length) return el('p', { class: 'empty' }, t('Nessuna specialità in questo periodo.'));

  const taken = new Map(people.map(({ name, games }) => [name, new Map(highlights(games).map((each) => [each.label, each]))]));
  const of = (highlight, player) => taken.get(player.key).get(highlight.key);
  return matrixCard(id, {
    title: t('Specialità a confronto'),
    explanation: t('In ogni riquadro la media della specialità e, fra parentesi, quante volte è stata assegnata e in quale percentuale delle partite del giocatore. ★ indica la media più alta. Trascina le intestazioni per riordinare righe e colonne; l’icona in alto a destra le inverte. Clicca una specialità per ordinare i giocatori secondo la media, un giocatore per ordinare le specialità secondo quante volte le ha prese; al terzo clic torna l’ordine di prima.'),
    axes: [
      { label: t('Specialità'), sortable: true, lines: available.map(({ label }) => ({ key: label, header: () => label })) },
      {
        label: t('Giocatore'), sortable: true, lines: people.map(({ name, games }) => ({
          key: name, matches: games.length, header: () => [name, el('small', {}, format.matchCount(games.length))],
        })),
      },
    ],
    compared: 1,
    value: (highlight, player) => of(highlight, player)?.average ?? NaN,
    sortValue: (highlight, player, axis) => of(highlight, player)?.[axis === 0 ? 'average' : 'times'] ?? NaN,
    show: (average, highlight, player) => {
      const times = of(highlight, player)?.times;
      return times ? [format.decimal(average), el('small', {}, ` (${times} · ${format.percent(times / player.matches)})`)] : null;
    },
  });
}
