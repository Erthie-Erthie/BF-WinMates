// La risposta principale della scheda Teammates: chi gioca meglio e con chi gioca meglio anche l'utente.
// In alto i riquadri sulle kill, sotto una tabella con tutte le voci: per ognuna quanto fa il teammate e quanto fa
// l'utente insieme a lui.
import { el } from '../dom.js';
import * as format from '../format.js';
import { t, tParts } from '../i18n.js';
import { matrixCard } from '../matrix.js';
import { PRIOR_MATCHES, rankTeammates } from '../stats.js';
import { comparison, tile } from '../tiles.js';
import { damageNote, teammateDamages } from './damage.js';

// count: in quante partite il valore è noto, da mostrare fra parentesi (i danni non si conoscono sempre).
// I danni solo se attivati nelle Impostazioni.
const METRICS = [
  { label: t('Kill'), field: 'kills', show: format.decimal },
  { label: 'K/D', field: 'killDeath', show: format.ratio },
  { label: 'KDA', field: 'kda', show: format.ratio },
  { label: t('Punteggio'), field: 'score', show: format.whole },
];
const metricsWithDamage = () => [
  ...METRICS, ...teammateDamages().map(({ label, field, count }) => ({ label, field, count, show: format.whole })),
];

// Solo con le ranked: gli RP prima del costo d'ingresso, che dipende dal rank di ognuno e dei teammates non si conosce
const RANKED_METRIC = { label: 'RP', field: 'rankedPoints', show: format.whole };

// L'ordine della tabella e i riquadri in alto seguono le kill, come la partita migliore
const MAIN = METRICS[0];

// others: i teammates abituali; usual: le medie dell'utente con chiunque; ranked: si guardano solo le ranked
export function ranking(me, others, usual, { ranked = false } = {}) {
  const metrics = ranked ? [...metricsWithDamage(), RANKED_METRIC] : metricsWithDamage();
  const rows = rankTeammates(others, usual, MAIN.field);
  const mates = rows.map(({ name }) => others.find((mate) => mate.name === name));
  return el('div', { class: 'stack' },
    rows.length > 1 ? answers(rows) : null, rankingTable(me, mates, usual, metrics, ranked));
}

function answers(rows) {
  const { show } = MAIN;
  const unit = t('kill a partita');
  const top = (field) => rows.reduce((best, row) => (row[field] > best[field] ? row : best));
  const [best, strongest, helpful] = [rows[0], top('weightedTheirs'), top('weightedMine')];
  const isSame = strongest === helpful;     // allora è anche il primo della classifica: basta un riquadro
  // "(▲ 12%)": quanto il valore è sopra o sotto la media generale
  const change = (value, usual) => comparison(value / usual, 1, { show: format.percent, inline: true });
  const withChange = (value, usual) => el('span', {}, show(value), ' ', change(value, usual));
  const winner = tile({
    icon: 'trophy', label: t('Il miglior teammate per te'), value: best.name,
    detail: [
      ...tParts('Insieme avete vinto il {wins} delle partite, la sua media di kill è {theirs} e la tua è {mine}.', {
        wins: el('strong', {}, format.percent(best.winRate)),
        theirs: withChange(best.theirs, best.usualTheirs),
        mine: withChange(best.mine, best.usualMine),
      }),
      isSame ? ` ${t('È chi gioca meglio e con cui giochi meglio anche tu.')}` : null,
    ],
  });
  return el('div', { class: 'tiles answers' }, winner, isSame ? [] : [
    // Le stesse medie generali del miglior teammate: quella dei teammates abituali e quella dell'utente con chiunque
    tile({
      icon: 'score', label: t('Chi gioca meglio'), value: strongest.name,
      detail: [`${show(strongest.theirs)} ${unit} `, change(strongest.theirs, strongest.usualTheirs)],
    }),
    tile({
      icon: 'assists', label: t('Con chi giochi meglio tu'), value: helpful.name,
      detail: [`${t('Tu fai {value} {unit}', { value: show(helpful.mine), unit })} `, change(helpful.mine, helpful.usualMine)],
    }),
  ]);
}

// Ogni cella: quanto fa il teammate e, sotto, quanto fa l'utente insieme a lui rispetto alla sua media con chiunque.
// La voce dell'utente, fissa per prima, ha le sue medie con chiunque.
function cell(value, { row, isMe }, { metric: { field, show, count } }, usual) {
  if (!Number.isFinite(value)) return null;
  const mine = isMe ? NaN : row.mine[field];
  return [
    show(value),
    count ? el('small', { class: 'count' }, ` (${row[count]})`) : null,
    Number.isFinite(mine) ? el('small', { class: 'mine' }, t('Tu: {value}', { value: show(mine) }), ' ',
      comparison(mine, usual[field], { show, inline: true })) : null,
  ];
}

function rankingTable(me, mates, usual, metrics, ranked) {
  const explanation = t('Contano solo le partite giocate insieme. Per ogni voce, in grande quanto fa il teammate, sotto quanto fai tu insieme a lui. Per primo chi va bene in entrambe le cose con le kill: si sommano le posizioni nelle due classifiche, quindi un 2° e 2° batte un 1° e 5°. Chi ha poche partite viene avvicinato alla media: con {n} il suo risultato conta per metà, poi sempre di più. Clicca una voce per ordinare sui valori del teammate; al terzo clic torna l’ordine di prima. Trascina le intestazioni per riordinare righe e colonne; l’icona in alto a destra le inverte.', { n: PRIOR_MATCHES });
  const rpNote = t('RP di posizione, kill e assist di ogni partita, prima del costo d’ingresso, che dipende dal rank di ognuno.');
  const line = (name, row, isMe = false) => ({
    key: name, row, isMe, pinned: isMe,
    header: () => [name, el('small', {}, isMe ? t('la tua media con chiunque') : format.matchCount(row.matches))],
  });
  return matrixCard('teammates', {
    title: t('Chi gioca meglio e con chi giochi meglio'),
    explanation: ranked ? `${explanation} ${rpNote}` : explanation,
    className: 'ranking metrics',
    axes: [
      { label: t('Teammate'), sortable: false, lines: [line(me, usual, true), ...mates.map((mate) => line(mate.name, mate))] },
      { label: t('Statistica'), sortable: true, lines: metrics.map((metric) => ({ key: metric.field, metric, header: () => metric.label })) },
    ],
    compared: 0,
    value: ({ row }, { metric }) => row[metric.field],
    show: (value, teammate, voice) => cell(value, teammate, voice, usual),
  },
  el('p', { class: 'note' }, t('▲ e ▼ dicono quanto fai in più o in meno rispetto alla tua media con chiunque. ★ indica il valore migliore fra i teammates.')),
  damageNote([usual, ...mates]));
}
