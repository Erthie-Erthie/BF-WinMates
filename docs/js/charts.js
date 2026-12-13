// Grafici in SVG, senza librerie. Ogni grafico ha anche la tabella dei suoi dati.
import { attachTooltip, el, table } from './dom.js';

const HEIGHT = 220;
const MARGIN = { top: 16, right: 8, bottom: 28, left: 48 };
const MAX_BAR = 24;

function svg(tag, attributes = {}, ...children) {
  const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
  Object.entries(attributes).forEach(([name, value]) => node.setAttribute(name, value));
  node.append(...children);
  return node;
}

// data: [{ label, value, muted?, title, lines }]
// options: { format, axisFormat?, valueLabel, legend?: [evidenziate, altre], reference?: { label, value } }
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
  const right = width - MARGIN.right;
  const bottom = HEIGHT - MARGIN.bottom;
  const ticks = niceTicks(Math.max(...data.map((item) => item.value ?? 0), reference?.value || 0));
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
  data.forEach((item, i) => {
    const center = MARGIN.left + band * (i + 0.5);
    const bar = svg('g', { class: 'bar' });
    if (item.value > 0) {
      bar.append(svg('path', {
        class: item.muted ? 'mark muted' : 'mark',
        d: roundedTop(center - barWidth / 2, y(item.value), barWidth, bottom),
      }));
    }
    const hit = svg('rect', {
      class: 'hit', x: center - band / 2, y: MARGIN.top, width: band, height: bottom - MARGIN.top,
      tabindex: 0, role: 'img', 'aria-label': `${item.title}. ${item.lines.join(', ')}`,
    });
    attachTooltip(hit, item.title, item.lines);
    bar.append(hit);
    chart.append(bar);
    if (i % labelStep === 0) {
      chart.append(svg('text', { x: center, y: HEIGHT - 8, 'text-anchor': 'middle' }, item.label));
    }
  });
  if (Number.isFinite(reference?.value)) {
    chart.append(
      svg('line', {
        class: 'reference', x1: MARGIN.left, x2: right, y1: y(reference.value), y2: y(reference.value),
        'pointer-events': 'none',
      }),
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

function dataTable(data, { format, valueLabel }) {
  return el('details', {}, el('summary', {}, 'Mostra i dati in tabella'), table([
    { label: 'Voce', text: true, value: (item) => item.tableLabel ?? item.label },
    { label: valueLabel, value: (item) => format(item.value) },
  ], data));
}

// Barre orizzontali con il valore alla fine. data: [{ label, value, title, lines }]
export function horizontalBars(data, { format, max }) {
  const top = max ?? Math.max(...data.map((item) => item.value));
  return el('div', { class: 'hbars' }, data.flatMap((item) => {
    const fill = el('div', { class: 'fill' });
    fill.style.width = `${(item.value / top) * 80}%`;
    const track = el('div', { class: 'track', tabindex: '0' }, fill, el('span', {}, format(item.value)));
    attachTooltip(track, item.title, item.lines);
    return [el('div', { class: 'name' }, item.label), track];
  }));
}
