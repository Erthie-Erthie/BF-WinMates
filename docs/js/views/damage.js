// I danni dei singoli giocatori. Arrivano dai totali ufficiali e si conoscono solo in alcune partite
// (vedi bfstats/damage.py), quindi accanto alla media c'è sempre in quante partite sono noti.
import { el, withCount } from '../dom.js';
import * as format from '../format.js';
import { t } from '../i18n.js';
import { tile } from '../tiles.js';

// count: il campo con il numero di partite in cui il valore è noto
const DAMAGE = { label: t('Danni'), field: 'damage', count: 'damageMatches', show: format.whole };

// I danni dei teammates si possono spegnere nelle Impostazioni (main.js lo dice a ogni disegno): allora le tabelle
// di Teammates, che confrontano i giocatori, non hanno le colonne dei danni. Quelli dell'utente restano nei riquadri.
let teammateDamage = false;
export function showTeammateDamage(shown) {
  teammateDamage = shown;
}
// Le voci in più nei confronti fra giocatori: una, oppure nessuna
export const teammateDamages = () => (teammateDamage ? [DAMAGE] : []);

export const known = (n) => (n === 1 ? t('Noti in {n} partita', { n }) : t('Noti in {n} partite', { n }));

// Le colonne delle tabelle con un giocatore per riga
export const damageColumns = () => teammateDamages().map(({ label, field, count, show }) => ({
  label, get: (row) => row[field], best: 'max',
  show: (value, row) => (row[count] ? withCount(show(value), row[count]) : '–'),
}));

// Il riquadro con la media di summary, se è nota in qualche partita
export const damageTiles = (summary) => (summary.damageMatches ? [tile({
  icon: 'damage', label: t('Danni a partita'), value: format.whole(summary.damage), detail: known(summary.damageMatches),
})] : []);

export function damageNote(rows) {
  if (!teammateDamage) return null;
  return el('p', { class: 'note' }, rows.some((row) => row.damageMatches)
    ? t('Danni: media a partita, fra parentesi in quante partite sono noti. Arrivano dai totali ufficiali, solo per le partite giocate con il programma aperto e solo per chi ha un profilo EA pubblico.')
    : t('Danni: arriveranno dalle prossime partite giocate con il programma aperto, per chi ha un profilo EA pubblico.'));
}
