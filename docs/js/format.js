const formatter = (decimals) => new Intl.NumberFormat('it-IT', {
  minimumFractionDigits: decimals, maximumFractionDigits: decimals, useGrouping: 'always',
});
const integer = formatter(0);
const oneDecimal = formatter(1);
const twoDecimals = formatter(2);

const orDash = (format) => (value) => (Number.isFinite(value) ? format(value) : '–');

export const whole = orDash((value) => integer.format(value));
export const decimal = orDash((value) => oneDecimal.format(value));
export const ratio = orDash((value) => twoDecimals.format(value));
export const percent = orDash((value) => `${integer.format(value * 100)}%`);
export const place = orDash((value) => `${value}°`);

// "2026-12-13" -> "13/12/2026"
export const date = (text) => (text ? text.split('-').reverse().join('/') : '–');
export const shortDate = (text) => (text ? text.split('-').slice(1).reverse().join('/') : '–');
// Dell'orario interessa solo l'ora
export const hour = (text) => (text ? `${text.split(':')[0]}h` : '–');
export const dateTime = (text) => `${date(text.slice(0, 10))} ${text.slice(11, 16)}`;
