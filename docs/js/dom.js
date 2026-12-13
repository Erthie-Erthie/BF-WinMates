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

// columns: [{ label, text?: true, value: (riga) => testo, cellClass?: (riga) => classe }]
export function table(columns, rows, onRowClick) {
  const className = (column) => (column.text ? 'text' : '');
  return el('div', { class: 'scroll' }, el('table', {},
    el('thead', {}, el('tr', {},
      columns.map((column) => el('th', { class: className(column), scope: 'col' }, column.label)))),
    el('tbody', {}, rows.map((row) => el('tr', rowAttributes(row, onRowClick),
      columns.map((column) => el('td', {
        class: `${className(column)} ${column.cellClass?.(row) ?? ''}`,
      }, column.value(row) ?? '–')))))));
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
