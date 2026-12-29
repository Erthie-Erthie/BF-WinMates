// Le ranked della stagione in corso: gli RP dell'utente. Non hanno una scheda: l'andamento degli RP, con il rank, è
// in Personal Stats, gli RP di ogni partita in Partite, i valori letti nel gioco in Controlli.
// Gli RP si calcolano da posizione, kill e assist (stats.js) e si rimettono a posto con i valori letti nel gioco.
import { columnChart, LAST_DAYS, lineChart } from '../charts.js';
import { send } from '../data.js';
import { card, el, table, withDetail } from '../dom.js';
import * as format from '../format.js';
import { t, translated } from '../i18n.js';
import { average, gamesOf, isRanked, rankedProgress, seasonOf } from '../stats.js';

// Gli RP dell'utente nella stagione in corso; null se non c'è una stagione.
// points: gli RP di ogni partita per id, ricevuti se i conti partono da un valore letto, altrimenti senza costo d'ingresso.
// known: ci sono valori letti nel gioco, quindi si conoscono rank e RP totali.
// stray: i valori letti con una data fuori da ogni stagione; non contano, si vedono solo per poterli togliere.
export function rankedSeason(allMatches, me, allReadings = []) {
  const season = seasonOf(new Date().toLocaleDateString('sv'));
  if (!season) return null;
  const inSeason = (date) => seasonOf(date) === season;
  const games = gamesOf(me, allMatches.filter((match) => isRanked(match) && inSeason(match.date)));
  const readings = allReadings.filter(({ at }) => inSeason(at.slice(0, 10)));
  const stray = allReadings.filter(({ at }) => !seasonOf(at.slice(0, 10)));
  const progress = rankedProgress(season, games, readings);
  const known = progress.length > 0;
  const steps = new Map(progress.filter(({ match }) => match).map((step) => [step.match.id, step]));
  const points = new Map(games.map(({ match, player }) => [
    match.id, known ? steps.get(match.id)?.gained ?? null : player.rankedPoints]));
  return { season, readings, stray, progress, known, points };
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
      at: Date.parse(`${stepDate(first)}T00:00`), rank: first.match ? null : first.division.name, label: format.shortDate(stepDate(first)), value: start,
      tableLabel: t('{date} (partenza)', { date: format.date(stepDate(first)) }),
      title: t('{points} RP', { points: format.whole(start) }),
      lines: [first.match ? t('Prima della prima partita') : t('Letti nel gioco')],
    },
    ...days.map((step, i) => {
      const date = stepDate(step);
      return {
        at: Date.parse(step.match ? `${date}T${(step.match.time ?? '23:59').padStart(5, '0')}` : step.reading.at),
        label: format.shortDate(date), tableLabel: format.date(date), value: step.total, rank: step.division.name,
        title: t('{points} RP', { points: format.whole(step.total) }),
        lines: [format.date(date), step.division.name,
          t('{gain} RP nel giorno', { gain: format.signed(step.total - (i ? days[i - 1].total : start)) })],
      };
    }),
  ];
  // Il tooltip di un segmento: gli RP guadagnati o persi fra i due giorni e, se è cambiato, il rank
  const change = (from, to) => ({
    title: t('{points} RP', { points: format.signed(to.value - from.value) }),
    lines: [`${from.label} → ${to.label}`, ...(from.rank && from.rank !== to.rank ? [`${from.rank} → ${to.rank}`] : [])],
  });
  return {
    key: 'rp', title: t('Andamento degli RP'), wide: true,
    note: t('Dall’inizio della stagione {season}: alla partenza e alla fine di ogni giorno di gioco. La linea è verde quando gli RP salgono e rossa quando scendono', { season: season.name }),
    draw: () => lineChart(data, { format: format.whole, valueLabel: 'RP', bands: season.bands, change }),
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
        lines: [format.date(date), format.matchCount(played.length)],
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
export function readingsCard({ season, readings, stray }, refresh) {
  const now = new Date();
  const points = el('input', { inputmode: 'numeric', placeholder: 'RP', 'aria-label': 'RP', required: true });
  // Solo nella stagione in corso: una lettura con un'altra data non servirebbe ai conti
  const today = now.toLocaleDateString('sv');
  const date = el('input', { type: 'date', value: today, min: season.start, max: today, 'aria-label': t('Data'), required: true });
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
    readings.length + stray.length ? table([
      {
        label: t('Letti il'), text: true, get: (reading) => reading.at,
        show: (at, reading) => (stray.includes(reading) ? withDetail(format.dateTime(at), ` ${t('fuori stagione')}`) : format.dateTime(at)),
      },
      { label: 'RP', get: (reading) => reading.points, show: format.whole },
      {
        label: '', text: true, get: () => '',
        show: (_, reading) => el('button', { type: 'button', onclick: () => save(reading.at, '') }, t('Elimina')),
      },
    ], [...readings, ...stray].sort((a, b) => b.at.localeCompare(a.at)), { id: 'rp-letti' }) : null);
}
