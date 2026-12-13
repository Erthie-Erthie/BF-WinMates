// Specialità: la statistica che il gioco mette in evidenza a fine partita,
// per il giocatore scelto e per i compagni con cui ha giocato di più.
import { card, el, table } from '../dom.js';
import * as format from '../format.js';
import { gamesOf, highlights, teammates } from '../stats.js';

const MIN_MATCHES = 5;

const COLUMNS = [
  { label: 'Specialità', text: true, value: (row) => row.label },
  { label: 'Volte', value: (row) => format.whole(row.times) },
  { label: 'Totale', value: (row) => format.whole(row.total) },
  { label: 'Media', value: (row) => format.decimal(row.average) },
  { label: 'Migliore', value: (row) => format.whole(row.best) },
];

export function specialties({ matches, filters }) {
  const name = filters.player;
  const mine = gamesOf(name, matches);
  const together = mine.map(({ match }) => match);
  const frequent = teammates(name, matches)
    .filter((mate) => mate.matches >= MIN_MATCHES)
    .sort((a, b) => b.matches - a.matches);

  return el('div', { class: 'stack' },
    el('p', { class: 'note' }, 'Quante volte il gioco ha assegnato ogni specialità e con quali valori: per esempio '
      + 'quante kill con i fucili d’assalto. Totale, media e migliore contano solo le partite in cui è stata assegnata.'),
    el('div', { class: 'grid' },
      playerCard(name, mine, 'partite'),
      frequent.map((mate) => playerCard(mate.name, gamesOf(mate.name, together), 'partite insieme'))),
    el('p', { class: 'note' }, `Compaiono i compagni con almeno ${MIN_MATCHES} partite insieme a ${name} nel periodo scelto.`));
}

function playerCard(name, games, unit) {
  return card(name, `${games.length} ${unit}`, table(COLUMNS, highlights(games)));
}
