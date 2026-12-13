// Confronto con i compagni: con chi si vince di più e che punteggi fanno.
// Le classifiche usano valori pesati sulle partite giocate, le tabelle mostrano anche quelli reali.
import { horizontalBars } from '../charts.js';
import { card, el, table } from '../dom.js';
import * as format from '../format.js';
import { gamesOf, PRIOR_MATCHES, squads, summarize, teammates } from '../stats.js';

const CHART_ROWS = 12;

const RESULTS = [
  { label: 'Partite', value: (row) => format.whole(row.matches) },
  { label: 'Vittorie', value: (row) => `${row.wins} (${format.percent(row.winRate)})` },
  { label: 'Vittorie pesate', value: (row) => format.percent(row.weightedWinRate) },
  { label: 'Top 3', value: (row) => `${row.top3} (${format.percent(row.top3Rate)})` },
  { label: 'Pos. media', value: (row) => format.decimal(row.placement) },
];

export function mates({ matches, filters }) {
  const name = filters.player;
  const others = teammates(name, matches);
  if (!others.length) return el('p', { class: 'empty' }, 'Nessun compagno in questo periodo.');
  const me = { name, ...summarize(gamesOf(name, matches)) };
  me.killsOfPlayer = me.kills;

  return el('div', { class: 'stack' },
    el('p', { class: 'note' }, 'I valori pesati tengono conto delle partite giocate insieme: con poche '
      + `partite restano vicini alla media generale, con ${PRIOR_MATCHES} il risultato reale conta per metà, `
      + 'poi sempre di più.'),
    el('div', { class: 'grid' },
      ranking('Vittorie insieme', `Percentuale pesata di vittorie di ${name} con ogni compagno. `
        + `Media generale: ${format.percent(me.winRate)}. Fra parentesi le partite insieme`,
      others, { weighted: 'weightedWinRate', real: 'winRate', show: format.percent, max: 1 }),
      ranking('Punteggio dei compagni', 'Punteggio medio pesato nelle partite insieme',
        [...others].sort((a, b) => b.weightedScore - a.weightedScore),
        { weighted: 'weightedScore', real: 'score', show: format.whole })),
    card('Tutti i compagni', `La prima riga è ${name}. Medie reali, tranne le colonne pesate.`, table([
      { label: 'Giocatore', text: true, value: (row) => row.name },
      ...RESULTS,
      { label: 'Punteggio', value: (row) => format.whole(row.score) },
      { label: 'Punteggio pesato', value: (row) => format.whole(row.weightedScore) },
      { label: 'Kill', value: (row) => format.decimal(row.kills) },
      { label: 'Morti', value: (row) => format.decimal(row.deaths) },
      { label: 'Assist', value: (row) => format.decimal(row.assists) },
      { label: 'K/D', value: (row) => format.ratio(row.killDeath) },
      { label: `Kill di ${name} insieme`, value: (row) => format.decimal(row.killsOfPlayer) },
    ], [me, ...others])),
    card('Squadre', 'Risultati con la stessa formazione, in ordine di vittorie pesate', table([
      { label: `${name} con`, text: true, value: (row) => row.others.join(', ') || 'nessuno' },
      ...RESULTS,
      { label: 'Kill squadra', value: (row) => format.decimal(row.squadKills) },
      { label: 'Danni squadra', value: (row) => format.whole(row.squadDamage) },
    ], squads(name, matches))));
}

function ranking(title, note, rows, { weighted, real, show, max }) {
  return card(title, note, horizontalBars(rows.slice(0, CHART_ROWS).map((row) => ({
    label: `${row.name} (${row.matches})`,
    value: row[weighted],
    title: `${show(row[weighted])} pesato`,
    lines: [row.name, `Valore reale: ${show(row[real])}`,
      `${row.matches} partite insieme, ${row.wins} vinte`],
  })), { format: show, max }));
}
