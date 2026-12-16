// Le ranked della stagione in corso: il rank e gli RP dell'utente. Non hanno una scheda: rank e andamento degli RP
// sono in Personal Stats, gli RP di ogni partita in Partite, i valori letti nel gioco in Controlli.
// Gli RP si calcolano da posizione, kill e assist (stats.js) e si rimettono a posto con i valori letti nel gioco.
import { columnChart, lineChart } from '../charts.js';
import { send } from '../data.js';
import { card, el, table } from '../dom.js';
import * as format from '../format.js';
import { t, translated } from '../i18n.js';
import { average, gamesOf, isRanked, nextDivision, rankedProgress, seasonOf } from '../stats.js';
import { tile } from '../tiles.js';

const LAST_DAYS = 30;
const byTime = (a, b) => `${a.date}${a.time}`.localeCompare(`${b.date}${b.time}`);

// Gli RP dell'utente nella stagione in corso; null se non c'è una stagione.
// points: gli RP di ogni partita per id, ricevuti se i conti partono da un valore letto, altrimenti senza costo d'ingresso.
// known: ci sono valori letti nel gioco, quindi si conoscono rank e RP totali.
export function rankedSeason(allMatches, me, allReadings = []) {
  const season = seasonOf(new Date().toLocaleDateString('sv'));
  if (!season) return null;
  const inSeason = (date) => Boolean(date) && date >= season.start && (!season.end || date < season.end);
  const games = gamesOf(me, allMatches.filter((match) => isRanked(match) && inSeason(match.date)).sort(byTime));
  const readings = allReadings.filter(({ at }) => inSeason(at.slice(0, 10)));
  const progress = rankedProgress(season, games, readings);
  const known = progress.length > 0;
  const steps = new Map(progress.filter(({ match }) => match).map((step) => [step.match.id, step]));
  const points = new Map(games.map(({ match, player }) => [
    match.id, known ? steps.get(match.id)?.gained ?? null : player.rankedPoints]));
  return { season, readings, progress, known, points };
}

// Riquadri di rank e RP nel periodo, da mettere accanto agli altri. matches: le partite del periodo
export function rankedTiles({ season, progress, known, points }, matches) {
  const gained = matches.map(({ id }) => points.get(id)).filter(Number.isFinite);
  const total = gained.reduce((all, value) => all + value, 0);
  return [
    known ? rankTile(season, progress.at(-1)) : null,
    tile({
      icon: 'score', label: known ? t('RP nel periodo') : t('RP nel periodo, senza costo d’ingresso'),
      value: format.signed(total),
      detail: gained.length ? t('{n} a partita', { n: format.signed(total / gained.length) }) : null,
    }),
  ];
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

// I grafici degli RP: andamento nella stagione (solo con valori letti) e media giornaliera nel periodo
export function rankedCharts({ season, progress, known, points }, matches) {
  return [...(known ? [pointsChart(season, progress)] : []), dailyPoints(matches, points, known)];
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
  const days = [...Map.groupBy(counted, ({ date }) => date)].sort(([a], [b]) => a.localeCompare(b)).slice(-LAST_DAYS)
    .map(([date, played]) => {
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
export function readingsCard({ season, readings }, refresh) {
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
    el('p', { class: 'note' }, t('{season}, dal {date}', { season: season.name, date: format.date(season.start) })),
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
