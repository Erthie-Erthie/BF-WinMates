// Specialità: la statistica che il gioco mette in evidenza a fine partita,
// per il giocatore scelto e per i compagni con cui ha giocato di più. Solo battle royale (Quad, ranked, Duo o Trio, come nel filtro):
// quelle del multiplayer sono nella sua scheda.
import { card, el, table } from '../dom.js';
import * as format from '../format.js';
import { t } from '../i18n.js';
import { matrixCard } from '../matrix.js';
import { FREQUENT_MATCHES, frequentTeammates, gamesOf, highlights, modeLabel } from '../stats.js';

// Usate anche dalla scheda Multiplayer, che ha le sue specialità
export const COLUMNS = [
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

// La scelta resta la stessa quando la pagina si ridisegna
let chosenMode = MODES[0];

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
    el('div', {}, el('div', { class: 'segmented', role: 'group', 'aria-label': t('Come mostrare le specialità') }, buttons)),
    content,
    el('p', { class: 'note' }, t('Solo le partite {mode}: le specialità del multiplayer sono nella scheda Multiplayer. Totale, media e migliore contano solo le partite in cui il gioco ha assegnato la specialità: nelle altre il valore non si conosce. Compaiono i compagni con almeno {n} partite insieme a {name} in totale.', { mode: modeLabel(filters), n: FREQUENT_MATCHES, name })));
}

function byPlayer(people) {
  return el('div', { class: 'grid' }, people.map(({ name, games }, i) => card(
    name, null, el('p', { class: 'note' }, gameCount(games.length, i > 0)),
    table(COLUMNS, highlights(games), { id: `specialita-${name}` }),
  )));
}

// "3 partite" per il giocatore, "3 partite insieme" per i compagni
function gameCount(n, isTogether) {
  if (isTogether) return n === 1 ? t('{n} partita insieme', { n }) : t('{n} partite insieme', { n });
  return format.matchCount(n);
}

// Una riga per specialità e una colonna per giocatore: la media e, fra parentesi, quante volte è stata assegnata e in
// quale parte delle sue partite
function comparison(people) {
  const available = highlights(people.flatMap(({ games }) => games));
  if (!available.length) return el('p', { class: 'empty' }, t('Nessuna specialità in questo periodo.'));

  const taken = new Map(people.map(({ name, games }) => [name, new Map(highlights(games).map((each) => [each.label, each]))]));
  const of = (highlight, player) => taken.get(player.key).get(highlight.key);
  return matrixCard('specialita', {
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
