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

// La spiegazione compare passando sul titolo o premendo la "i" accanto
export function heading(title, explanation, className = '') {
  if (!explanation) return el('h2', { class: className }, title);
  const button = el('button', {
    type: 'button', class: 'explain', 'aria-label': explanation, onclick: () => button.focus(),
  }, 'i');
  const node = el('h2', { class: `${className} explained` }, title, button);
  [node, button].forEach((target) => attachTooltip(target, null, [explanation]));
  return node;
}

export function card(title, explanation, ...content) {
  return el('section', { class: 'card' }, heading(title, explanation), ...content);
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
// options: { id, onRowClick, pinned: riga che resta sempre in vista sotto le intestazioni,
//   selected: riga evidenziata, poi lo diventa quella cliccata, canClick: (riga) => se si può cliccare }
export function table(columns, rows, {
  id = '', onRowClick, pinned, selected, canClick = () => true,
} = {}) {
  const scales = new Map(columns.map((column) => [column, scaleOf(column, rows, pinned)]));
  const body = el('tbody');
  const headings = columns.map((column) => el('th', { class: column.text ? 'text' : '', scope: 'col' },
    el('button', { type: 'button', onclick: () => sortBy(column) }, column.label)));

  // Premendo più volte la stessa intestazione: un verso, l'altro, poi di nuovo l'ordine iniziale
  function sortBy({ label, text }) {
    const current = chosenSorts.get(id);
    const first = !text;
    if (current?.label !== label) chosenSorts.set(id, { label, descending: first });
    else if (current.descending === first) chosenSorts.set(id, { label, descending: !first });
    else chosenSorts.delete(id);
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
    body.replaceChildren(...sorted.map((row) => {
      const line = el('tr', onRowClick && canClick(row) ? clickable(() => choose(row, line)) : {},
        columns.map((each) => cell(each, row, scales.get(each))));
      if (row === selected) line.setAttribute('aria-current', 'true');
      return line;
    }));
  }

  function choose(row, line) {
    if (selected) {
      selected = row;
      body.querySelector('[aria-current]')?.removeAttribute('aria-current');
      line.setAttribute('aria-current', 'true');
    }
    onRowClick(row);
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
    bar && value > 0 ? databar(value / top) : null);
}

function databar(share) {
  const node = el('span', { class: 'databar', style: `--fill: ${share * 100}%` });
  attachTooltip(node, null, ['La barra serve a confrontare le righe a colpo d’occhio: più è lunga, più il valore è alto.']);
  return node;
}

const clickable = (action) => ({
  class: 'clickable',
  tabindex: '0',
  onclick: action,
  onkeydown: (event) => { if (event.key === 'Enter') action(); },
});

export function attachTooltip(node, title, lines = []) {
  const tooltip = document.getElementById('tooltip');
  const show = (x, y) => {
    tooltip.replaceChildren(...(title ? [el('b', {}, title)] : []), ...lines.map((line) => el('span', {}, line)));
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
