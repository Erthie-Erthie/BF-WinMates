// Confronto con i compagni: in alto la classifica, sotto le altre informazioni, nascoste finché non si scelgono.
// I dati sono sempre quelli delle partite dell'utente, quindi non si sceglie un altro giocatore.
import { chartGrid, horizontalBars } from '../charts.js';
import { card, el, table, withDetail } from '../dom.js';
import * as format from '../format.js';
import {
  byWinRate, FREQUENT_MATCHES, frequentTeammates, gamesOf, PRIOR_MATCHES, summarize, teams,
} from '../stats.js';
import { ranking } from './ranking.js';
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

// Cosa confrontare nel grafico "Kill e morti". Le scale sono diverse: si guarda una voce per volta
const COMBAT = [
  { label: 'Kill a partita', field: 'kills', show: format.decimal },
  { label: 'Kill totali', field: 'totalKills', show: format.whole },
  { label: 'K/D', field: 'killDeath', show: format.ratio },
  { label: 'KDA', field: 'kda', show: format.ratio },
  { label: 'Morti a partita', field: 'deaths', show: format.decimal, lowerIsBetter: true },
];

// Le scelte restano le stesse quando la pagina si ridisegna
let chosenCombat = COMBAT[0];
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
    ranking(me, others, mine),
    chartGrid('teammates-altro', [
      {
        key: 'statistiche', title: 'Tutte le statistiche', wide: true,
        note: 'La riga in alto sei tu e resta sempre in vista. Clicca un’intestazione per ordinare; '
          + '★ indica il valore migliore fra i teammates. KDA = (kill + assist) / morti.',
        draw: () => statistics(me, others, mine),
      },
      {
        key: 'vittorie', title: 'Vittorie insieme',
        note: 'Percentuale reale di partite vinte con ogni teammate, con accanto le vittorie sulle partite giocate. '
          + `La tua media con chiunque: ${format.percent(mine.winRate)}`,
        draw: () => winChart(others),
      },
      {
        key: 'combattimento', title: 'Kill e morti dei teammates',
        note: 'Solo nelle partite insieme. Dal migliore: per le morti, chi muore meno. KDA = (kill + assist) / morti',
        draw: () => combatChart(others),
      },
      { key: 'team', title: 'I tuoi team', wide: true, plain: true, draw: () => teamSection(me, myTeams, mine) },
    ], { label: 'Altre informazioni', closed: true }));
}

function statistics(me, others, mine) {
  return el('div', {}, table([
    { label: 'Giocatore', text: true, get: (row) => row.name },
    ...RESULTS,
    { label: 'Punteggio', get: (row) => row.score, show: format.whole, bar: true, best: 'max' },
    { label: 'Kill', get: (row) => row.kills, show: format.decimal, bar: true, best: 'max' },
    { label: 'Morti', get: (row) => row.deaths, show: format.decimal, best: 'min' },
    { label: 'Assist', get: (row) => row.assists, show: format.decimal, bar: true, best: 'max' },
    { label: 'K/D', get: (row) => row.killDeath, show: format.ratio, best: 'max' },
    { label: 'KDA', get: (row) => row.kda, show: format.ratio, best: 'max' },
  ], others, { id: 'teammates', pinned: { name: me, ...mine } }),
  el('p', { class: 'note' }, 'Le vittorie pesate tengono conto delle partite giocate insieme: con poche partite restano vicine '
    + `alla tua media, con ${PRIOR_MATCHES} il risultato reale conta per metà, poi sempre di più. `
    + `Compaiono solo i teammates con almeno ${FREQUENT_MATCHES} partite insieme in totale.`));
}

function winChart(others) {
  const rows = others.filter(({ winRate }) => Number.isFinite(winRate))
    .sort((a, b) => b.winRate - a.winRate || b.matches - a.matches);
  return horizontalBars(rows.slice(0, CHART_ROWS).map((row) => ({
    label: row.name, value: row.winRate, detail: `${row.wins}/${row.matches}`, title: format.percent(row.winRate),
    lines: [row.name, `${row.matches} partite insieme, ${row.wins} vinte`],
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
      lines: [row.name, `${format.decimal(row.kills)} kill, ${format.decimal(row.assists)} assist e `
        + `${format.decimal(row.deaths)} morti a partita`, `${format.whole(row.totalKills)} kill in ${row.matches} partite insieme`],
    })), { format: show }));
  }
  choose(chosenCombat);
  return el('div', {},
    el('div', { class: 'segmented compact', role: 'group', 'aria-label': 'Cosa confrontare' }, buttons), bars);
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
