// Specialità: la statistica che il gioco mette in evidenza a fine partita,
// per il giocatore scelto e per i compagni con cui ha giocato di più.
import { card, el, table } from '../dom.js';
import * as format from '../format.js';
import { FREQUENT_MATCHES, frequentTeammates, gamesOf, highlights } from '../stats.js';

const COLUMNS = [
  { label: 'Specialità', text: true, get: (row) => row.label },
  { label: 'Volte', get: (row) => row.times, show: format.whole, bar: true },
  { label: 'Totale', get: (row) => row.total, show: format.whole },
  { label: 'Media', get: (row) => row.average, show: format.decimal },
  { label: 'Migliore', get: (row) => row.best, show: format.whole },
];

export function specialties({ matches, allMatches, filters }) {
  const name = filters.player;
  const mine = gamesOf(name, matches);
  const together = mine.map(({ match }) => match);
  const frequent = frequentTeammates(name, matches, allMatches);

  return el('div', { class: 'stack' },
    el('p', { class: 'note' }, 'Quante volte il gioco ha assegnato ogni specialità e con quali valori: per esempio '
      + 'quante kill con i fucili d’assalto. Totale, media e migliore contano solo le partite in cui è stata assegnata.'),
    el('div', { class: 'grid' },
      playerCard(name, mine, 'partite'),
      frequent.map((mate) => playerCard(mate.name, gamesOf(mate.name, together), 'partite insieme'))),
    el('p', { class: 'note' }, `Compaiono i compagni con almeno ${FREQUENT_MATCHES} partite insieme a ${name} in totale.`));
}

function playerCard(name, games, unit) {
  return card(name, `${games.length} ${unit}`, table(COLUMNS, highlights(games), { id: `specialita-${name}` }));
}
