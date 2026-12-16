// Ranked: le battle royale ranked della stagione in corso. Il rank e gli RP dell'utente, i teammates con cui ne
// guadagna di più, l'andamento e le partite. Gli RP si calcolano da posizione, kill e assist (stats.js) e si
// rimettono a posto con i valori letti nel gioco.
import { chartGrid, columnChart, lineChart } from '../charts.js';
import { readOnly, send } from '../data.js';
import { card, el, table } from '../dom.js';
import * as format from '../format.js';
import { t, translated } from '../i18n.js';
import {
  average, filterMatches, frequentTeammates, gamesOf, isRanked, nextDivision, RANKED, rankedProgress, rankTeammates,
  seasonOf, summarize,
} from '../stats.js';
import { comparison, tile } from '../tiles.js';
import { matchList } from './matches.js';
import { placementChart } from './overview.js';

const LAST_DAYS = 30;
const byTime = (a, b) => `${a.date}${a.time}`.localeCompare(`${b.date}${b.time}`);

export function ranked(context) {
  const { allMatches, filters, config, refresh, ranked_points: allReadings = [] } = context;
  const me = config.nickname;
  const season = seasonOf(new Date().toLocaleDateString('sv'));
  if (!season) return el('p', { class: 'empty' }, t('Nessuna stagione ranked in corso.'));
  const inSeason = (date) => Boolean(date) && date >= season.start && (!season.end || date < season.end);
  const seasonMatches = allMatches.filter((match) => isRanked(match) && inSeason(match.date)).sort(byTime);
  const readings = allReadings.filter(({ at }) => inSeason(at.slice(0, 10)));
  const readingsPanel = readOnly ? null : readingsCard(readings, refresh);
  const intro = el('p', { class: 'note' }, t('{season}, dal {date}', { season: season.name, date: format.date(season.start) }));
  if (!seasonMatches.length && !readings.length) {
    return el('div', { class: 'stack' }, intro,
      el('p', { class: 'empty' }, t('Nessuna partita ranked in questa stagione. Le ranked si riconoscono dal titolo della schermata di fine partita; se una è finita fra le Quad, scrivi Ranked come modalità nella finestra di correzione.')),
      readingsPanel);
  }

  const progress = rankedProgress(season, gamesOf(me, seasonMatches), readings);
  const known = progress.length > 0;
  const steps = new Map(progress.filter(({ match }) => match).map((step) => [step.match.id, step]));
  // Gli RP di ogni partita dell'utente: ricevuti se i conti partono da un valore letto, altrimenti senza costo d'ingresso
  const points = new Map(gamesOf(me, seasonMatches).map(({ match, player }) => [
    match.id, known ? steps.get(match.id)?.gained ?? null : player.rankedPoints]));
  const matches = filterMatches(seasonMatches, { days: filters.days });
  const games = gamesOf(me, matches);
  const summary = summarize(games);

  return el('div', { class: 'stack' },
    intro,
    known ? null : readingsPanel,
    results(season, summary, matches.map(({ id }) => points.get(id)).filter(Number.isFinite), progress.at(-1)),
    teammatesCard(me, matches, allMatches, summary),
    chartGrid('ranked', [
      ...(known ? [pointsChart(season, progress)] : []),
      dailyPoints(matches, points, known),
      placementChart(games),
    ]),
    matchList({
      ...context, matches, others: [],
      filters: { ...filters, mode: RANKED, otherModes: false, rankedPoints: points },
    }),
    known ? readingsPanel : null);
}

// latest: l'ultimo passo di rankedProgress; manca se non ci sono valori letti nel gioco
function results(season, summary, gained, latest) {
  const total = gained.reduce((all, value) => all + value, 0);
  return el('div', { class: 'tiles' },
    latest ? rankTile(season, latest) : null,
    tile({
      icon: 'score', label: latest ? t('RP nel periodo') : t('RP nel periodo, senza costo d’ingresso'),
      value: format.signed(total),
      detail: gained.length ? t('{n} a partita', { n: format.signed(total / gained.length) }) : null,
    }),
    tile({
      icon: 'trophy', label: t('Vittorie'), value: format.percent(summary.winRate), rate: summary.winRate,
      detail: t('{wins} su {matches} partite', { wins: summary.wins, matches: summary.matches }),
    }),
    tile({
      icon: 'podium', label: 'Top 3', value: format.percent(summary.top3Rate), rate: summary.top3Rate,
      detail: t('{top3} su {ranked}', { top3: summary.top3, ranked: summary.ranked }),
    }),
    tile({ icon: 'position', label: t('Posizione media'), value: format.decimal(summary.placement) }),
    // Kill e assist insieme: valgono gli stessi RP
    tile({
      icon: 'kills', label: t('Kill a partita'), value: format.decimal(summary.kills),
      detail: t('{n} assist a partita', { n: format.decimal(summary.assists) }),
    }));
}

// Il rank attuale, con quanto manca alla divisione successiva
function rankTile(season, { total, division }) {
  const next = nextDivision(season, division);
  return tile({
    icon: 'trophy', label: t('Rank'), value: division.name,
    rate: next ? Math.min(1, Math.max(0, (total - division.threshold) / (next.threshold - division.threshold))) : 1,
    detail: next
      ? t('{points} RP · {missing} per {division}', {
        points: format.whole(total), missing: format.whole(Math.max(0, next.threshold - total)), division: next.name,
      })
      : t('{points} RP', { points: format.whole(total) }),
  });
}

// Con chi l'utente guadagna più RP. Si confrontano gli RP prima del costo d'ingresso: quello dei teammates dipende
// dal loro rank, che non si conosce.
function teammatesCard(me, matches, allMatches, summary) {
  const mates = frequentTeammates(me, matches, allMatches);
  if (!mates.length) return null;
  const rows = rankTeammates(mates, summary, 'rankedPoints');
  const mean = summary.rankedPoints;
  return card(t('Teammates in ranked'),
    t('I teammates abituali nelle partite ranked giocate insieme. RP di posizione, kill e assist di ogni partita, prima del costo d’ingresso, che dipende dal rank di ognuno. In alto chi ne guadagna di più e con cui ne guadagni di più anche tu; chi ha poche partite viene avvicinato alla media.'),
    el('div', { class: 'ranking' }, table([
      {
        label: t('Teammate'), text: true, get: (row) => row.name,
        show: (name, { matches: count }) => [name, count
          ? el('small', {}, count === 1 ? t('{n} partita', { n: count }) : t('{n} partite', { n: count })) : null],
      },
      { label: t('Vittorie insieme'), get: (row) => row.winRate, show: format.percent },
      { label: t('RP suoi a partita'), get: (row) => row.theirs, show: format.whole },
      {
        label: t('RP tuoi insieme'), get: (row) => row.mine,
        show: (value, row) => [format.whole(value), row.matches
          ? comparison(value, mean, { show: format.whole }) : el('small', {}, t('la tua media con chiunque'))],
      },
    ], rows, { id: 'teammates-ranked', pinned: { name: me, mine: mean } })),
    el('p', { class: 'note' }, t('▲ e ▼ dicono quanto fai in più o in meno rispetto alla tua media con chiunque.')));
}

const stepDate = ({ match, reading }) => (match ? match.date : reading.at.slice(0, 10));

// Gli RP nella stagione: il punto di partenza ricostruito, poi la fine di ogni giorno di gioco
function pointsChart(season, progress) {
  const days = [...new Map(progress.map((step) => [stepDate(step), step])).values()];
  const first = progress[0];
  const start = first.match ? first.total - first.gained : first.total;
  const data = [
    {
      at: Date.parse(stepDate(first)), label: format.shortDate(stepDate(first)), value: start,
      tableLabel: t('{date} (partenza)', { date: format.date(stepDate(first)) }),
      title: t('{points} RP', { points: format.whole(start) }),
      lines: [first.match ? t('Prima della prima partita') : t('Letti nel gioco')],
    },
    ...days.map((step, i) => {
      const date = stepDate(step);
      return {
        at: Date.parse(step.match ? `${date}T${(step.match.time ?? '23:59').padStart(5, '0')}` : step.reading.at),
        label: format.shortDate(date), tableLabel: format.date(date), value: step.total,
        title: t('{points} RP', { points: format.whole(step.total) }),
        lines: [format.date(date), step.division.name,
          t('{gain} RP nel giorno', { gain: format.signed(step.total - (i ? days[i - 1].total : start)) })],
      };
    }),
  ];
  return {
    key: 'rp', title: t('Andamento degli RP'), wide: true,
    note: t('Dall’inizio della stagione {season}: alla partenza e alla fine di ogni giorno di gioco', { season: season.name }),
    draw: () => lineChart(data, { format: format.whole, valueLabel: 'RP' }),
  };
}

// Gli RP medi a partita di ogni giorno, con il numero di partite nella barra
function dailyPoints(matches, points, known) {
  const counted = matches.filter(({ id }) => Number.isFinite(points.get(id)));
  const days = [...Map.groupBy(counted, ({ date }) => date)].slice(-LAST_DAYS).map(([date, played]) => {
    const value = average(played.map(({ id }) => points.get(id)));
    return {
      label: format.shortDate(date), tableLabel: format.date(date), value, count: played.length,
      title: t('{gain} RP a partita', { gain: format.signed(value) }),
      lines: [format.date(date), played.length === 1 ? t('{n} partita', { n: 1 }) : t('{n} partite', { n: played.length })],
    };
  });
  return {
    key: 'rp-giorno', title: t('RP a partita: media giornaliera'),
    note: known
      ? t('Ultimi {n} giorni di gioco, con il costo d’ingresso. Il numero nella barra indica le partite giocate quel giorno', { n: LAST_DAYS })
      : t('Ultimi {n} giorni di gioco, senza il costo d’ingresso. Il numero nella barra indica le partite giocate quel giorno', { n: LAST_DAYS }),
    draw: () => columnChart(days, {
      format: format.signed, axisFormat: format.whole, valueLabel: t('RP a partita'), countLabel: t('Partite'),
      reference: { label: t('Media'), value: average(counted.map(({ id }) => points.get(id))) },
    }),
  };
}

// Gli RP letti nel gioco, con il momento: da lì ripartono i conti. Si aggiungono e si tolgono qui.
function readingsCard(readings, refresh) {
  const now = new Date();
  const points = el('input', { inputmode: 'numeric', placeholder: 'RP', 'aria-label': 'RP', required: true });
  const date = el('input', { type: 'date', value: now.toLocaleDateString('sv'), 'aria-label': t('Data'), required: true });
  const time = el('input', { type: 'time', value: now.toTimeString().slice(0, 5), 'aria-label': t('Ora'), required: true });
  const error = el('p', { role: 'alert' });
  const save = async (at, value) => {
    try {
      await send('ranked-points', { at, points: value });
      await refresh();
    } catch (problem) {
      error.textContent = translated(problem.message);
    }
  };
  return card(t('I tuoi RP nel gioco'),
    t('Scrivi gli RP che vedi nel gioco e quando li hai letti. Servono a cominciare a stagione già iniziata e a rimettere a posto i conti dopo una partita senza screenshot o con RP diversi da quelli calcolati: da quel momento si riparte da questo valore, e le partite prima si ricavano andando all’indietro. Se il gioco ha dato a una partita RP diversi, puoi anche scriverli in quella partita, nel campo RP ricevuti.'),
    el('form', { onsubmit: (event) => { event.preventDefault(); save(`${date.value}T${time.value}`, points.value); } },
      el('div', { class: 'field group' }, points, date, time, el('button', { class: 'primary' }, t('Salva')))),
    error,
    readings.length ? table([
      {
        label: t('Letti il'), text: true, get: (reading) => reading.at,
        show: (at) => `${format.date(at.slice(0, 10))} ${at.slice(11, 16)}`,
      },
      { label: 'RP', get: (reading) => reading.points, show: format.whole },
      {
        label: '', text: true, get: () => '',
        show: (_, reading) => el('button', { type: 'button', onclick: () => save(reading.at, '') }, t('Elimina')),
      },
    ], [...readings].sort((a, b) => b.at.localeCompare(a.at)), { id: 'rp-letti' }) : null);
}
