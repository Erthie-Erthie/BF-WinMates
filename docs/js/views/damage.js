// I danni dei singoli giocatori: ai giocatori e, a parte, ai veicoli. Arrivano dai totali ufficiali e si conoscono
// solo in alcune partite (vedi bfstats/damage.py), quindi accanto alla media c'è sempre in quante partite sono noti.
import { el } from '../dom.js';
import * as format from '../format.js';
import { t } from '../i18n.js';
import { tile } from '../tiles.js';

// count: il campo con il numero di partite in cui il valore è noto
export const DAMAGES = [
  { label: t('Danni'), tileLabel: t('Danni a partita'), field: 'damage', count: 'damageMatches', icon: 'damage' },
  {
    label: t('Danni ai veicoli'), tileLabel: t('Danni ai veicoli a partita'), field: 'vehicleDamage',
    count: 'vehicleDamageMatches', icon: 'vehicle',
  },
];

// I danni dei teammates si possono spegnere nelle Impostazioni (main.js lo dice a ogni disegno): allora le tabelle
// di Teammates, che confrontano i giocatori, non hanno le colonne dei danni. Quelli dell'utente restano nei riquadri.
let teammateDamage = false;
export function showTeammateDamage(shown) {
  teammateDamage = shown;
}
export const teammateDamages = () => (teammateDamage ? DAMAGES : []);

const known = (n) => (n === 1 ? t('Noti in {n} partita', { n }) : t('Noti in {n} partite', { n }));

// Le colonne delle tabelle con un giocatore per riga
export const damageColumns = () => teammateDamages().map(({ label, field, count }) => ({
  label, get: (row) => row[field], best: 'max',
  show: (value, row) => (row[count] ? [format.whole(value), el('small', { class: 'count' }, ` (${row[count]})`)] : '–'),
}));

// I riquadri con le medie di summary: solo quelli che hanno qualche partita
export const damageTiles = (summary) => DAMAGES.filter(({ count }) => summary[count])
  .map(({ tileLabel, field, count, icon }) => tile({
    icon, label: tileLabel, value: format.whole(summary[field]), detail: known(summary[count]),
  }));

export function damageNote(rows) {
  if (!teammateDamage) return null;
  return el('p', { class: 'note' }, rows.some((row) => row.damageMatches)
    ? t('Danni: media a partita, fra parentesi in quante partite sono noti. I danni ai giocatori e quelli ai veicoli sono separati. Arrivano dai totali ufficiali, solo per le partite giocate con il programma aperto e solo per chi ha un profilo EA pubblico.')
    : t('Danni: arriveranno dalle prossime partite giocate con il programma aperto, per chi ha un profilo EA pubblico.'));
}
