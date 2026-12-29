// Grafici in SVG, senza librerie. Ogni grafico mostra anche i suoi dati come testo o tabella.
import { attachTooltip, card, el, table } from './dom.js';
import { t } from './i18n.js';
import { icon } from './tiles.js';

export const LAST_DAYS = 30;    // i giorni di gioco nei grafici con un valore per giorno
const HEIGHT = 230;
const MARGIN = { top: 22, right: 8, bottom: 28, left: 48 };
const REFERENCE_SPACE = 56;     // a destra, per nome e valore della linea di riferimento
const POINT_REACH = 9;         // attorno a un punto il cursore indica il punto, non il segmento
const BAND_SPACE = 64;          // a destra, per i nomi delle fasce
const BAND_NAME_HEIGHT = 12;    // fascia più bassa di così: niente nome
const MAX_BAR = 24;
const DIGIT = 7;            // larghezza di una cifra nei numeri dentro le barre
const INSIDE_HEIGHT = 20;   // barra più bassa di così: il numero va sopra
const LABEL_SPACE = 44;     // spazio minimo fra due date sotto il grafico
const MARKER_SPACE = 14;    // punti più vicini di così si vedono solo passandoci sopra

function svg(tag, attributes = {}, ...children) {
  const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
  Object.entries(attributes).forEach(([name, value]) => node.setAttribute(name, value));
  node.append(...children);
  return node;
}

// data: [{ label, value, count?: numero scritto nella barra, muted?, reference?, title, lines }]
// options: { format, axisFormat?, valueLabel, countLabel?, legend?: [evidenziate, altre],
//   reference?: { label, value?, tableLabel? } }
// Con reference le barre sopra la linea sono verdi e quelle sotto rosse. Senza value la linea passa per il
// `reference` di ogni barra (es. la media fino a quel giorno) e i suoi valori sono anche nella tabella
export function columnChart(data, options) {
  return el('div', {}, options.legend ? legend(options.legend) : null,
    responsive((width) => drawColumns(data, options, width)), dataTable(data, options));
}

// Linea nel tempo. L'asse verticale non parte da zero: conta la crescita, non la quantità.
// data: [{ at: istante in millisecondi, label, tableLabel?, value, title, lines }], in ordine di tempo
// options: { format, valueLabel, bands?: fasce orizzontali colorate, dalla più bassa: [{ name, from }],
//   change?: (prima, dopo) => { title, lines }: segmenti verdi in salita e rossi in discesa, con questo tooltip }
export function lineChart(data, options) {
  if (data.length < 2) return el('p', { class: 'empty' }, t('Servono almeno due partite.'));
  return el('div', {}, responsive((width) => drawLine(data, options, width)), dataTable(data, options));
}

// Ridisegna il grafico quando cambia la larghezza a disposizione
function responsive(draw) {
  const holder = el('div');
  let drawnWidth = 0;
  new ResizeObserver(([entry]) => {
    const width = Math.round(entry.contentRect.width);
    if (width && width !== drawnWidth) {
      drawnWidth = width;
      holder.replaceChildren(draw(width));
    }
  }).observe(holder);
  return holder;
}

function frame(width, valueLabel) {
  return svg('svg', {
    class: 'chart', height: HEIGHT, viewBox: `0 0 ${width} ${HEIGHT}`, role: 'group', 'aria-label': valueLabel,
  });
}

function drawTicks(chart, ticks, y, right, axisFormat) {
  const axis = ticks.includes(0) ? 0 : ticks[0];
  ticks.forEach((tick) => chart.append(
    svg('line', {
      class: tick === axis ? 'axis-line' : 'grid-line', x1: MARGIN.left, x2: right, y1: y(tick), y2: y(tick),
    }),
    svg('text', { x: MARGIN.left - 8, y: y(tick) + 4, 'text-anchor': 'end' }, axisFormat(tick)),
  ));
}

// Zona sensibile più grande del segno, con tooltip
function hitArea({ title, lines }, left, right, bottom) {
  const hit = svg('rect', {
    class: 'hit', x: left, y: MARGIN.top, width: right - left, height: bottom - MARGIN.top,
    tabindex: 0, role: 'img', 'aria-label': `${title}. ${lines.join(', ')}`,
  });
  attachTooltip(hit, title, lines);
  return hit;
}

// Le fasce che si vedono fra low e high, ognuna fino all'inizio della successiva, con il nome a destra.
// Il colore è nella classe con il nome della fascia (style.css)
function drawBands(chart, bands, y, [low, high], right) {
  bands.forEach(({ name, from }, i) => {
    const [top, bottom] = [y(Math.min(high, bands[i + 1]?.from ?? high)), y(Math.max(low, from))];
    if (bottom <= top) return;
    const band = svg('g', { class: `band ${name.toLowerCase()}` },
      svg('rect', { x: MARGIN.left, y: top, width: right - MARGIN.left, height: bottom - top }));
    if (bottom - top >= BAND_NAME_HEIGHT) band.append(svg('text', { x: right + 8, y: (top + bottom) / 2 + 4 }, name));
    chart.append(band);
  });
}

// Un segmento fra due punti, verde se sale e rosso se scende
function segment(from, to) {
  const direction = to.value > from.value ? 'up' : to.value < from.value ? 'down' : '';
  return svg('line', { class: `line ${direction}`, x1: from.x, y1: from.y, x2: to.x, y2: to.y });
}

// Zona sensibile lungo un segmento, senza i dintorni dei due punti; null se non resta spazio
function segmentHit(from, to, { title, lines }) {
  const length = Math.hypot(to.x - from.x, to.y - from.y);
  if (length <= POINT_REACH * 2) return null;
  const [dx, dy] = [((to.x - from.x) / length) * POINT_REACH, ((to.y - from.y) / length) * POINT_REACH];
  const hit = svg('line', { class: 'segment-hit', tabindex: -1, x1: from.x + dx, y1: from.y + dy, x2: to.x - dx, y2: to.y - dy });
  attachTooltip(hit, title, lines);
  return hit;
}

function drawLine(data, { format, valueLabel, bands, change }, width) {
  const edge = width - (bands ? BAND_SPACE : MARGIN.right);
  const [left, right, bottom] = [MARGIN.left + 12, edge - 16, HEIGHT - MARGIN.bottom];
  const values = data.map(({ value }) => value);
  const ticks = niceTicks(Math.max(...values), Math.min(...values));
  const [low, high] = [ticks[0], ticks.at(-1)];
  const [start, end] = [data[0].at, data.at(-1).at];
  const y = (value) => bottom - ((value - low) / (high - low)) * (bottom - MARGIN.top);
  const points = data.map((item, i) => ({
    ...item, y: y(item.value),
    x: left + (end > start ? (item.at - start) / (end - start) : i / (data.length - 1)) * (right - left),
  }));

  const chart = frame(width, valueLabel);
  if (bands) {
    chart.classList.add('banded');
    drawBands(chart, bands, y, [low, high], edge);
  }
  drawTicks(chart, ticks, y, edge, format);
  const pairs = points.slice(1).map((point, i) => [points[i], point]);
  chart.append(...(change ? pairs.map(([from, to]) => segment(from, to))
    : [svg('polyline', { class: 'line', points: points.map((point) => `${point.x},${point.y}`).join(' ') })]));
  let labelled = { x: -Infinity };
  points.forEach((point, i) => {
    const [previous, next] = [points[i - 1], points[i + 1]];
    const isCrowded = next && next.x - point.x < MARKER_SPACE;
    chart.append(svg('g', { class: 'point' },
      svg('line', { class: 'crosshair', x1: point.x, x2: point.x, y1: MARGIN.top, y2: bottom }),
      svg('circle', { class: isCrowded ? 'crowded' : '', cx: point.x, cy: point.y, r: 5 }),
      hitArea(point, previous ? (previous.x + point.x) / 2 : MARGIN.left,
        next ? (point.x + next.x) / 2 : edge, bottom)));
    if (point.label !== labelled.label && point.x - labelled.x >= LABEL_SPACE) {
      labelled = point;
      chart.append(svg('text', { x: point.x, y: HEIGHT - 8, 'text-anchor': 'middle' }, point.label));
    }
  });
  if (change) chart.append(...pairs.map(([from, to]) => segmentHit(from, to, change(from, to))).filter(Boolean));
  const last = points.at(-1);
  chart.append(svg('text', { class: 'last-value', x: last.x, y: last.y - 11, 'text-anchor': 'middle' }, format(last.value)));
  return chart;
}

// Il valore della linea di riferimento per ogni barra: uno solo per tutte o quello di ciascuna
const referenceValues = (data, reference) => (
  reference ? data.map((item) => (reference.value ?? item.reference)) : data.map(() => NaN));

function drawColumns(data, { format, axisFormat = format, reference, valueLabel }, width) {
  const references = referenceValues(data, reference);
  const lastReference = references.findLast(Number.isFinite);
  const hasReference = Number.isFinite(lastReference);
  const right = width - (hasReference ? REFERENCE_SPACE : MARGIN.right);
  const bottom = HEIGHT - MARGIN.bottom;
  // Si parte sempre da zero; sotto lo zero si va solo con valori negativi (gli RP, dopo il costo d'ingresso)
  const values = [0, ...references.map((value) => value || 0), ...data.map((item) => item.value || 0)];
  const ticks = niceTicks(Math.max(...values), Math.min(...values));
  const [low, high] = [ticks[0], ticks.at(-1)];
  const y = (value) => bottom - ((value - low) / (high - low)) * (bottom - MARGIN.top);
  const band = (right - MARGIN.left) / data.length;
  const barWidth = Math.max(1, Math.min(MAX_BAR, band - 2));
  const labelStep = Math.ceil(LABEL_SPACE / band);

  const chart = frame(width, valueLabel);
  drawTicks(chart, ticks, y, right, axisFormat);
  const bars = data.map((item, i) => {
    const center = MARGIN.left + band * (i + 0.5);
    const bar = svg('g', { class: 'bar' });
    if (item.value) {
      bar.append(svg('path', {
        class: `mark ${item.muted ? 'muted' : versus(item.value, references[i], format)}`,
        d: roundedBar(center - barWidth / 2, y(item.value), barWidth, y(0)),
      }));
      const count = String(item.count ?? '');
      if (count && count.length * DIGIT + 2 <= barWidth) {
        const inside = Math.abs(y(0) - y(item.value)) >= INSIDE_HEIGHT;
        const [above, below] = inside ? [y(0) - 6, y(0) + 15] : [y(item.value) - 5, y(item.value) + 14];
        bar.append(svg('text', {
          class: inside ? 'inside' : '', x: center, y: item.value > 0 ? above : below, 'text-anchor': 'middle',
        }, count));
      }
    }
    bar.append(hitArea(item, center - band / 2, center + band / 2, bottom));
    if (i % labelStep === 0) {
      chart.append(svg('text', { x: center, y: HEIGHT - 8, 'text-anchor': 'middle' }, item.label));
    }
    return bar;
  });
  chart.append(...bars);
  if (hasReference) {
    // Dal bordo sinistro al centro di ogni barra, poi fino al nome a destra: piatta se il valore è uno solo
    const points = references.flatMap((value, i) => (
      Number.isFinite(value) ? [[MARGIN.left + band * (i + 0.5), y(value)]] : []));
    const line = [[MARGIN.left, points[0][1]], ...points, [right, y(lastReference)]];
    chart.append(
      svg('polyline', { class: 'reference', points: line.map((point) => point.join()).join(' ') }),
      svg('text', { x: right + 6, y: y(lastReference) - 3 }, reference.label),
      svg('text', { class: 'reference-value', x: right + 6, y: y(lastReference) + 12 }, format(lastReference)),
    );
  }
  return chart;
}

// Barra sopra la media verde, sotto rossa; uguale come appare (stesso arrotondamento) o senza media resta blu
function versus(value, mean, format) {
  if (!Number.isFinite(mean) || format(value) === format(mean)) return '';
  return value > mean ? 'above' : 'below';
}

// Dalla linea dello zero al valore, sopra o sotto, con gli angoli arrotondati dalla parte del valore
function roundedBar(x, y, width, zero) {
  const radius = Math.min(4, width / 2, Math.abs(zero - y));
  const toZero = y < zero ? radius : -radius;
  return `M${x},${zero}V${y + toZero}q0,${-toZero} ${radius},${-toZero}`
    + `h${width - 2 * radius}q${radius},0 ${radius},${toZero}V${zero}Z`;
}

function niceTicks(max, min) {
  if (!(max > min)) return [min, min + 1];
  const rough = (max - min) / 4;
  const power = 10 ** Math.floor(Math.log10(rough));
  const step = Math.max(1, [1, 2, 5, 10].find((factor) => factor * power >= rough) * power);
  const first = Math.floor(min / step) * step;
  return Array.from({ length: Math.ceil((max - first) / step) + 1 }, (_, i) => first + i * step);
}

function legend([strong, muted]) {
  return el('div', { class: 'legend' },
    el('span', {}, el('i'), strong), el('span', {}, el('i', { class: 'muted' }), muted));
}

function dataTable(data, { format, valueLabel, countLabel, reference }) {
  const ownReferences = reference && !Number.isFinite(reference.value);
  return el('details', {}, el('summary', {}, t('Mostra i dati in tabella')), table([
    { label: t('Voce'), text: true, get: (item) => item.tableLabel ?? item.label },
    { label: valueLabel, get: (item) => item.value, show: format },
    ...(ownReferences ? [{ label: reference.tableLabel ?? reference.label, get: (item) => item.reference, show: format }] : []),
    ...(countLabel ? [{ label: countLabel, get: (item) => item.count }] : []),
  ], data, { id: `dati-${valueLabel}` }));
}

// Icona di una modalità della linea di riferimento: quattro barre, verdi sopra la linea e rosse sotto, con la
// linea piatta (una media sola) o in salita (la media fino a ogni barra)
export function referenceIcon(running) {
  const tops = running ? [9, 11, 5, 7] : [5, 12, 7, 11];
  const [from, to] = running ? [13, 4] : [9, 9];
  const lineAt = (x) => from + ((to - from) * x) / 24;
  return svg('svg', { class: 'reference-icon', viewBox: '0 0 24 18', 'aria-hidden': 'true' },
    ...tops.map((top, i) => {
      const x = 1.5 + i * 6;
      return svg('rect', { class: top < lineAt(x + 1.75) ? 'above' : 'below', x, y: top, width: 3.5, height: 17 - top, rx: 0.8 });
    }),
    svg('line', { x1: 0, y1: from, x2: 24, y2: to }));
}

// Barre orizzontali con il valore alla fine. data: [{ label, value, detail?, title, lines }]
export function horizontalBars(data, { format, max }) {
  const top = max ?? Math.max(...data.map((item) => item.value || 0));
  return el('div', { class: 'hbars' }, data.flatMap((item) => {
    const fill = el('div', { class: 'fill', style: `width: ${((item.value || 0) / (top || 1)) * 80}%` });
    const track = el('div', { class: 'track', tabindex: '0' }, fill,
      el('span', {}, format(item.value), item.detail ? el('small', {}, ` ${item.detail}`) : null));
    attachTooltip(track, item.title, item.lines);
    return [el('div', { class: 'name' }, item.label), track];
  }));
}

// Ciambella con i valori scritti accanto. data: [{ label, value, color }]
export function donut(data, { format, total }) {
  const parts = data.filter(({ value }) => value > 0);
  const sum = parts.reduce((all, { value }) => all + value, 0);
  if (!sum) return el('p', { class: 'empty' }, t('Nessun dato.'));
  const share = (value) => `${Math.round((value / sum) * 100)}%`;
  let start = 0;
  const slices = parts.map(({ label, value, color }) => {
    const end = start + value / sum;
    const slice = svg('path', {
      class: `slice ${color}`, d: ring(start, Math.min(end, start + 0.9999)),
      tabindex: 0, role: 'img', 'aria-label': `${label}: ${format(value)}, ${share(value)}`,
    });
    attachTooltip(slice, format(value), [label, t('{share} del totale', { share: share(value) })]);
    start = end;
    return slice;
  });
  return el('div', { class: 'donut' },
    svg('svg', { viewBox: '-100 -100 200 200', role: 'group', 'aria-label': total }, ...slices,
      svg('text', { class: 'donut-value', y: 2, 'text-anchor': 'middle' }, format(sum)),
      svg('text', { class: 'donut-label', y: 22, 'text-anchor': 'middle' }, total)),
    el('ul', {}, data.map(({ label, value, color }) => el('li', {},
      el('i', { class: color }), el('span', { class: 'name' }, label),
      el('strong', {}, format(value)), el('small', {}, value > 0 ? share(value) : '')))));
}

// Settore di anello, con inizio e fine fra 0 e 1 a partire dall'alto
function ring(start, end) {
  const point = (part, radius) => {
    const angle = 2 * Math.PI * part;
    return `${(radius * Math.sin(angle)).toFixed(2)},${(-radius * Math.cos(angle)).toFixed(2)}`;
  };
  const large = end - start > 0.5 ? 1 : 0;
  return `M${point(start, 96)}A96,96 0 ${large} 1 ${point(end, 96)}`
    + `L${point(end, 62)}A62,62 0 ${large} 0 ${point(start, 62)}Z`;
}

// Grafici, o altri contenuti, che si possono mostrare o nascondere; la scelta resta salvata nel browser.
// charts: [{ key, title, note?, wide?: occupa tutta la riga, draw: () => grafico }]
// options: { label, closed: la prima volta sono tutti nascosti, layouts: si sceglie se vederli due per riga o uno }
export function chartGrid(id, charts, { label = t('Grafici'), closed = false, layouts = false } = {}) {
  const storageKey = `hidden-charts-${id}`;
  const saved = localStorage.getItem(storageKey);
  const hidden = new Set(saved ? JSON.parse(saved) : charts.filter(() => closed).map(({ key }) => key));
  const grid = el('div', { class: 'grid' });
  const draw = () => grid.replaceChildren(...charts.filter(({ key }) => !hidden.has(key)).map(
    ({ title, note, wide, draw: drawChart }) => {
      const chart = card(title, note, drawChart());
      chart.classList.toggle('wide', Boolean(wide));
      return chart;
    },
  ));
  const toggles = charts.map(({ key, title }) => el('button', {
    type: 'button', 'aria-pressed': String(!hidden.has(key)),
    onclick: ({ currentTarget }) => {
      if (!hidden.delete(key)) hidden.add(key);
      localStorage.setItem(storageKey, JSON.stringify([...hidden]));
      currentTarget.setAttribute('aria-pressed', String(!hidden.has(key)));
      draw();
    },
  }, title));
  draw();
  const root = el('div', { class: 'charts' },
    el('div', { class: 'chart-choices' },
      el('div', { class: 'toggles', role: 'group', 'aria-label': t('{label}: cosa mostrare', { label }) }, el('span', {}, label), toggles),
      layouts ? layoutButton(id, (single) => { root.classList.toggle('one', single); root.classList.toggle('two', !single); }) : null), grid);
  if (layouts) root.classList.add(isSingle(id) ? 'one' : 'two');
  return root;
}

// Grafici affiancati a due a due o uno per riga: l'icona mostra la disposizione che si ottiene premendola. La scelta
// resta salvata nel browser
const layoutKey = (id) => `chart-layout-${id}`;
const isSingle = (id) => localStorage.getItem(layoutKey(id)) === 'one';
function layoutButton(id, apply) {
  const button = el('button', { type: 'button', class: 'layout' });
  const tooltip = [''];
  const label = () => {
    const single = isSingle(id);
    tooltip[0] = single ? t('Affianca i grafici a due a due') : t('Mostra ogni grafico a tutta larghezza');
    button.setAttribute('aria-label', tooltip[0]);
    button.replaceChildren(icon(single ? 'two' : 'one'));
  };
  button.addEventListener('click', () => {
    localStorage.setItem(layoutKey(id), isSingle(id) ? 'two' : 'one');
    label();
    apply(isSingle(id));
    document.getElementById('tooltip').hidden = true;
  });
  attachTooltip(button, null, tooltip);
  label();
  return button;
}
