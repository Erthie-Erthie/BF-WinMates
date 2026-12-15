// I team: confronto fra le formazioni sulle sole voci che contano e, per quella scelta, chi fa cosa.
// Tutte le righe hanno le stesse colonne e la stessa scala, così si confrontano a colpo d'occhio.
import { card, el, table } from '../dom.js';
import * as format from '../format.js';
import { FREQUENT_MATCHES, gamesOf, summarize } from '../stats.js';
import { comparison } from '../tiles.js';

export const teamLabel = ({ others, withFillers }) => others.join(', ') + (withFillers ? ' + altri' : '');

const matchCount = (count) => `${count} ${count === 1 ? 'partita' : 'partite'}`;

// Danni e posizione media dicono quasi le stesse cose di kill e top 3: restano fuori
const KEY_RESULTS = [
  { label: 'Vittorie', field: 'winRate', show: format.percent },
  { label: 'Top 3', field: 'top3Rate', show: format.percent },
  { label: 'Kill di squadra', field: 'squadKills', show: format.decimal },
];

// rows: i team; mine: le medie dell'utente con chiunque, nella riga fissa in alto con cui si confronta ogni team
export function teamComparison(rows, mine, selected, onRowClick) {
  const usual = { ...mine, others: ['Tu con chiunque'], isUsual: true };
  // Con poche partite i valori dipendono molto dal caso
  const few = (row) => (row.matches < FREQUENT_MATCHES ? 'few' : '');
  return el('div', { class: 'ranking teams' }, table([
    {
      label: 'Team', text: true, get: teamLabel, cellClass: few,
      show: (label, row) => [label, el('small', {}, matchCount(row.matches))],
    },
    ...KEY_RESULTS.map(({ label, field, show }) => ({
      label, get: (row) => row[field], bar: true, cellClass: few,
      show: (value, row) => [show(value),
        row.isUsual ? null : comparison(value, mine[field], show(Math.abs(value - mine[field])))],
    })),
  ], rows, { id: 'team', selected, onRowClick, pinned: usual }),
  el('p', { class: 'note' }, '▲ e ▼ dicono quanto il team fa meglio o peggio della tua media con chiunque. '
    + `Sbiaditi i team con meno di ${FREQUENT_MATCHES} partite: i loro valori dipendono molto dal caso.`));
}

// Le medie a partita di ogni giocatore del team, nelle partite di quel team
export function teamMembers(me, team) {
  const matches = team.games.map(({ match }) => match);
  const members = [me, ...team.others].map((name) => ({ name, ...summarize(gamesOf(name, matches)) }));
  return card(`Chi fa cosa: ${teamLabel(team)}`,
    'Medie a partita di ogni giocatore, solo nelle partite di questo team. ★ indica il migliore. KDA = (kill + assist) / morti.',
    el('p', { class: 'note' }, matchCount(team.matches)),
    table([
      { label: 'Giocatore', text: true, get: (row) => row.name },
      { label: 'Kill', get: (row) => row.kills, show: format.decimal, bar: true, best: 'max' },
      { label: 'Assist', get: (row) => row.assists, show: format.decimal, bar: true, best: 'max' },
      { label: 'Morti', get: (row) => row.deaths, show: format.decimal, best: 'min' },
      { label: 'K/D', get: (row) => row.killDeath, show: format.ratio, best: 'max' },
      { label: 'KDA', get: (row) => row.kda, show: format.ratio, best: 'max' },
    ], members, { id: 'team-giocatori' }));
}
