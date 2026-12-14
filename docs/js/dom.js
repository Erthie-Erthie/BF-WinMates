// Piccoli aiuti per costruire la pagina. I testi sono sempre inseriti come testo,
// mai come HTML: i nickname arrivano dall'esterno.

export function el(tag, attributes = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) {
    if (name.startsWith('on')) node.addEventListener(name.slice(2), value);
    else if (name === 'class') node.className = value;
    else if (name in node && typeof value !== 'string') node[name] = value;
    else if (value !== null && value !== undefined) node.setAttribute(name, value);
  }
  node.append(...children.flat().filter((child) => child !== null && child !== undefined));
  return node;
}

export function card(title, note, ...content) {
  return el('section', { class: 'card' },
    el('h2', {}, title), note ? el('p', { class: 'note' }, note) : null, ...content);
}

export const externalLink = (href, text) => el('a', { href, target: '_blank', rel: 'noopener' }, text);

// Un valore con un dettaglio più piccolo accanto, es. "30%  3 su 10"
export const withDetail = (value, detail) => [value, el('small', {}, detail)];

const hasValue = (value) => value !== null && value !== undefined && !Number.isNaN(value);
const compare = (a, b) => (typeof a === 'string' ? a.localeCompare(b, 'it', { numeric: true }) : a - b);

// L'ordinamento scelto resta anche quando la pagina si ridisegna: { id tabella: { label, descending } }
const chosenSorts = new Map();

// columns: [{ label, get: (riga) => valore usato per ordinare, show?: (valore, riga) => cosa mostrare,
//   text?: true, bar?: true o massimo (barra nella cella), best?: 'max' | 'min' (evidenzia il migliore),
//   cellClass?: (riga) => classe }]
// options: { id, onRowClick, pinned: riga che resta sempre in vista sotto le intestazioni }
export function table(columns, rows, { id = '', onRowClick, pinned } = {}) {
  const scales = new Map(columns.map((column) => [column, scaleOf(column, rows, pinned)]));
  const body = el('tbody');
  const headings = columns.map((column) => el('th', { class: column.text ? 'text' : '', scope: 'col' },
    el('button', { type: 'button', onclick: () => sortBy(column) }, column.label)));

  function sortBy(column) {
    const current = chosenSorts.get(id);
    const descending = current?.label === column.label ? !current.descending : !column.text;
    chosenSorts.set(id, { label: column.label, descending });
    draw();
  }

  function draw() {
    const sort = chosenSorts.get(id);
    const column = columns.find(({ label }) => label === sort?.label);
    headings.forEach((heading, i) => {
      if (columns[i] === column) heading.ariaSort = sort.descending ? 'descending' : 'ascending';
      else heading.removeAttribute('aria-sort');
    });
    const sorted = column ? sortRows(rows, column, sort.descending) : rows;
    body.replaceChildren(...sorted.map((row) => el('tr', rowAttributes(row, onRowClick),
      columns.map((each) => cell(each, row, scales.get(each))))));
  }

  draw();
  return el('div', { class: 'scroll' }, el('table', {},
    el('thead', {}, el('tr', {}, headings),
      pinned ? el('tr', { class: 'pinned' }, columns.map((column) => cell(column, pinned, scales.get(column)))) : null),
    body));
}

function sortRows(rows, { get }, descending) {
  const known = rows.filter((row) => hasValue(get(row)));
  known.sort((a, b) => (descending ? -1 : 1) * compare(get(a), get(b)));
  return [...known, ...rows.filter((row) => !hasValue(get(row)))];     // i dati mancanti sempre in fondo
}

function scaleOf({ get, bar, best }, rows, pinned) {
  const values = rows.map(get).filter(Number.isFinite);
  const different = new Set(values).size > 1;
  return {
    top: typeof bar === 'number' ? bar : Math.max(...values, pinned && bar ? get(pinned) || 0 : 0),
    best: best && different ? Math[best](...values) : NaN,
  };
}

function cell({ get, show = (value) => value, text, bar, cellClass }, row, { top, best }) {
  const value = get(row);
  return el('td', { class: `${text ? 'text' : ''} ${cellClass?.(row) ?? ''}` },
    el('span', { class: value === best ? 'best' : '' }, show(value, row) ?? '–'),
    bar && value > 0 ? el('span', { class: 'databar', style: `--fill: ${(value / top) * 100}%` }) : null);
}

function rowAttributes(row, onRowClick) {
  if (!onRowClick) return {};
  return {
    class: 'clickable',
    tabindex: '0',
    onclick: () => onRowClick(row),
    onkeydown: (event) => { if (event.key === 'Enter') onRowClick(row); },
  };
}

export function attachTooltip(node, title, lines = []) {
  const tooltip = document.getElementById('tooltip');
  const show = (x, y) => {
    tooltip.replaceChildren(el('b', {}, title), ...lines.map((line) => el('span', {}, line)));
    tooltip.hidden = false;
    const { width, height } = tooltip.getBoundingClientRect();
    tooltip.style.left = `${Math.max(8, Math.min(x + 14, innerWidth - width - 8))}px`;
    tooltip.style.top = `${y - height - 12 < 8 ? y + 18 : y - height - 12}px`;
  };
  const hide = () => { tooltip.hidden = true; };
  node.addEventListener('pointermove', (event) => show(event.clientX, event.clientY));
  node.addEventListener('pointerleave', hide);
  node.addEventListener('focus', () => {
    const box = node.getBoundingClientRect();
    show(box.left + box.width / 2, box.top);
  });
  node.addEventListener('blur', hide);
}
