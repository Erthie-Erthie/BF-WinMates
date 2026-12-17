// Riquadri con un solo numero in evidenza.
import { sparkline } from './charts.js';
import { el } from './dom.js';

// Icone a tratto, in una griglia 24x24
const ICONS = {
  trophy: 'M8 4h8v6a4 4 0 0 1-8 0zM8 5H4c0 4 2 5 4 5M16 5h4c0 4-2 5-4 5M12 14v4M8 20h8',
  podium: 'M3 20v-6h6v6M9 20V8h6v12M15 20v-9h6v9M2 20h20',
  matches: 'M4 6h16v12H4zM4 10h16M9 6v12',
  position: 'M6 21V4M6 5h12l-3 4 3 4H6',
  kills: 'M12 5a7 7 0 1 0 0 14a7 7 0 0 0 0-14M12 2v6M12 16v6M2 12h6M16 12h6',
  ratio: 'M12 3l8 3v6c0 5-4 8-8 9c-4-1-8-4-8-9V6z',
  assists: 'M12 5v14M5 12h14',
  score: 'M12 3l2.7 5.8 6.3.8-4.6 4.4 1.2 6.3L12 17.2 6.4 20.3l1.2-6.3L3 9.6l6.3-.8z',
  damage: 'M13 2L5 14h6l-1 8 9-12h-6z',
  vehicle: 'M3 14h18l-2 5H5zM6 14v-3h9v3M15 12h7M7 16.5h10',
  clock: 'M12 3a9 9 0 1 0 0 18a9 9 0 0 0 0-18M12 7v5l3 3',
  folder: 'M3 5h6l2 3h10v11H3z',
};

export function icon(name) {
  const node = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  node.setAttribute('viewBox', '0 0 24 24');
  node.setAttribute('class', 'icon');
  node.setAttribute('aria-hidden', 'true');
  const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
  path.setAttribute('d', ICONS[name]);
  node.append(path);
  return node;
}

// { icon, label, value, detail?, rate?: da 0 a 1, disegna una barra, comparison?, trend?: valori nel tempo, lead?: più grande }
// Confronto e andamento stanno in fondo, così nei riquadri della stessa riga sono alla stessa altezza
export function tile({ icon: name, label, value, detail, rate, comparison, trend, lead }) {
  const foot = [comparison, trend ? sparkline(trend) : null].filter(Boolean);
  return el('div', { class: `tile ${lead ? 'lead' : ''}` },
    el('div', { class: 'body' },
      el('div', { class: 'label' }, name ? icon(name) : null, label),
      el('div', { class: 'value' }, value),
      Number.isFinite(rate) ? el('div', { class: 'meter' }, el('span', { style: `width: ${rate * 100}%` })) : null,
      detail ? el('div', { class: 'detail' }, detail) : null),
    foot.length ? el('div', { class: 'foot' }, foot) : null);
}

// "▲ testo", verde se "value" è migliore di "usual" e rosso se è peggiore. show: come si scrivono i valori
// (da format.js); il confronto è fra i valori come appaiono, così 8% e 8% sono uguali. text: senza, la differenza.
// inline: dentro una frase, fra parentesi
export function comparison(value, usual, { show, text, lowerIsBetter = false, inline = false }) {
  const [shown, shownUsual] = show.round ? [show.round(value), show.round(usual)] : [value, usual];
  const difference = shown - shownUsual;
  if (!Number.isFinite(difference)) return null;
  const node = (className, content) => el(inline ? 'span' : 'div', { class: `comparison ${className}` },
    inline ? `(${content})` : content);
  if (Math.abs(difference) < 1e-9) return node('', text ? `= ${text}` : '=');
  text ??= show(Math.abs(difference));
  const better = difference > 0 !== lowerIsBetter;
  return node(better ? 'better' : 'worse', `${difference > 0 ? '▲' : '▼'} ${text}`);
}
