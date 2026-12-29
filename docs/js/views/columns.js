// Le medie a partita che più tabelle mostrano: nome, formato e verso del valore migliore, scritti una volta sola.
import * as format from '../format.js';
import { t } from '../i18n.js';

export const STATS = {
  kills: { label: t('Kill'), show: format.decimal, best: 'max' },
  deaths: { label: t('Morti'), show: format.decimal, best: 'min' },
  assists: { label: t('Assist'), show: format.decimal, best: 'max' },
  killDeath: { label: 'K/D', show: format.ratio, best: 'max' },
  kda: { label: 'KDA', show: format.ratio, best: 'max' },
  score: { label: t('Punteggio'), show: format.whole, best: 'max' },
};

// Le colonne di una tabella (dom.js), nell'ordine chiesto. starred: false dove le righe non sono in gara fra loro
export const statColumns = (fields, { starred = true } = {}) => fields.map((field) => ({
  ...STATS[field], get: (row) => row[field], best: starred ? STATS[field].best : undefined,
}));
