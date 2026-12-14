// Panoramica del giocatore scelto: numeri principali, migliori partite e andamento.
import { chartGrid, columnChart, lineChart } from '../charts.js';
import { el, heading } from '../dom.js';
import * as format from '../format.js';
import {
  bestGames, byDay, filterMatches, gamesOf, levels, placements, players, summarize,
} from '../stats.js';
import { comparison, tile } from '../tiles.js';

const LAST_DAYS = 30;

export function overview({ matches, allMatches, filters }) {
  const games = gamesOf(filters.player, matches);
  const summary = summarize(games);
  const days = byDay(games).slice(-LAST_DAYS);
  // Le migliori partite hanno già il loro periodo: il filtro non le riguarda
  const best = bestGames(gamesOf(filters.player, filterMatches(allMatches, { mode: filters.mode })));

  // Con un solo giorno di gioco non c'è un andamento da mostrare
  const average = (field, show, options) => {
    const latest = days.at(-1)?.[field];
    const several = days.length > 1;
    return {
      value: show(summary[field]),
      comparison: several
        ? comparison(latest, summary[field], `${show(latest)} nell’ultimo giorno`, field === 'placement') : null,
      trend: several ? days.map((day) => day[field]) : null,
      ...options,
    };
  };

  return el('div', { class: 'stack' },
    el('div', { class: 'tiles' },
      tile({
        ...average('winRate', format.percent), lead: true, icon: 'trophy', label: 'Vittorie',
        rate: summary.winRate, detail: `${summary.wins} su ${summary.matches} partite`,
      }),
      tile({
        ...average('top3Rate', format.percent), icon: 'podium', label: 'Top 3',
        rate: summary.top3Rate, detail: `${summary.top3} su ${summary.matches}`,
      }),
      tile({ ...average('placement', format.decimal), icon: 'position', label: 'Posizione media' }),
      tile({
        ...average('kills', format.decimal), icon: 'kills', label: 'Kill a partita',
        detail: `Record: ${format.whole(summary.bestKills)}`,
      }),
      tile({
        ...average('killDeath', format.ratio), icon: 'ratio', label: 'Kill / morti',
        detail: `${format.decimal(summary.deaths)} morti a partita`,
      }),
      tile({ ...average('assists', format.decimal), icon: 'assists', label: 'Assist a partita' }),
      tile({ ...average('score', format.whole), icon: 'score', label: 'Punteggio medio' })),
    el('section', {},
      heading('Migliori partite', `Le partite ${filters.mode} di ${filters.player} con il punteggio più alto`, 'section'),
      el('div', { class: 'best-games' },
        bestCard('Oggi', best.today, filters.player),
        bestCard('Questa settimana', best.week, filters.player),
        bestCard('Di sempre', best.ever, filters.player))),
    chartGrid('panoramica', [
      levelChart(levels(gamesOf(filters.player, filterMatches(allMatches, { days: filters.days })))),
      dailyChart('Kill: media giornaliera', days, 'kills', format.decimal, summary.kills),
      dailyChart('Punteggio: media giornaliera', days, 'score', format.whole, summary.score),
      dailyChart('Assist: media giornaliera', days, 'assists', format.decimal, summary.assists),
      placementChart(games),
    ]));
}

function bestCard(period, game, name) {
  if (!game) return el('div', { class: 'best-game' }, el('div', { class: 'label' }, period), el('p', { class: 'note' }, 'Nessuna partita'));
  const { match, player } = game;
  const mates = players(match).map((other) => other.name).filter((other) => other !== name);
  const figure = (value, label) => el('div', {}, el('strong', {}, format.whole(value)), el('span', {}, label));
  return el('div', { class: 'best-game' },
    el('div', { class: 'label' }, period, placeBadge(match.placement)),
    el('div', { class: 'value' }, format.whole(player.score), el('small', {}, ' punti')),
    el('div', { class: 'figures' },
      figure(player.kills, 'kill'), figure(player.deaths, 'morti'), figure(player.assists, 'assist')),
    el('div', { class: 'detail' }, `${format.date(match.date)}, ${format.hour(match.time)}`
      + `${mates.length ? ` · con ${mates.join(', ')}` : ''}`));
}

export function placeBadge(place) {
  const kind = place === 1 ? 'first' : place <= 3 && place ? 'podium' : '';
  return el('span', { class: `place ${kind}` }, format.place(place));
}

// Media di ogni giorno, con il numero di partite giocate scritto nella barra
export function dailyChart(title, days, field, show, mean) {
  return {
    key: `${field}-giorno`,
    title,
    note: `Ultimi ${LAST_DAYS} giorni di gioco. Il numero nella barra indica le partite giocate quel giorno`,
    draw: () => columnChart(days.slice(-LAST_DAYS).map((day) => ({
      label: format.shortDate(day.date),
      tableLabel: format.date(day.date),
      value: day[field],
      count: day.matches,
      title: show(day[field]),
      lines: [
        format.date(day.date),
        `${day.matches} ${day.matches === 1 ? 'partita' : 'partite'}, ${day.wins} vinte, ${day.top3} in top 3`,
      ],
    })), {
      format: show, axisFormat: format.whole, valueLabel: title, countLabel: 'Partite',
      reference: { label: 'Media', value: mean },
    }),
  };
}

// Il livello è del giocatore, non della modalità: contano sia le Quad sia le Duo
function levelChart(points) {
  const instant = ({ date, time }) => Date.parse(`${date}T${(time ?? '').padStart(5, '0')}`) || Date.parse(date);
  const gain = (value) => `${value < 0 ? '−' : '+'}${format.whole(Math.abs(value))} ${Math.abs(value) === 1 ? 'livello' : 'livelli'}`;
  return {
    key: 'livello',
    title: 'Crescita del livello',
    note: 'Il livello alla prima partita del periodo e alla fine di ogni giorno di gioco, contando Quad e Duo',
    wide: true,
    draw: () => el('div', {},
      points.length > 1 ? el('p', { class: 'note' }, `${gain(points.at(-1).level - points[0].level)} dal ${format.date(points[0].date)}`) : null,
      lineChart(points.map((point, i) => ({
        at: instant(point),
        label: format.shortDate(point.date),
        tableLabel: `${format.date(point.date)}${i ? '' : ' (prima partita)'}`,
        value: point.level,
        title: `Livello ${format.whole(point.level)}`,
        lines: [format.date(point.date), i ? `${gain(point.gained)} rispetto al punto prima` : 'Prima partita del periodo'],
      })), { format: format.whole, valueLabel: 'Livello' })),
  };
}

export function placementChart(games) {
  return {
    key: 'piazzamenti',
    title: 'Piazzamenti',
    note: 'Quante volte la squadra è arrivata in ogni posizione',
    draw: () => columnChart(placements(games).map(({ place, count }) => ({
      label: format.place(place), value: count, muted: place > 3,
      title: `${count} ${count === 1 ? 'volta' : 'volte'}`, lines: [`${format.place(place)} posto`],
    })), { format: format.whole, valueLabel: 'Partite', legend: ['Top 3', 'Altre posizioni'] }),
  };
}
