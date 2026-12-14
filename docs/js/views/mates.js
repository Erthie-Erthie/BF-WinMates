// Confronto con i compagni: con chi si vince di più e che punteggi fanno.
// I dati sono sempre quelli delle partite dell'utente, quindi non si sceglie un altro giocatore.
import { chartGrid, horizontalBars } from '../charts.js';
import { card, el, table, withDetail } from '../dom.js';
import * as format from '../format.js';
import {
  byWinRate, FREQUENT_MATCHES, frequentTeammates, gamesOf, PRIOR_MATCHES, summarize, teams,
} from '../stats.js';
import { teamDetail, teamLabel } from './team.js';

const CHART_ROWS = 12;

const rate = (count) => (value, row) => withDetail(format.percent(value), ` ${row[count]}/${row.matches}`);
const RESULTS = [
  { label: 'Partite', get: (row) => row.matches, show: format.whole, bar: true },
  { label: 'Vittorie', get: (row) => row.winRate, show: rate('wins'), bar: 1 },
  { label: 'Vittorie pesate', get: (row) => row.weightedWinRate, show: format.percent, bar: 1, best: 'max' },
  { label: 'Top 3', get: (row) => row.top3Rate, show: rate('top3'), bar: 1, best: 'max' },
  { label: 'Pos. media', get: (row) => row.placement, show: format.decimal, best: 'min' },
];

// Fra i team no: molti hanno poche partite, e il valore migliore sarebbe un caso
const TEAM_RESULTS = RESULTS.map((column) => ({ ...column, best: null }));

// Le scelte restano le stesse quando la pagina si ridisegna
let pickedMates = [];
let chosenTeam = '';

export function mates({ matches, allMatches, config }) {
  const me = config.nickname;
  const others = frequentTeammates(me, matches, allMatches).sort(byWinRate);
  if (!others.length) {
    return el('p', { class: 'empty' },
      `In questo periodo non ci sono teammates con almeno ${FREQUENT_MATCHES} partite insieme a te in totale.`);
  }
  const mine = summarize(gamesOf(me, matches));
  const myTeams = teams(me, matches, new Set(others.map((mate) => mate.name)));

  return el('div', { class: 'stack' },
    card('Teammates abituali', 'La riga in alto sei tu e resta sempre in vista. Clicca un’intestazione per ordinare; '
      + '★ indica il valore migliore fra i teammates. KDA = (kill + assist) / morti.', table([
      { label: 'Giocatore', text: true, get: (row) => row.name },
      ...RESULTS,
      { label: 'Punteggio', get: (row) => row.score, show: format.whole, bar: true, best: 'max' },
      { label: 'Punteggio pesato', get: (row) => row.weightedScore, show: format.whole },
      { label: 'Kill', get: (row) => row.kills, show: format.decimal, bar: true, best: 'max' },
      { label: 'Morti', get: (row) => row.deaths, show: format.decimal, best: 'min' },
      { label: 'Assist', get: (row) => row.assists, show: format.decimal, bar: true, best: 'max' },
      { label: 'K/D', get: (row) => row.killDeath, show: format.ratio, best: 'max' },
      { label: 'KDA', get: (row) => row.kda, show: format.ratio, best: 'max' },
      { label: 'Le mie kill insieme', get: (row) => row.killsOfPlayer, show: format.decimal },
    ], others, { id: 'teammates', pinned: { name: me, ...mine } }),
    el('p', { class: 'note' }, 'I valori pesati tengono conto delle partite giocate insieme: con poche partite restano vicini '
      + `alla media generale, con ${PRIOR_MATCHES} il risultato reale conta per metà, poi sempre di più. `
      + `Compaiono solo i teammates con almeno ${FREQUENT_MATCHES} partite insieme in totale.`)),
    chartGrid('teammates', [
      ranking('vittorie', 'Vittorie insieme', `Percentuale pesata di vittorie con ogni teammate. Media generale: ${format.percent(mine.winRate)}`,
        others, { weighted: 'weightedWinRate', real: 'winRate', show: format.percent, max: 1 }),
      ranking('punteggio', 'Punteggio dei teammates', 'Punteggio medio pesato nelle partite insieme',
        [...others].sort((a, b) => b.weightedScore - a.weightedScore),
        { weighted: 'weightedScore', real: 'score', show: format.whole }),
    ]),
    teamSection(me, myTeams, mine));
}

function ranking(key, title, note, rows, { weighted, real, show, max }) {
  return {
    key, title, note,
    draw: () => horizontalBars(rows.slice(0, CHART_ROWS).map((row) => ({
      label: row.name,
      value: row[weighted],
      title: `${show(row[weighted])} pesato`,
      lines: [row.name, `Valore reale: ${show(row[real])}`, `${row.matches} partite insieme, ${row.wins} vinte`],
    })), { format: show, max }),
  };
}

const countMatches = (list) => list.reduce((total, { matches }) => total + matches, 0);

// I team possibili crescono in fretta, i teammates no: si sceglie con chi si giocava e la tabella mostra
// solo quei team. Sotto, i grafici del team evidenziato.
function teamSection(me, myTeams, mine) {
  const list = el('div', { class: 'team-list' });
  const detail = el('div', { class: 'stack team-detail' });
  const teamsWith = (names) => myTeams.filter(({ others }) => names.every((name) => others.includes(name)));

  const chips = [...new Set(myTeams.flatMap(({ others }) => others))]
    .map((name) => ({ name, total: countMatches(teamsWith([name])) }))
    .sort((a, b) => b.total - a.total)
    .map((mate) => ({ ...mate, button: el('button', { type: 'button', onclick: () => toggle(mate.name) }) }));

  function toggle(name) {
    if (pickedMates.includes(name)) pick(pickedMates.filter((other) => other !== name));
    else pick(teamsWith([...pickedMates, name]).length ? [...pickedMates, name] : [name]);
  }

  // Il team di prima, se c'è ancora; poi quello formato solo dai teammates scelti; poi il più frequente
  function pick(names, previous) {
    pickedMates = names;
    const found = teamsWith(names);
    const team = found.find(({ key }) => key === previous)
      ?? found.find(({ others }) => others.length === names.length) ?? found[0];
    chips.forEach(({ name, total, button }) => {
      const together = countMatches(teamsWith([...names, name]));
      button.setAttribute('aria-pressed', String(names.includes(name)));
      button.classList.toggle('apart', !together);
      button.replaceChildren(name, el('small', {}, ` ${together || total}`));
    });
    list.replaceChildren(teamTable(found, team, (chosen) => {
      show(chosen);
      detail.scrollIntoView({ behavior: 'smooth' });
    }));
    show(team);
  }

  function show(team) {
    chosenTeam = team.key;
    detail.replaceChildren(
      el('h2', { class: 'section' }, 'Grafici del team ', el('span', { class: 'names' }, teamLabel(team)),
        el('small', {}, ` ${team.matches} ${team.matches === 1 ? 'partita' : 'partite'}`)),
      teamDetail(me, team, mine),
    );
  }

  pick(teamsWith(pickedMates).length ? pickedMates : [], chosenTeam);
  return el('div', { class: 'stack' },
    card('I tuoi team', 'Risultati con la stessa formazione. Chi ha solo riempito la squadra compare come "altri". '
      + 'Scegli uno o più teammates per vedere solo i team in cui c’erano; il numero indica le partite. '
      + 'Chi non ha mai giocato con quelli scelti è sbiadito: premendolo si ricomincia da lui. '
      + 'Clicca una riga per vedere i grafici di quel team.',
    el('div', { class: 'toggles', role: 'group', 'aria-label': 'Teammates in squadra' },
      el('span', {}, 'In squadra con'), chips.map(({ button }) => button)), list),
    detail);
}

function teamTable(rows, selected, onRowClick) {
  return table([
    { label: 'Team', text: true, get: teamLabel },
    ...TEAM_RESULTS,
    { label: 'Kill squadra', get: (row) => row.squadKills, show: format.decimal, bar: true },
    { label: 'Danni squadra', get: (row) => row.squadDamage, show: format.whole, bar: true },
  ], rows, { id: 'team', selected, onRowClick });
}
