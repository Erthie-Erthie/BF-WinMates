// La risposta principale della scheda Teammates: chi gioca meglio e con chi gioca meglio anche l'utente.
// Una voce per volta, scelta dall'utente, con due soli numeri per ogni teammate.
import { card, el, table } from '../dom.js';
import * as format from '../format.js';
import { t, tParts } from '../i18n.js';
import { PRIOR_MATCHES, rankTeammates } from '../stats.js';
import { comparison, tile } from '../tiles.js';

// sentence: la frase del miglior teammate, "la sua media di kill è 8 e la tua è 6". values: { wins, theirs, mine },
// elementi della pagina; restituisce i pezzi della frase
const METRICS = [
  {
    label: t('Kill'), field: 'kills', show: format.decimal, unit: t('kill a partita'),
    sentence: (values) => tParts('Insieme avete vinto il {wins} delle partite, la sua media di kill è {theirs} e la tua è {mine}.', values),
  },
  {
    label: 'K/D', field: 'killDeath', show: format.ratio, unit: t('di K/D'),
    sentence: (values) => tParts('Insieme avete vinto il {wins} delle partite, il suo K/D è {theirs} e il tuo è {mine}.', values),
  },
  {
    label: 'KDA', field: 'kda', show: format.ratio, unit: t('di KDA'),
    sentence: (values) => tParts('Insieme avete vinto il {wins} delle partite, il suo KDA è {theirs} e il tuo è {mine}.', values),
  },
  {
    label: t('Punteggio'), field: 'score', show: format.whole, unit: t('punti a partita'),
    sentence: (values) => tParts('Insieme avete vinto il {wins} delle partite, il suo punteggio medio è {theirs} e il tuo è {mine}.', values),
  },
];

// Solo con le ranked: gli RP prima del costo d'ingresso, che dipende dal rank di ognuno e dei teammates non si conosce
const RANKED_METRIC = {
  label: 'RP', field: 'rankedPoints', show: format.whole, unit: t('RP a partita'),
  note: t('RP di posizione, kill e assist di ogni partita, prima del costo d’ingresso, che dipende dal rank di ognuno.'),
  sentence: (values) => tParts('Insieme avete vinto il {wins} delle partite, i suoi RP medi sono {theirs} e i tuoi {mine}.', values),
};

// La scelta resta la stessa quando la pagina si ridisegna
let chosenMetric = METRICS[0];

// others: i teammates abituali; usual: le medie dell'utente con chiunque; ranked: si guardano solo le ranked
export function ranking(me, others, usual, { ranked = false } = {}) {
  const metrics = ranked ? [...METRICS, RANKED_METRIC] : METRICS;
  const content = el('div', { class: 'stack' });
  const buttons = metrics.map((metric) => el('button', { type: 'button', onclick: () => choose(metric) }, metric.label));

  function choose(metric) {
    chosenMetric = metric;
    buttons.forEach((button, i) => button.setAttribute('aria-pressed', String(metrics[i] === metric)));
    const rows = rankTeammates(others, usual, metric.field);
    content.replaceChildren(...(rows.length > 1 ? [answers(rows, metric)] : []), rankingTable(me, rows, usual, metric));
  }
  choose(metrics.includes(chosenMetric) ? chosenMetric : METRICS[0]);
  return el('div', { class: 'stack' },
    el('div', {}, el('div', { class: 'segmented', role: 'group', 'aria-label': t('Cosa confrontare') }, buttons)), content);
}

function answers(rows, { show, unit, sentence }) {
  const top = (field) => rows.reduce((best, row) => (row[field] > best[field] ? row : best));
  const [best, strongest, helpful] = [rows[0], top('weightedTheirs'), top('weightedMine')];
  const isSame = strongest === helpful;     // allora è anche il primo della classifica: basta un riquadro
  // Il valore seguito da "(▲ 12%)": quanto è sopra o sotto la media generale
  const withChange = (value, usual) => el('span', {}, show(value), ' ',
    comparison(value / usual, 1, { show: format.percent, inline: true }));
  const winner = tile({
    icon: 'trophy', label: t('Il miglior teammate per te'), value: best.name,
    detail: [
      ...sentence({
        wins: el('strong', {}, format.percent(best.winRate)),
        theirs: withChange(best.theirs, best.usualTheirs),
        mine: withChange(best.mine, best.usualMine),
      }),
      isSame ? ` ${t('È chi gioca meglio e con cui giochi meglio anche tu.')}` : null,
    ],
  });
  return el('div', { class: 'tiles answers' }, winner, isSame ? [] : [
    tile({ icon: 'score', label: t('Chi gioca meglio'), value: strongest.name, detail: `${show(strongest.theirs)} ${unit}` }),
    tile({
      icon: 'assists', label: t('Con chi giochi meglio tu'), value: helpful.name,
      detail: t('Tu fai {value} {unit}', { value: show(helpful.mine), unit }),
    }),
  ]);
}

function rankingTable(me, rows, usual, { label, field, show, note }) {
  const mean = usual[field];
  const difference = (value, row) => (row.matches
    ? comparison(value, mean, { show }) : el('small', {}, t('la tua media con chiunque')));
  const explanation = t('Contano solo le partite giocate insieme. In alto chi va bene in entrambe le cose: si sommano le posizioni nelle due classifiche, quindi un 2° e 2° batte un 1° e 5°. Chi ha poche partite viene avvicinato alla media: con {n} il suo risultato conta per metà, poi sempre di più. Clicca un’intestazione per ordinare sui valori reali; al terzo clic torna l’ordine iniziale.', { n: PRIOR_MATCHES });
  return card(t('{label}: chi gioca meglio e con chi giochi meglio', { label }),
    note ? `${note} ${explanation}` : explanation,
    el('div', { class: 'ranking' }, table([
      {
        label: t('Teammate'), text: true, get: (row) => row.name,
        show: (name, { matches }) => [name, matches
          ? el('small', {}, matches === 1 ? t('{n} partita', { n: matches }) : t('{n} partite', { n: matches })) : null],
      },
      { label: t('Quanto fa'), get: (row) => row.theirs, show },
      { label: t('Quanto fai tu insieme'), get: (row) => row.mine, show: (value, row) => [show(value), difference(value, row)] },
    ], rows, { id: 'classifica-teammates', pinned: { name: me, mine: mean } })),
    el('p', { class: 'note' }, t('▲ e ▼ dicono quanto fai in più o in meno rispetto alla tua media con chiunque.')));
}
