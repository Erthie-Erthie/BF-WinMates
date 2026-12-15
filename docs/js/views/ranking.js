// La risposta principale della scheda Teammates: chi gioca meglio e con chi gioca meglio anche l'utente.
// Una voce per volta, scelta dall'utente, con due soli numeri per ogni teammate.
import { card, el, table } from '../dom.js';
import * as format from '../format.js';
import { PRIOR_MATCHES, rankTeammates } from '../stats.js';
import { comparison, tile } from '../tiles.js';

// his / yours: come dire nella frase "la sua media di kill è 8 e la tua è 6"
const METRICS = [
  { label: 'Kill', field: 'kills', show: format.decimal, unit: 'kill a partita', his: 'la sua media di kill', yours: 'la tua' },
  { label: 'K/D', field: 'killDeath', show: format.ratio, unit: 'di K/D', his: 'il suo K/D', yours: 'il tuo' },
  { label: 'KDA', field: 'kda', show: format.ratio, unit: 'di KDA', his: 'il suo KDA', yours: 'il tuo' },
  {
    label: 'Punteggio', field: 'score', show: format.whole, unit: 'punti a partita',
    his: 'il suo punteggio medio', yours: 'il tuo',
  },
];

// La scelta resta la stessa quando la pagina si ridisegna
let chosenMetric = METRICS[0];

// others: i teammates abituali; usual: le medie dell'utente con chiunque
export function ranking(me, others, usual) {
  const content = el('div', { class: 'stack' });
  const buttons = METRICS.map((metric) => el('button', { type: 'button', onclick: () => choose(metric) }, metric.label));

  function choose(metric) {
    chosenMetric = metric;
    buttons.forEach((button, i) => button.setAttribute('aria-pressed', String(METRICS[i] === metric)));
    const rows = rankTeammates(others, usual, metric.field);
    content.replaceChildren(...(rows.length > 1 ? [answers(rows, metric)] : []), rankingTable(me, rows, usual, metric));
  }
  choose(chosenMetric);
  return el('div', { class: 'stack' },
    el('div', {}, el('div', { class: 'segmented', role: 'group', 'aria-label': 'Cosa confrontare' }, buttons)), content);
}

function answers(rows, { show, unit, his, yours }) {
  const top = (field) => rows.reduce((best, row) => (row[field] > best[field] ? row : best));
  const [best, strongest, helpful] = [rows[0], top('weightedTheirs'), top('weightedMine')];
  const isSame = strongest === helpful;     // allora è anche il primo della classifica: basta un riquadro
  const winner = tile({
    icon: 'trophy', label: 'Il miglior teammate per te', value: best.name,
    detail: `Insieme avete vinto il ${format.percent(best.winRate)} delle partite, ${his} è ${show(best.theirs)} `
      + `e ${yours} è ${show(best.mine)}.${isSame ? ' È chi gioca meglio e con cui giochi meglio anche tu.' : ''}`,
  });
  return el('div', { class: 'tiles answers' }, winner, isSame ? [] : [
    tile({ icon: 'score', label: 'Chi gioca meglio', value: strongest.name, detail: `${show(strongest.theirs)} ${unit}` }),
    tile({ icon: 'assists', label: 'Con chi giochi meglio tu', value: helpful.name, detail: `Tu fai ${show(helpful.mine)} ${unit}` }),
  ]);
}

function rankingTable(me, rows, usual, { label, field, show }) {
  const mean = usual[field];
  // La stessa scala nelle due colonne, così le barre si possono confrontare
  const top = Math.max(...rows.flatMap(({ theirs, mine }) => [theirs, mine]).filter(Number.isFinite), mean || 0);
  const difference = (value, row) => (row.matches
    ? comparison(value, mean, show(Math.abs(value - mean))) : el('small', {}, 'la tua media con chiunque'));
  return card(`${label}: chi gioca meglio e con chi giochi meglio`,
    'Contano solo le partite giocate insieme. In alto chi va bene in entrambe le cose: si sommano le posizioni nelle '
      + `due classifiche, quindi un 2° e 2° batte un 1° e 5°. Chi ha poche partite viene avvicinato alla media: con ${PRIOR_MATCHES} `
      + 'il suo risultato conta per metà, poi sempre di più. '
      + 'Clicca un’intestazione per ordinare sui valori reali; al terzo clic torna l’ordine iniziale.',
    el('div', { class: 'ranking' }, table([
      {
        label: 'Teammate', text: true, get: (row) => row.name,
        show: (name, { matches }) => [name, matches ? el('small', {}, `${matches} partite`) : null],
      },
      { label: 'Quanto fa', get: (row) => row.theirs, show, bar: top },
      { label: 'Quanto fai tu insieme', get: (row) => row.mine, show: (value, row) => [show(value), difference(value, row)], bar: top },
    ], rows, { id: 'classifica-teammates', pinned: { name: me, mine: mean } })),
    el('p', { class: 'note' }, '▲ e ▼ dicono quanto fai in più o in meno rispetto alla tua media con chiunque.'));
}
