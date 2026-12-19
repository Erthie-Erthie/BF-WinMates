import { language, locale, t } from './i18n.js';

const orDash = (format) => (value) => (Number.isFinite(value) ? format(value) : '–');

// Un numero scritto con "decimals" decimali. round dà il valore come appare, per confrontare quello che si vede
function number(decimals, scale = 1, suffix = '') {
  const formatter = new Intl.NumberFormat(locale, {
    minimumFractionDigits: decimals, maximumFractionDigits: decimals, useGrouping: 'always',
  });
  const show = orDash((value) => `${formatter.format(value * scale)}${suffix}`);
  const step = scale * 10 ** decimals;
  show.round = (value) => Math.round(value * step) / step;
  return show;
}

export const whole = number(0);
export const decimal = number(1);
export const ratio = number(2);
export const percent = number(0, 100, '%');
// Una variazione, con il segno anche quando è positiva: "+86", "−30"
export const signed = orDash((value) => `${value > 0 ? '+' : value < 0 ? '−' : ''}${whole(Math.abs(value))}`);

// 1° in italiano e spagnolo, 1st in inglese
const ORDINALS = new Intl.PluralRules('en', { type: 'ordinal' });
const SUFFIXES = { one: 'st', two: 'nd', few: 'rd', other: 'th' };
export const place = orDash((value) => (language === 'en' ? `${value}${SUFFIXES[ORDINALS.select(value)]}` : `${value}°`));

// "2026-12-13" -> "13/12/2026"
export const date = (text) => (text ? text.split('-').reverse().join('/') : '–');
export const shortDate = (text) => (text ? text.split('-').slice(1).reverse().join('/') : '–');
// Dell'orario interessa solo l'ora
export const hour = (text) => (text ? `${text.split(':')[0]}h` : '–');
export const dateTime = (text) => `${date(text.slice(0, 10))} ${text.slice(11, 16)}`;

// "1 partita", "3 partite"; "1 volta", "2 volte"
export const matchCount = (n) => (n === 1 ? t('{n} partita', { n }) : t('{n} partite', { n }));
export const timesCount = (n) => (n === 1 ? t('{n} volta', { n }) : t('{n} volte', { n }));
