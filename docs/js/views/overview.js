// Personal Stats del giocatore scelto: numeri principali, migliori partite e andamento.
// Con le ranked anche il rank e gli RP dell'utente (views/ranked.js).
import { chartGrid, columnChart, lineChart, referenceIcon } from '../charts.js';
import { readOnly } from '../data.js';
import { attachTooltip, el, heading } from '../dom.js';
import * as format from '../format.js';
import { t } from '../i18n.js';
import {
  bestGames, byDayRunning, chosenModes, filterMatches, filterOthers, gamesOf, levels, modeLabel, officialGames, placements,
  players, RANKED, summarize, VICTORY,
} from '../stats.js';
import { comparison, tile } from '../tiles.js';
import { damageTiles } from './damage.js';
import { rankedCharts, rankedSeason, rankedTiles } from './ranked.js';

const LAST_DAYS = 30;

export function overview({ matches, allMatches, others, filters, config, ranked_points: readings }) {
  const isMe = filters.player === config.nickname;
  // Delle partite senza screenshot si conoscono solo i dati dell'utente
  const registered = isMe ? others : [];
  const withoutScreenshot = filterOthers(registered, filters);
  const games = [...gamesOf(filters.player, matches), ...officialGames(withoutScreenshot, filters.player)];
  const summary = summarize(games);
  const days = byDayRunning(games).slice(-LAST_DAYS);
  // Le migliori partite hanno già il loro periodo: il filtro non le riguarda
  const best = bestGames([
    ...gamesOf(filters.player, filterMatches(allMatches, { ...filters, days: 0, otherModes: filters.otherModes && isMe })),
    ...officialGames(filterOthers(registered, { ...filters, days: 0 }), filters.player),
  ]);
  // Rank e RP si conoscono solo per l'utente
  const ranked = isMe && chosenModes(filters).includes(RANKED) ? rankedSeason(allMatches, config.nickname, readings) : null;

  // Con un solo giorno di gioco non c'è un andamento da mostrare
  const average = (field, show, options) => {
    const latest = days.at(-1)?.[field];
    const several = days.length > 1;
    return {
      value: show(summary[field]),
      comparison: several
        ? comparison(latest, summary[field], {
          show, text: t('{value} nell’ultimo giorno', { value: show(latest) }), lowerIsBetter: field === 'placement',
        }) : null,
      trend: several ? days.map((day) => day[field]) : null,
      ...options,
    };
  };

  return el('div', { class: 'stack' },
    includedNote(withoutScreenshot, filters.mode),
    ranked && !ranked.known && !readOnly
      ? el('p', { class: 'note' }, t('Per vedere il rank e l’andamento degli RP, scrivi in Controlli gli RP che vedi nel gioco.'))
      : null,
    el('div', { class: 'tiles' },
      tile({
        ...average('winRate', format.percent), lead: true, icon: 'trophy', label: t('Vittorie'),
        rate: summary.winRate, detail: t('{wins} su {matches} partite', { wins: summary.wins, matches: summary.matches }),
      }),
      ranked ? rankedTiles(ranked, matches) : null,
      tile({
        ...average('top3Rate', format.percent), icon: 'podium', label: 'Top 3',
        rate: summary.top3Rate, detail: t('{top3} su {ranked}', { top3: summary.top3, ranked: summary.ranked }),
      }),
      tile({ ...average('placement', format.decimal), icon: 'position', label: t('Posizione media') }),
      tile({
        ...average('kills', format.decimal), icon: 'kills', label: t('Kill a partita'),
        detail: t('Record: {n}', { n: format.whole(summary.bestKills) }),
      }),
      tile({
        ...average('killDeath', format.ratio), icon: 'ratio', label: t('Kill / morti'),
        detail: t('{n} morti a partita', { n: format.decimal(summary.deaths) }),
      }),
      tile({ ...average('assists', format.decimal), icon: 'assists', label: t('Assist a partita') }),
      tile({ ...average('score', format.whole), icon: 'score', label: t('Punteggio medio') }),
      damageTiles(summary)),
    el('section', {},
      heading(t('Migliori partite'), t('Le partite {mode} di {player} con più kill. A parità contano K/D, KDA e punteggio', { mode: modeLabel(filters), player: filters.player }), 'section'),
      el('div', { class: 'best-games' },
        bestCard(t('Oggi'), best.today, filters.player),
        bestCard(t('Questa settimana'), best.week, filters.player),
        bestCard(t('Di sempre'), best.ever, filters.player))),
    chartGrid('panoramica', [
      dailyChart(t('Kill: media giornaliera'), days, 'kills', format.decimal, summary.kills),
      dailyChart(t('Punteggio: media giornaliera'), days, 'score', format.whole, summary.score),
      dailyChart(t('Assist: media giornaliera'), days, 'assists', format.decimal, summary.assists),
      ...(ranked ? rankedCharts(ranked, matches) : []),
      placementChart(games),
      // In fondo: interessa meno delle statistiche di gioco (chiesto dall'utente)
      levelChart(levels(gamesOf(filters.player, filterMatches(allMatches, { days: filters.days })))),
    ]));
}

// Quante partite senza screenshot sono comprese nei numeri qui sotto
function includedNote(records, mode) {
  const count = (list) => list.reduce((total, { matches }) => total + matches, 0);
  const same = count(records.filter((record) => record.mode === mode));
  const rest = count(records) - same;
  let text = '';
  if (same && rest) text = t('Comprese dai totali ufficiali: {same} {mode} senza screenshot e {rest} di altre modalità.', { same, mode, rest });
  else if (same) text = t('Comprese dai totali ufficiali: {same} {mode} senza screenshot.', { same, mode });
  else if (rest) text = t('Comprese dai totali ufficiali: {rest} di altre modalità.', { rest });
  return text ? el('p', { class: 'note' }, text) : null;
}

// Il risultato di una riga ricavata dai totali ufficiali: il posto esatto si conosce solo fino al terzo
function resultBadge({ matches, wins, top2, top3, top5, top10 }) {
  const badge = (text, kind = '') => el('span', { class: `place ${kind}` }, text);
  if (matches > 1) return badge(t('Vinte {wins} su {matches}', { wins, matches }));
  if (typeof top10 !== 'number') return wins ? badge(t('Vinta'), 'first') : badge(t('Non vinta'));
  if (top3) return placeBadge(wins ? 1 : top2 ? 2 : 3);
  return badge(top5 ? 'Top 5' : top10 ? 'Top 10' : t('Oltre 10°'));
}

// Se fra una lettura e l'altra è passato troppo tempo, il giorno della partita non è sicuro
export const playedOn = ({ date, official }) => (
  official && !date ? t('entro il {date}', { date: format.date(official.until.slice(0, 10)) }) : format.date(date));

function bestCard(period, game, name) {
  if (!game) return el('div', { class: 'best-game' }, el('div', { class: 'label' }, period), el('p', { class: 'note' }, t('Nessuna partita')));
  const { match, player } = game;
  const mates = players(match).map((other) => other.name).filter((other) => other !== name);
  const { killDeath, kda } = summarize([game]);
  const figure = (value, label) => el('div', {}, el('strong', {}, value), el('span', {}, label));
  const when = { date: format.date(match.date), hour: format.hour(match.time) };
  return el('div', { class: 'best-game' },
    el('div', { class: 'label' }, period, matchBadge(match)),
    el('div', { class: 'value' }, format.whole(player.kills), el('small', {}, ' ', t('kill'))),
    el('div', { class: 'figures' },
      figure(format.ratio(killDeath), 'K/D'), figure(format.ratio(kda), 'KDA'), figure(format.whole(player.deaths), t('morti')),
      figure(format.whole(player.assists), t('assist')), figure(format.whole(player.score), t('punti'))),
    el('div', { class: 'detail' }, match.official
      ? t('{date} · {mode}, senza screenshot', { date: playedOn(match), mode: match.mode })
      : mates.length
        ? t('{date}, {hour} · con {mates}', { ...when, mates: mates.join(', ') })
        : `${when.date}, ${when.hour}`));
}

function placeBadge(place) {
  const kind = place === 1 ? 'first' : place <= 3 && place ? 'podium' : '';
  return el('span', { class: `place ${kind}` }, format.place(place));
}

// Com'è andata una partita: la posizione o, nel multiplayer che non ce l'ha, il risultato
export function matchBadge({ official, outcome, placement }) {
  if (official) return resultBadge(official);
  if (!outcome) return placeBadge(placement);
  return el('span', { class: `place ${outcome === VICTORY ? 'first' : ''}` }, outcome === VICTORY ? t('Vinta') : t('Persa'));
}

// Le due letture dei grafici giornalieri: confronto con la media del periodo o con quella fino a ogni giorno
const averageModes = () => [
  {
    key: 'period', running: false, label: t('Media del periodo'),
    help: t('La linea tratteggiata è la media di tutte le partite del periodo. Le barre verdi indicano i giorni sopra questa media, quelle rosse i giorni sotto.'),
  },
  {
    key: 'running', running: true, label: t('Media progressiva'),
    help: t('La linea tratteggiata è, per ogni giorno, la media di tutte le partite giocate fino a quel giorno compreso: mostra come la media cresce o cala nel tempo. Ogni barra è verde se il giorno supera la media raggiunta in quel giorno, rossa se resta sotto.'),
  },
];

// Media di ogni giorno, con il numero di partite giocate scritto nella barra. La lettura scelta resta nel browser
function dailyChart(title, days, field, show, mean) {
  const storageKey = `average-mode-${field}`;
  const chart = (running) => columnChart(days.map((day) => ({
    label: format.shortDate(day.date),
    tableLabel: format.date(day.date),
    value: day[field],
    reference: day.sofar[field],
    count: day.matches,
    title: show(day[field]),
    lines: [
      format.date(day.date),
      day.matches === 1
        ? t('{n} partita, {wins} vinte, {top3} in top 3', { n: day.matches, wins: day.wins, top3: day.top3 })
        : t('{n} partite, {wins} vinte, {top3} in top 3', { n: day.matches, wins: day.wins, top3: day.top3 }),
      ...(running ? [t('Media fino a quel giorno: {value}', { value: show(day.sofar[field]) })] : []),
    ],
  })), {
    format: show, axisFormat: format.whole, valueLabel: title, countLabel: t('Partite'),
    reference: running
      ? { label: t('Media'), tableLabel: t('Media fino a quel giorno') }
      : { label: t('Media'), value: mean },
  });
  return {
    key: `${field}-giorno`,
    title,
    note: t('Ultimi {n} giorni di gioco. Il numero nella barra indica le partite giocate quel giorno', { n: LAST_DAYS }),
    draw: () => {
      const modes = averageModes();
      const holder = el('div');
      const choose = (chosen) => {
        buttons.forEach((button, i) => button.setAttribute('aria-pressed', String(modes[i] === chosen)));
        holder.replaceChildren(chart(chosen.running));
      };
      const buttons = modes.map((mode) => {
        const button = el('button', {
          type: 'button', 'aria-label': `${mode.label}. ${mode.help}`,
          onclick: () => {
            localStorage.setItem(storageKey, mode.key);
            choose(mode);
          },
        }, referenceIcon(mode.running));
        attachTooltip(button, mode.label, [mode.help]);
        return button;
      });
      choose(modes.find(({ key }) => key === localStorage.getItem(storageKey)) ?? modes[0]);
      return el('div', {}, el('div', { class: 'average-modes', role: 'group', 'aria-label': t('Media di confronto') }, buttons), holder);
    },
  };
}

// Il livello è del giocatore, non della modalità: contano tutte
function levelChart(points) {
  const instant = ({ date, time }) => Date.parse(`${date}T${(time ?? '').padStart(5, '0')}`) || Date.parse(date);
  const gain = (value) => {
    const n = format.whole(Math.abs(value));
    return `${value < 0 ? '−' : '+'}${Math.abs(value) === 1 ? t('{n} livello', { n }) : t('{n} livelli', { n })}`;
  };
  return {
    key: 'livello',
    title: t('Crescita del livello'),
    note: t('Il livello alla prima partita del periodo e alla fine di ogni giorno di gioco, contando tutte le modalità'),
    wide: true,
    draw: () => el('div', {},
      points.length > 1 ? el('p', { class: 'note' }, t('{gain} dal {date}', { gain: gain(points.at(-1).level - points[0].level), date: format.date(points[0].date) })) : null,
      lineChart(points.map((point, i) => ({
        at: instant(point),
        label: format.shortDate(point.date),
        tableLabel: i ? format.date(point.date) : t('{date} (prima partita)', { date: format.date(point.date) }),
        value: point.level,
        title: t('Livello {n}', { n: format.whole(point.level) }),
        lines: [format.date(point.date), i ? t('{gain} rispetto al punto prima', { gain: gain(point.gained) }) : t('Prima partita del periodo')],
      })), { format: format.whole, valueLabel: t('Livello') })),
  };
}

function placementChart(games) {
  return {
    key: 'piazzamenti',
    title: t('Piazzamenti'),
    note: t('Quante volte la squadra è arrivata in ogni posizione'),
    draw: () => columnChart(placements(games).map(({ place, count }) => ({
      label: format.place(place), value: count, muted: place > 3,
      title: format.timesCount(count),
      lines: [t('{place} posto', { place: format.place(place) })],
    })), { format: format.whole, valueLabel: t('Partite'), legend: ['Top 3', t('Altre posizioni')] }),
  };
}
