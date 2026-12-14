// Grafici in SVG, senza librerie. Ogni grafico mostra anche i suoi dati come testo o tabella.
import { attachTooltip, el, table } from './dom.js';

const HEIGHT = 230;
const MARGIN = { top: 22, right: 8, bottom: 28, left: 48 };
const REFERENCE_SPACE = 56;     // a destra, per nome e valore della linea di riferimento
const MAX_BAR = 24;
const DIGIT = 7;            // larghezza di una cifra nei numeri dentro le barre
const INSIDE_HEIGHT = 20;   // barra più bassa di così: il numero va sopra

function svg(tag, attributes = {}, ...children) {
  const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
  Object.entries(attributes).forEach(([name, value]) => node.setAttribute(name, value));
  node.append(...children);
  return node;
}

// data: [{ label, value, count?: numero scritto nella barra, muted?, title, lines }]
// options: { format, axisFormat?, valueLabel, countLabel?, legend?: [evidenziate, altre], reference?: { label, value } }
export function columnChart(data, options) {
  const holder = el('div');
  let drawnWidth = 0;
  new ResizeObserver(([entry]) => {
    const width = Math.round(entry.contentRect.width);
    if (width && width !== drawnWidth) {
      drawnWidth = width;
      holder.replaceChildren(drawColumns(data, options, width));
    }
  }).observe(holder);
  return el('div', {}, options.legend ? legend(options.legend) : null, holder,
    dataTable(data, options));
}

function drawColumns(data, { format, axisFormat = format, reference, valueLabel }, width) {
  const hasReference = Number.isFinite(reference?.value);
  const right = width - (hasReference ? REFERENCE_SPACE : MARGIN.right);
  const bottom = HEIGHT - MARGIN.bottom;
  const ticks = niceTicks(Math.max(...data.map((item) => item.value || 0), reference?.value || 0));
  const top = ticks.at(-1);
  const y = (value) => bottom - (value / top) * (bottom - MARGIN.top);
  const band = (right - MARGIN.left) / data.length;
  const barWidth = Math.max(1, Math.min(MAX_BAR, band - 2));
  const labelStep = Math.ceil(44 / band);

  const chart = svg('svg', {
    class: 'chart', height: HEIGHT, viewBox: `0 0 ${width} ${HEIGHT}`, role: 'group', 'aria-label': valueLabel,
  });
  ticks.forEach((tick) => chart.append(
    svg('line', {
      class: tick ? 'grid-line' : 'axis-line', x1: MARGIN.left, x2: right, y1: y(tick), y2: y(tick),
    }),
    svg('text', { x: MARGIN.left - 8, y: y(tick) + 4, 'text-anchor': 'end' }, axisFormat(tick)),
  ));
  const bars = data.map((item, i) => {
    const center = MARGIN.left + band * (i + 0.5);
    const bar = svg('g', { class: 'bar' });
    if (item.value > 0) {
      bar.append(svg('path', {
        class: item.muted ? 'mark muted' : 'mark',
        d: roundedTop(center - barWidth / 2, y(item.value), barWidth, bottom),
      }));
      const count = String(item.count ?? '');
      if (count && count.length * DIGIT + 2 <= barWidth) {
        const inside = bottom - y(item.value) >= INSIDE_HEIGHT;
        bar.append(svg('text', {
          class: inside ? 'inside' : '', x: center, y: inside ? bottom - 6 : y(item.value) - 5, 'text-anchor': 'middle',
        }, count));
      }
    }
    const hit = svg('rect', {
      class: 'hit', x: center - band / 2, y: MARGIN.top, width: band, height: bottom - MARGIN.top,
      tabindex: 0, role: 'img', 'aria-label': `${item.title}. ${item.lines.join(', ')}`,
    });
    attachTooltip(hit, item.title, item.lines);
    bar.append(hit);
    if (i % labelStep === 0) {
      chart.append(svg('text', { x: center, y: HEIGHT - 8, 'text-anchor': 'middle' }, item.label));
    }
    return bar;
  });
  chart.append(...bars);
  if (hasReference) {
    chart.append(
      svg('line', {
        class: 'reference', x1: MARGIN.left, x2: right, y1: y(reference.value), y2: y(reference.value),
      }),
      svg('text', { x: right + 6, y: y(reference.value) - 3 }, reference.label),
      svg('text', { class: 'reference-value', x: right + 6, y: y(reference.value) + 12 }, format(reference.value)),
    );
  }
  return chart;
}

function roundedTop(x, y, width, bottom) {
  const radius = Math.min(4, width / 2, bottom - y);
  return `M${x},${bottom}V${y + radius}q0,${-radius} ${radius},${-radius}`
    + `h${width - 2 * radius}q${radius},0 ${radius},${radius}V${bottom}Z`;
}

function niceTicks(max) {
  if (!(max > 0)) return [0, 1];
  const rough = max / 4;
  const power = 10 ** Math.floor(Math.log10(rough));
  const step = Math.max(1, [1, 2, 5, 10].find((factor) => factor * power >= rough) * power);
  return Array.from({ length: Math.ceil(max / step) + 1 }, (_, i) => i * step);
}

function legend([strong, muted]) {
  return el('div', { class: 'legend' },
    el('span', {}, el('i'), strong), el('span', {}, el('i', { class: 'muted' }), muted));
}

function dataTable(data, { format, valueLabel, countLabel }) {
  return el('details', {}, el('summary', {}, 'Mostra i dati in tabella'), table([
    { label: 'Voce', text: true, get: (item) => item.tableLabel ?? item.label },
    { label: valueLabel, get: (item) => item.value, show: format },
    ...(countLabel ? [{ label: countLabel, get: (item) => item.count }] : []),
  ], data, { id: `dati-${valueLabel}` }));
}

// Barre orizzontali con il valore alla fine. data: [{ label, value, color?, title, lines }]
export function horizontalBars(data, { format, max }) {
  const top = max ?? Math.max(...data.map((item) => item.value || 0));
  return el('div', { class: 'hbars' }, data.flatMap((item) => {
    const fill = el('div', { class: `fill ${item.color ?? ''}`, style: `width: ${((item.value || 0) / (top || 1)) * 80}%` });
    const track = el('div', { class: 'track', tabindex: '0' }, fill, el('span', {}, format(item.value)));
    attachTooltip(track, item.title, item.lines);
    return [el('div', { class: 'name' }, item.label), track];
  }));
}

// Ciambella con i valori scritti accanto. data: [{ label, value, color }]
export function donut(data, { format, total }) {
  const parts = data.filter(({ value }) => value > 0);
  const sum = parts.reduce((all, { value }) => all + value, 0);
  if (!sum) return el('p', { class: 'empty' }, 'Nessun dato.');
  const share = (value) => `${Math.round((value / sum) * 100)}%`;
  let start = 0;
  const slices = parts.map(({ label, value, color }) => {
    const end = start + value / sum;
    const slice = svg('path', {
      class: `slice ${color}`, d: ring(start, Math.min(end, start + 0.9999)),
      tabindex: 0, role: 'img', 'aria-label': `${label}: ${format(value)}, ${share(value)}`,
    });
    attachTooltip(slice, format(value), [label, `${share(value)} del totale`]);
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

// Andamento in miniatura, senza assi: accompagna un numero
export function sparkline(values) {
  const known = values.filter(Number.isFinite);
  if (known.length < 2) return null;
  const [low, high] = [Math.min(...known), Math.max(...known)];
  const point = (value, i) => [4 + (i / (known.length - 1)) * 88, 24 - ((value - low) / (high - low || 1)) * 20];
  const points = known.map(point);
  const [x, y] = points.at(-1);
  return svg('svg', { class: 'spark', viewBox: '0 0 96 28', 'aria-hidden': true },
    svg('polyline', { points: points.map((pair) => pair.join()).join(' ') }), svg('circle', { cx: x, cy: y, r: 4 }));
}

// Grafici che si possono mostrare o nascondere; la scelta resta salvata nel browser.
// charts: [{ key, title, note?, draw: () => grafico }]
export function chartGrid(id, charts) {
  const storageKey = `hidden-charts-${id}`;
  const hidden = new Set(JSON.parse(localStorage.getItem(storageKey) ?? '[]'));
  const grid = el('div', { class: 'grid' });
  const draw = () => grid.replaceChildren(...charts.filter(({ key }) => !hidden.has(key)).map((chart) => el(
    'section', { class: 'card' }, el('h2', {}, chart.title),
    chart.note ? el('p', { class: 'note' }, chart.note) : null, chart.draw(),
  )));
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
  return el('div', { class: 'charts' },
    el('div', { class: 'toggles', role: 'group', 'aria-label': 'Grafici da mostrare' }, el('span', {}, 'Grafici'), toggles), grid);
}
