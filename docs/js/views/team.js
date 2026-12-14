// Un team scelto: confronto con le proprie medie, schede dei giocatori e grafici dedicati.
import { chartGrid, donut, horizontalBars } from '../charts.js';
import { el } from '../dom.js';
import * as format from '../format.js';
import { byDay, gamesOf, othersAverage, summarize } from '../stats.js';
import { comparison, tile } from '../tiles.js';
import { dailyChart, placementChart } from './overview.js';

const OTHERS = 'Altri';

export const teamLabel = ({ others, withFillers }) => others.join(', ') + (withFillers ? ' + altri' : '');

// mine: le medie dell'utente con qualunque squadra
export function teamDetail(me, team, mine) {
  const matches = team.games.map(({ match }) => match);
  const members = [me, ...team.others].map((name, i) => ({
    name, color: `s${i + 1}`, ...summarize(gamesOf(name, matches)),
  }));
  const names = members.map(({ name }) => name);
  const days = byDay(team.games);

  // Con chi ha riempito la squadra, così il totale è quello di tutta la squadra
  const split = (field) => {
    const rest = othersAverage(team.games, names, field);
    return [
      ...members.map((member) => ({ label: member.name, value: member[field], color: member.color })),
      ...(rest > 0 ? [{ label: OTHERS, value: rest, color: 'others' }] : []),
    ];
  };
  const share = (key, title, field, note, total) => ({
    key, title, note, draw: () => donut(split(field), { format: format.decimal, total }),
  });
  const perMatch = ({ kills, deaths, assists }) => `${format.decimal(kills)} kill, ${format.decimal(assists)} assist e `
    + `${format.decimal(deaths)} morti a partita`;
  const bars = (key, title, note, value, show, lines) => ({
    key, title, note,
    draw: () => horizontalBars([...members].sort((a, b) => (value(b) || 0) - (value(a) || 0)).map((member) => ({
      label: member.name, value: value(member), color: member.color, title: show(value(member)),
      lines: [member.name, lines(member)],
    })), { format: show }),
  });

  return el('div', { class: 'stack' },
    el('div', { class: 'tiles' },
      tile({
        icon: 'trophy', label: 'Vittorie', value: format.percent(team.winRate), rate: team.winRate,
        detail: `${team.wins} su ${team.matches}`, comparison: withUsual(team, mine, 'winRate', format.percent),
      }),
      tile({
        icon: 'podium', label: 'Top 3', value: format.percent(team.top3Rate), rate: team.top3Rate,
        detail: `${team.top3} su ${team.matches}`, comparison: withUsual(team, mine, 'top3Rate', format.percent),
      }),
      tile({
        icon: 'position', label: 'Posizione media', value: format.decimal(team.placement),
        comparison: withUsual(team, mine, 'placement', format.decimal),
      }),
      tile({
        icon: 'kills', label: 'Kill di squadra', value: format.decimal(team.squadKills),
        comparison: withUsual(team, mine, 'squadKills', format.decimal),
      }),
      tile({
        icon: 'damage', label: 'Danni di squadra', value: format.whole(team.squadDamage),
        comparison: withUsual(team, mine, 'squadDamage', format.whole),
      })),
    el('div', { class: 'members' }, members.map(memberCard)),
    chartGrid('team-grafici', [
      share('kill', 'Chi fa le kill', 'kills', 'Kill medie a partita di ogni giocatore', 'kill a partita'),
      share('assist', 'Chi fa gli assist', 'assists', 'Assist medi a partita di ogni giocatore', 'assist a partita'),
      bars('punteggio', 'Punteggio medio', 'A partita, dal più alto', (member) => member.score, format.whole,
        (member) => `${member.matches} partite`),
      bars('kd', 'Kill / morti', 'Kill totali divise per le morti totali', (member) => member.killDeath, format.ratio,
        perMatch),
      bars('kda', 'KDA', 'Kill e assist totali, sommati e divisi per le morti totali', (member) => member.kda, format.ratio,
        perMatch),
      placementChart(team.games),
      dailyChart('Kill di squadra: media giornaliera', days, 'squadKills', format.decimal, team.squadKills),
      dailyChart('Danni di squadra: media giornaliera', days, 'squadDamage', format.whole, team.squadDamage),
    ], { closed: true }));
}

function withUsual(team, mine, field, show) {
  const side = { 1: 'sopra la', '-1': 'sotto la', 0: 'uguale alla' }[Math.sign(team[field] - mine[field])];
  return comparison(team[field], mine[field], `${side} tua media (${show(mine[field])})`, field === 'placement');
}

function memberCard({ name, color, kills, deaths, assists, killDeath, kda, score }) {
  const figure = (value, label) => el('div', {}, el('strong', {}, value), el('span', {}, label));
  return el('div', { class: `member ${color}` },
    el('div', { class: 'avatar', 'aria-hidden': 'true' }, name.slice(0, 2).toUpperCase()),
    el('div', {}, el('h3', {}, name), el('div', { class: 'note' }, `${format.whole(score)} punti a partita`)),
    el('div', { class: 'figures' },
      figure(format.decimal(kills), 'kill'), figure(format.decimal(deaths), 'morti'),
      figure(format.decimal(assists), 'assist'), figure(format.ratio(killDeath), 'K/D'),
      figure(format.ratio(kda), 'KDA')));
}
