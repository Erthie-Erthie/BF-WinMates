// La squadra: si sceglie chi c'era e si vede come va e chi fa cosa. Sotto, le squadre più giocate a confronto.
// Si scelgono le persone e non le combinazioni, che crescono troppo in fretta.
import { donut } from '../charts.js';
import { card, el, table } from '../dom.js';
import * as format from '../format.js';
import { contributions, FREQUENT_MATCHES, players, squad, teams } from '../stats.js';
import { comparison, tile } from '../tiles.js';

const TOP_SQUADS = 8;
const COLORS = ['s1', 's2', 's3', 's4'];

// Le voci che contano per una squadra: danni e posizione media dicono quasi le stesse cose
const KEY_RESULTS = [
  { label: 'Vittorie', field: 'winRate', show: format.percent, icon: 'trophy' },
  { label: 'Top 3', field: 'top3Rate', show: format.percent, icon: 'podium' },
  { label: 'Kill di squadra', field: 'squadKills', show: format.decimal, icon: 'kills' },
];

// La scelta resta la stessa quando la pagina si ridisegna
let picked = [];

const byName = (a, b) => a.localeCompare(b);
const keyOf = (names) => [...names].sort(byName).join('\n');
const matchCount = (count) => `${count} ${count === 1 ? 'partita' : 'partite'}`;
// "A", "A e B", "A, B e C"
const together = (names) => names.join(', ').replace(/, ([^,]*)$/, ' e $1');

// mates: i teammates abituali; mine: le medie dell'utente con chiunque
export function squads(me, mates, matches, mine) {
  const slots = Math.max(...matches.map((match) => players(match).length)) - 1;    // 3 in Quad, 1 in Duo
  const names = [...mates].sort((a, b) => b.matches - a.matches).map(({ name }) => name);
  const frequent = teams(me, matches, new Set(names))
    .filter((team) => team.matches >= FREQUENT_MATCHES).slice(0, TOP_SQUADS);
  const picker = el('div', { class: 'toggles', role: 'group', 'aria-label': 'Chi c’era in squadra' });
  const result = el('div', { class: 'stack' });
  const list = el('div');
  const chosen = card('La tua squadra', 'Scegli chi c’era insieme a te: contano tutte le partite in cui c’erano '
    + 'tutti quelli scelti, chiunque fosse negli altri posti. Il numero accanto a ogni nome dice quante partite '
    + 'restano aggiungendolo. ▲ e ▼ confrontano la squadra con la tua media con chiunque.', picker, result);
  chosen.classList.add('squad');

  function pick(choice) {
    picked = [...choice].sort(byName);
    const current = squad(me, matches, picked);
    picker.replaceChildren(el('span', {}, 'Tu +'), ...names.map((name) => chip(name, current)));
    result.replaceChildren(...(picked.length ? squadResult(me, current, mine)
      : [el('p', { class: 'note' }, 'Scegli almeno un teammate.')]));
    list.replaceChildren(squadTable(frequent, mine, (row) => {
      pick(row.others);
      chosen.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }));
  }

  function chip(name, current) {
    const isPicked = picked.includes(name);
    // Con un solo posto (Duo) un nome nuovo prende il posto di quello di prima
    const kept = slots > 1 ? picked : [];
    const count = isPicked ? current.matches : squad(me, matches, [...kept, name]).matches;
    const isFull = !isPicked && slots > 1 && picked.length >= slots;
    const button = el('button', {
      type: 'button', 'aria-pressed': String(isPicked), disabled: !isPicked && (isFull || !count),
      onclick: () => pick(isPicked ? picked.filter((other) => other !== name) : [...kept, name]),
    }, name, isFull ? null : el('small', {}, ` ${count}`));
    if (button.disabled) button.title = isFull ? 'La squadra è completa' : 'Mai in squadra con quelli scelti';
    return button;
  }

  // La scelta di prima, se ha ancora partite; altrimenti la squadra più giocata
  const isValid = picked.length && picked.every((name) => names.includes(name)) && squad(me, matches, picked).matches;
  pick(isValid ? picked : (frequent[0]?.others ?? names.slice(0, 1)));
  return el('div', { class: 'stack' }, chosen,
    card('Le squadre più giocate', `Quelle con almeno ${FREQUENT_MATCHES} partite. Ogni riga conta tutte le partite in `
      + 'cui c’erano quei teammates, quindi le righe possono condividere delle partite. La riga in alto è la tua media '
      + 'con chiunque. Clicca una riga per sceglierla come squadra.', list));
}

function squadResult(me, current, mine) {
  const members = [me, ...current.others];
  const share = (title, field, total) => el('div', {}, el('h3', {}, title),
    // "Altri" solo se qualcuno ha riempito la squadra
    donut(contributions(current.games, members, field).filter(({ name, value }) => name || value > 0)
      .map(({ name, value }, i) => ({ label: name ?? 'Altri', value, color: name ? COLORS[i] : 'others' })),
    { format: format.decimal, total }));
  const people = members.map((name) => ({ name, ...squad(name, current.games.map(({ match }) => match), []) }));
  return [
    el('h3', { class: 'squad-name' }, together(['Tu', ...current.others]), el('small', {}, ` ${matchCount(current.matches)}`)),
    el('div', { class: 'tiles' }, KEY_RESULTS.map(({ label, field, show, icon }) => tile({
      icon, label, value: show(current[field]),
      comparison: versusUsual(current[field], mine[field], show),
    }))),
    el('div', { class: 'grid' },
      share('Chi fa le kill', 'kills', 'kill a partita'),
      share('Chi fa gli assist', 'assists', 'assist a partita')),
    el('details', {}, el('summary', {}, 'Tutti i numeri dei giocatori'), table([
      { label: 'Giocatore', text: true, get: (row) => row.name },
      { label: 'Kill', get: (row) => row.kills, show: format.decimal, best: 'max' },
      { label: 'Assist', get: (row) => row.assists, show: format.decimal, best: 'max' },
      { label: 'Morti', get: (row) => row.deaths, show: format.decimal, best: 'min' },
      { label: 'K/D', get: (row) => row.killDeath, show: format.ratio, best: 'max' },
      { label: 'KDA', get: (row) => row.kda, show: format.ratio, best: 'max' },
      { label: 'Punteggio', get: (row) => row.score, show: format.whole, best: 'max' },
    ], people, { id: 'squadra-giocatori' })),
  ];
}

function versusUsual(value, usual, show) {
  const side = show(value) === show(usual) ? 'uguale alla' : `${value > usual ? 'sopra' : 'sotto'} la`;
  return comparison(value, usual, { show, text: `${side} tua media (${show(usual)})` });
}

function squadTable(rows, mine, onRowClick) {
  if (!rows.length) {
    return el('p', { class: 'note' }, `In questo periodo nessuna squadra ha almeno ${FREQUENT_MATCHES} partite.`);
  }
  const usual = { ...mine, others: ['chiunque'], isUsual: true };
  const selected = rows.find(({ others }) => keyOf(others) === keyOf(picked));
  return el('div', { class: 'ranking teams' }, table([
    {
      label: 'Tu con', text: true, get: (row) => together(row.others),
      show: (label, row) => [label, el('small', {}, matchCount(row.matches))],
    },
    ...KEY_RESULTS.map(({ label, field, show }) => ({
      label, get: (row) => row[field], bar: true,
      show: (value, row) => [show(value), row.isUsual ? null
        : comparison(value, mine[field], { show })],
    })),
  ], rows, { id: 'squadre', selected, onRowClick, pinned: usual }));
}
