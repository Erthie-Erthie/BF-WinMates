// La squadra: si sceglie chi c'era e si vede come va e chi fa cosa. Sotto, le squadre più giocate a confronto.
// Si scelgono le persone e non le combinazioni, che crescono troppo in fretta.
import { donut } from '../charts.js';
import { card, el, table } from '../dom.js';
import * as format from '../format.js';
import { contributions, FREQUENT_MATCHES, players, squad, teams } from '../stats.js';
import { comparison, tile } from '../tiles.js';

const TOP_SQUADS = 8;
const COLORS = ['s1', 's2', 's3', 's4'];

// Le voci che contano per una squadra: danni e posizione media dicono quasi le stesse cose.
// count: il numero effettivo, scritto fra parentesi dopo la percentuale
const KEY_RESULTS = [
  { label: 'Vittorie', field: 'winRate', count: 'wins', show: format.percent, icon: 'trophy' },
  { label: 'Top 3', field: 'top3Rate', count: 'top3', show: format.percent, icon: 'podium' },
  { label: 'Media kill di squadra', field: 'squadKills', show: format.decimal, icon: 'kills' },
];
const withCount = ({ field, count, show }, row) => [show(row[field]), count ? el('small', { class: 'count' }, `(${row[count]})`) : null];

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
  const head = el('div', { class: 'squad-head' });
  const result = el('div', { class: 'stack' });
  const list = el('div');
  const chosen = card('La tua squadra', 'Scegli chi c’era insieme a te: contano tutte le partite in cui c’erano '
    + 'tutti quelli scelti, chiunque fosse negli altri posti. Il numero accanto a ogni nome dice quante partite '
    + 'restano aggiungendolo. ▲ e ▼ confrontano la squadra con la tua media con chiunque.', head, result);
  chosen.classList.add('squad');

  function pick(choice) {
    picked = [...choice].sort(byName);
    const current = squad(me, matches, picked);
    picker.replaceChildren(el('span', {}, 'Tu +'), ...names.map((name) => chip(name, current)));
    head.replaceChildren(el('div', { class: 'stack' }, picker,
      picked.length ? el('h3', {}, together(['Tu', ...picked])) : null), picked.length ? totals(current) : null);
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

// I totali di tutta la squadra nelle partite scelte
function totals({ matches, squadKillsTotal, squadDeathsTotal }) {
  const figure = (value, label) => el('div', {}, el('strong', {}, format.whole(value)), el('span', {}, label));
  return el('div', { class: 'figures squad-totals' },
    figure(matches, matches === 1 ? 'partita giocata' : 'partite giocate'),
    figure(squadKillsTotal, 'kill della squadra'),
    figure(squadDeathsTotal, 'morti della squadra'));
}

function squadResult(me, current, mine) {
  const members = [me, ...current.others];
  // Il colore segue il giocatore, uguale nei due grafici; l'ordine va dal valore più alto, con "Altri" in fondo
  const share = (title, field, total) => el('div', {}, el('h3', {}, title),
    donut(contributions(current.games, members, field)
      .map(({ name, value }, i) => ({ label: name ?? 'Altri', value, color: name ? COLORS[i] : 'others' }))
      .filter(({ color, value }) => color !== 'others' || value > 0)     // "Altri" solo se qualcuno ha riempito la squadra
      .sort((a, b) => (a.color === 'others') - (b.color === 'others') || (b.value || 0) - (a.value || 0)),
    { format: format.decimal, total }));
  const people = members.map((name) => ({ name, ...squad(name, current.games.map(({ match }) => match), []) }));
  return [
    el('div', { class: 'tiles' }, KEY_RESULTS.map((result) => tile({
      icon: result.icon, label: result.label, value: withCount(result, current),
      comparison: versusUsual(current[result.field], mine[result.field], result.show),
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
      damageColumn,
    ], people, { id: 'squadra-giocatori' }), damageNote(people)),
  ];
}

// I danni dei singoli giocatori si conoscono solo in alcune partite: vedi bfstats/damage.py
export const damageColumn = {
  label: 'Danni', get: (row) => row.damage, best: 'max',
  show: (value, row) => (row.damageMatches ? [format.whole(value), el('small', { class: 'count' }, ` (${row.damageMatches})`)] : '–'),
};
export const damageNote = (rows) => el('p', { class: 'note' }, rows.some((row) => row.damageMatches)
  ? 'Danni: media a partita, fra parentesi in quante partite sono noti. Arrivano dai totali ufficiali, solo per le '
    + 'partite giocate con il programma aperto e solo per chi ha un profilo EA pubblico.'
  : 'Danni: arriveranno dalle prossime partite giocate con il programma aperto, per chi ha un profilo EA pubblico.');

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
    ...KEY_RESULTS.map((result) => ({
      label: result.label, get: (row) => row[result.field],
      show: (value, row) => [...withCount(result, row),
        row.isUsual ? null : comparison(value, mine[result.field], { show: result.show })],
    })),
  ], rows, { id: 'squadre', selected, onRowClick, pinned: usual }));
}
