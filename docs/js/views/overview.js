// Panoramica del giocatore scelto: numeri principali, migliori partite e andamento.
import { columnChart } from '../charts.js';
import { card, el } from '../dom.js';
import * as format from '../format.js';
import {
  bestGames, byDay, filterMatches, gamesOf, placements, players, summarize,
} from '../stats.js';

const LAST_DAYS = 30;

export function overview({ matches, allMatches, filters }) {
  const games = gamesOf(filters.player, matches);
  const summary = summarize(games);
  const days = byDay(games).slice(-LAST_DAYS);
  // Le migliori partite hanno già il loro periodo: il filtro non le riguarda
  const best = bestGames(gamesOf(filters.player, filterMatches(allMatches, { mode: filters.mode })));

  return el('div', { class: 'stack' },
    el('div', { class: 'tiles' },
      tile('Partite', format.whole(summary.matches)),
      tile('Vittorie', format.percent(summary.winRate), `${summary.wins} su ${summary.matches}`),
      tile('Top 3', format.percent(summary.top3Rate), `${summary.top3} su ${summary.matches}`),
      tile('Posizione media', format.decimal(summary.placement)),
      tile('Kill a partita', format.decimal(summary.kills), `Record: ${format.whole(summary.bestKills)}`),
      tile('Kill / morti', format.ratio(summary.killDeath), `${format.decimal(summary.deaths)} morti a partita`),
      tile('Assist a partita', format.decimal(summary.assists)),
      tile('Punteggio medio', format.whole(summary.score))),
    el('section', {},
      el('h2', {}, 'Migliori partite'),
      el('p', { class: 'note' }, `Le partite ${filters.mode} di ${filters.player} con il punteggio più alto`),
      el('div', { class: 'best' },
        bestCard('Oggi', best.today, filters.player),
        bestCard('Questa settimana', best.week, filters.player),
        bestCard('Di sempre', best.ever, filters.player))),
    el('div', { class: 'grid' },
      dailyAverage('Kill: media giornaliera', days, 'kills', format.decimal, summary.kills),
      dailyAverage('Punteggio: media giornaliera', days, 'score', format.whole, summary.score)),
    card('Piazzamenti', 'Quante volte la squadra è arrivata in ogni posizione', columnChart(
      placements(games).map(({ place, count }) => ({
        label: format.place(place), value: count, muted: place > 3,
        title: `${count} ${count === 1 ? 'volta' : 'volte'}`, lines: [`${format.place(place)} posto`],
      })),
      { format: format.whole, valueLabel: 'Partite', legend: ['Top 3', 'Altre posizioni'] })));
}

function tile(label, value, detail = '') {
  return el('div', { class: 'tile' },
    el('div', { class: 'label' }, label), el('div', { class: 'value' }, value),
    el('div', { class: 'detail' }, detail));
}

function bestCard(period, game, name) {
  if (!game) return tile(period, '–', 'Nessuna partita');
  const { match, player } = game;
  const mates = players(match).map((other) => other.name).filter((other) => other !== name);
  return el('div', { class: 'tile' },
    el('div', { class: 'label' }, period),
    el('div', { class: 'value' }, format.whole(player.score)),
    el('div', {}, `${format.place(match.placement)} posto · ${format.whole(player.kills)} kill · `
      + `${format.whole(player.deaths)} morti · ${format.whole(player.assists)} assist`),
    el('div', { class: 'detail' }, `${format.date(match.date)}, ${format.hour(match.time)}`),
    mates.length ? el('div', { class: 'detail' }, `Con ${mates.join(', ')}`) : null);
}

function dailyAverage(title, days, field, show, mean) {
  const data = days.map((day) => ({
    label: format.shortDate(day.date),
    tableLabel: format.date(day.date),
    value: day[field],
    title: show(day[field]),
    lines: [
      format.date(day.date),
      `${day.matches} ${day.matches === 1 ? 'partita' : 'partite'}, ${day.wins} vinte, ${day.top3} in top 3`,
    ],
  }));
  return card(title, `Ultimi ${LAST_DAYS} giorni di gioco. Linea tratteggiata: media del periodo ${show(mean)}`,
    columnChart(data, { format: show, axisFormat: format.whole, valueLabel: title, reference: { value: mean } }));
}
