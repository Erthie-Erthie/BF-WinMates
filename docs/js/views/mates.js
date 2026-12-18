// Confronto con i compagni: in alto la classifica, poi la squadra scelta, sotto le altre informazioni, nascoste
// finché non si scelgono. I dati sono sempre quelli delle partite dell'utente, quindi non si sceglie un altro giocatore.
import { chartGrid, horizontalBars } from '../charts.js';
import { el, table, withDetail } from '../dom.js';
import * as format from '../format.js';
import { t } from '../i18n.js';
import {
  byWinRate, chosenModes, FREQUENT_MATCHES, frequentTeammates, gamesOf, PRIOR_MATCHES, RANKED, summarize,
} from '../stats.js';
import { ranking } from './ranking.js';
import { damageColumns, damageNote } from './damage.js';
import { squads } from './team.js';

const CHART_ROWS = 12;

const rate = (count) => (value, row) => withDetail(format.percent(value), ` ${row[count]}/${row.matches}`);
const RESULTS = [
  { label: t('Partite'), get: (row) => row.matches, show: format.whole },
  { label: t('Vittorie'), get: (row) => row.winRate, show: rate('wins') },
  { label: t('Vittorie pesate'), get: (row) => row.weightedWinRate, show: format.percent, best: 'max' },
  { label: 'Top 3', get: (row) => row.top3Rate, show: rate('top3'), best: 'max' },
  { label: t('Pos. media'), get: (row) => row.placement, show: format.decimal, best: 'min' },
];

// Cosa confrontare nel grafico "Kill e morti". Le scale sono diverse: si guarda una voce per volta
const COMBAT = [
  { label: t('Kill a partita'), field: 'kills', show: format.decimal },
  { label: t('Kill totali'), field: 'totalKills', show: format.whole },
  { label: 'K/D', field: 'killDeath', show: format.ratio },
  { label: 'KDA', field: 'kda', show: format.ratio },
  { label: t('Morti a partita'), field: 'deaths', show: format.decimal, lowerIsBetter: true },
];

// Le scelte restano le stesse quando la pagina si ridisegna
let chosenCombat = COMBAT[0];

export function mates({ matches, allMatches, config, filters }) {
  const me = config.nickname;
  const others = frequentTeammates(me, matches, allMatches).sort(byWinRate);
  if (!others.length) {
    return el('p', { class: 'empty' },
      t('In questo periodo non ci sono teammates con almeno {n} partite insieme a te in totale.', { n: FREQUENT_MATCHES }));
  }
  const mine = summarize(gamesOf(me, matches));

  return el('div', { class: 'stack' },
    // Gli RP si confrontano solo fra partite ranked
    ranking(me, others, mine, { ranked: chosenModes(filters).join() === RANKED }),
    squads(me, others, matches, mine),
    chartGrid('teammates-altro', [
      {
        key: 'statistiche', title: t('Tutte le statistiche'), wide: true,
        note: t('La riga in alto sei tu e resta sempre in vista. Clicca un’intestazione per ordinare; ★ indica il valore migliore fra i teammates. KDA = (kill + assist) / morti.'),
        draw: () => statistics(me, others, mine),
      },
      {
        key: 'vittorie', title: t('Vittorie insieme'),
        note: t('Percentuale reale di partite vinte con ogni teammate, con accanto le vittorie sulle partite giocate. La tua media con chiunque: {rate}', { rate: format.percent(mine.winRate) }),
        draw: () => winChart(others),
      },
      {
        key: 'combattimento', title: t('Kill e morti dei teammates'),
        note: t('Solo nelle partite insieme. Dal migliore: per le morti, chi muore meno. KDA = (kill + assist) / morti'),
        draw: () => combatChart(others),
      },
    ], { label: t('Altre informazioni'), closed: true }));
}

function statistics(me, others, mine) {
  return el('div', {}, table([
    { label: t('Giocatore'), text: true, get: (row) => row.name },
    ...RESULTS,
    { label: t('Punteggio'), get: (row) => row.score, show: format.whole, best: 'max' },
    { label: t('Kill'), get: (row) => row.kills, show: format.decimal, best: 'max' },
    { label: t('Morti'), get: (row) => row.deaths, show: format.decimal, best: 'min' },
    { label: t('Assist'), get: (row) => row.assists, show: format.decimal, best: 'max' },
    { label: 'K/D', get: (row) => row.killDeath, show: format.ratio, best: 'max' },
    { label: 'KDA', get: (row) => row.kda, show: format.ratio, best: 'max' },
    ...damageColumns(),
  ], others, { id: 'teammates', pinned: { name: me, ...mine } }),
  damageNote([mine, ...others]),
  el('p', { class: 'note' }, t('Le vittorie pesate tengono conto delle partite giocate insieme: con poche partite restano vicine alla tua media, con {prior} il risultato reale conta per metà, poi sempre di più. Compaiono solo i teammates con almeno {n} partite insieme in totale.', { prior: PRIOR_MATCHES, n: FREQUENT_MATCHES })));
}

function winChart(others) {
  const rows = others.filter(({ winRate }) => Number.isFinite(winRate))
    .sort((a, b) => b.winRate - a.winRate || b.matches - a.matches);
  return horizontalBars(rows.slice(0, CHART_ROWS).map((row) => ({
    label: row.name, value: row.winRate, detail: `${row.wins}/${row.matches}`, title: format.percent(row.winRate),
    lines: [row.name, t('{matches} partite insieme, {wins} vinte', { matches: row.matches, wins: row.wins })],
  })), { format: format.percent, max: 1 });
}

function combatChart(others) {
  const bars = el('div');
  const buttons = COMBAT.map((each) => el('button', { type: 'button', onclick: () => choose(each) }, each.label));

  function choose(combat) {
    chosenCombat = combat;
    buttons.forEach((button, i) => button.setAttribute('aria-pressed', String(COMBAT[i] === combat)));
    const { field, show, lowerIsBetter } = combat;
    // I dati mancanti in fondo
    const rows = [...others].sort((a, b) => Number.isFinite(b[field]) - Number.isFinite(a[field])
      || (lowerIsBetter ? a[field] - b[field] : b[field] - a[field]));
    bars.replaceChildren(horizontalBars(rows.slice(0, CHART_ROWS).map((row) => ({
      label: row.name, value: row[field], title: show(row[field]),
      lines: [row.name,
        t('{kills} kill, {assists} assist e {deaths} morti a partita', {
          kills: format.decimal(row.kills), assists: format.decimal(row.assists), deaths: format.decimal(row.deaths),
        }),
        t('{kills} kill in {matches} partite insieme', { kills: format.whole(row.totalKills), matches: row.matches })],
    })), { format: show }));
  }
  choose(chosenCombat);
  return el('div', {},
    el('div', { class: 'segmented compact', role: 'group', 'aria-label': t('Cosa confrontare') }, buttons), bars);
}
