// Tabella a doppia entrata: righe e colonne si trascinano per cambiarne l'ordine e si scambiano fra loro con l'icona in
// alto a destra. Ordine e verso restano salvati nel browser. Cliccando un'intestazione si ordina l'altro asse per i
// valori di quella voce; trascinando si torna all'ordine scelto a mano.
import { attachTooltip, card, el } from './dom.js';
import { t } from './i18n.js';
import { icon } from './tiles.js';

const DRAG_START = 5;       // px di spostamento prima che un clic diventi un trascinamento
const EDGE = 48;            // vicino al bordo, trascinando, la tabella scorre
const EDGE_STEP = 14;

// L'ordinamento per valori resta finché la pagina è aperta: { id: { axis: asse dell'intestazione cliccata, key, descending } }
const sorts = new Map();

// axes: i due assi, [righe, colonne] nel verso iniziale: { label, lines: [{ key, header: () => contenuto, pinned? }],
//   sortable: se le sue intestazioni ordinano l'altro asse }. Le voci pinned restano per prime e non si spostano
// value(row, column): il numero della cella; show(value, row, column): cosa mostrare
// compared: l'asse di cui si confrontano le voci, per segnare con ★ la migliore di ogni voce dell'altro
// sortValue(row, column, axis): il valore per ordinare cliccando un'intestazione di axis (senza, value)
export function matrixCard(id, {
  title, explanation, className = '', axes, value, show, compared, sortValue = value,
}, ...notes) {
  const storageKey = `matrix-${id}`;
  const saved = { swapped: false, orders: [null, null], ...JSON.parse(localStorage.getItem(storageKey) ?? '{}') };
  const holder = el('div', { class: 'scroll' });
  const swap = toolButton('swap', t('Inverti righe e colonne'), () => { saved.swapped = !saved.swapped; save(); });
  const reset = toolButton('reset', t('Ripristina l’ordine iniziale'), () => { saved.orders = [null, null]; sorts.delete(id); save(); });
  // Riga e colonna di una cella, nel verso iniziale, a partire da una voce di un asse e una dell'altro
  const pair = (axis, line, other) => (axis === 0 ? [line, other] : [other, line]);

  function save() {
    localStorage.setItem(storageKey, JSON.stringify(saved));
    draw();
  }

  function ordered(axis) {
    const { lines } = axes[axis];
    const free = lines.filter(({ pinned }) => !pinned);
    const sort = sorts.get(id);
    const by = sort && sort.axis !== axis ? axes[sort.axis].lines.find(({ key }) => key === sort.key) : null;
    const order = saved.orders[axis];
    if (by) {
      const number = (line) => sortValue(...pair(axis, line, by), sort.axis);
      const known = free.filter((line) => Number.isFinite(number(line)));
      known.sort((a, b) => (sort.descending ? -1 : 1) * (number(a) - number(b)));
      free.splice(0, free.length, ...known, ...free.filter((line) => !known.includes(line)));     // i dati mancanti in fondo
    } else if (order) {
      const position = ({ key }) => (order.includes(key) ? order.indexOf(key) : order.length);     // le voci nuove in fondo
      free.sort((a, b) => position(a) - position(b));
    }
    return [...lines.filter(({ pinned }) => pinned), ...free];
  }

  // Premendo più volte la stessa intestazione: dal più alto, dal più basso, poi di nuovo l'ordine di prima
  function sortBy(axis, key) {
    const current = sorts.get(id);
    if (current?.axis !== axis || current.key !== key) sorts.set(id, { axis, key, descending: true });
    else if (current.descending) current.descending = false;
    else sorts.delete(id);
    draw();
  }

  // Sposta una voce nel posto "index" fra quelle visibili non fissate
  function move(axis, key, index) {
    const keys = ordered(axis).filter(({ pinned }) => !pinned).map((line) => line.key);
    const from = keys.indexOf(key);
    const to = index > from ? index - 1 : index;
    if (to === from || to < 0 || to >= keys.length) return false;
    keys.splice(to, 0, ...keys.splice(from, 1));
    // Chi ora non si vede (altro periodo o modalità) resta nell'elenco
    saved.orders[axis] = [...keys, ...(saved.orders[axis] ?? []).filter((other) => !keys.includes(other))];
    if (sorts.has(id) && sorts.get(id).axis !== axis) sorts.delete(id);
    save();
    return true;
  }

  function header(axis, line, horizontal) {
    const { sortable } = axes[axis];
    const content = [line.pinned ? null : el('span', { class: 'grip', 'aria-hidden': 'true' }), el('span', { class: 'name' }, line.header())];
    const inner = sortable
      ? el('button', { type: 'button' }, content)
      : el('div', { class: 'plain', tabindex: line.pinned ? null : '0' }, content);
    const sort = sorts.get(id);
    const node = el('th', {
      class: line.pinned ? 'pinned-line' : 'movable', scope: horizontal ? 'col' : 'row', 'data-axis': String(axis), 'data-key': line.key,
      'aria-sort': sort?.axis === axis && sort.key === line.key ? (sort.descending ? 'descending' : 'ascending') : null,
    }, inner);
    const drag = line.pinned ? null : draggable(node, axis, line.key, horizontal);
    if (sortable) inner.addEventListener('click', () => { if (!drag?.justEnded()) sortBy(axis, line.key); });
    if (!line.pinned) {
      // Da tastiera: Maiusc e le frecce
      inner.addEventListener('keydown', (event) => {
        const step = event.shiftKey && { [horizontal ? 'ArrowLeft' : 'ArrowUp']: -1, [horizontal ? 'ArrowRight' : 'ArrowDown']: 2 }[event.key];
        if (!step) return;
        event.preventDefault();
        const position = ordered(axis).filter(({ pinned }) => !pinned).findIndex(({ key }) => key === line.key);
        if (move(axis, line.key, position + step)) {
          headers(axis).find((other) => other.dataset.key === line.key)?.firstElementChild.focus();
        }
      });
    }
    return node;
  }

  const headers = (axis) => [...holder.querySelectorAll('th.movable')].filter((node) => node.dataset.axis === String(axis));

  // Il trascinamento con gli eventi del puntatore: quello nativo in Firefox non parte da un pulsante
  function draggable(node, axis, key, horizontal) {
    let ended = false;
    // Le parti da segnare: le celle della colonna, oppure la riga intera
    const partsOf = (other) => (horizontal ? [...holder.querySelectorAll('tr')].map((row) => row.cells[other.cellIndex])
      : [other.parentElement]);
    const unmark = () => holder.querySelectorAll('.dragged, .drop-before, .drop-after')
      .forEach((cell) => cell.classList.remove('dragged', 'drop-before', 'drop-after'));

    node.addEventListener('pointerdown', (down) => {
      if (down.button !== 0) return;
      let index = null;       // dove finirebbe; null finché il trascinamento non è cominciato
      const follow = (event) => {
        if (index === null && Math.hypot(event.clientX - down.clientX, event.clientY - down.clientY) < DRAG_START) return;
        event.preventDefault();
        document.body.classList.add('dragging');
        scrollAtEdges(event);
        const all = headers(axis);
        const boxes = all.map((other) => other.getBoundingClientRect());
        const at = horizontal ? event.clientX : event.clientY;
        const [start, end] = horizontal ? ['left', 'right'] : ['top', 'bottom'];
        const found = boxes.findIndex((box) => at < box[end]);
        const over = found < 0 ? all.length - 1 : found;
        const after = at > (boxes[over][start] + boxes[over][end]) / 2;
        index = over + Number(after);
        unmark();
        partsOf(node).forEach((cell) => cell.classList.add('dragged'));
        partsOf(all[over]).forEach((cell) => cell.classList.add(after ? 'drop-after' : 'drop-before'));
      };
      const stop = (event) => {
        removeEventListener('pointermove', follow);
        ['pointerup', 'pointercancel'].forEach((type) => removeEventListener(type, stop));
        removeEventListener('keydown', cancel, true);
        document.body.classList.remove('dragging');
        unmark();
        if (index === null) return;
        ended = true;         // il clic che segue il rilascio non deve ordinare
        setTimeout(() => { ended = false; });
        if (event.type === 'pointerup') move(axis, key, index);
      };
      const cancel = (event) => { if (event.key === 'Escape') stop(event); };
      addEventListener('pointermove', follow);
      ['pointerup', 'pointercancel'].forEach((type) => addEventListener(type, stop));
      addEventListener('keydown', cancel, true);
    });
    return { justEnded: () => ended };
  }

  function scrollAtEdges({ clientX, clientY }) {
    const box = holder.getBoundingClientRect();
    const step = (at, start, end) => (at > end - EDGE ? EDGE_STEP : at < start + EDGE ? -EDGE_STEP : 0);
    holder.scrollBy(step(clientX, box.left, box.right), step(clientY, box.top, box.bottom));
  }

  function draw() {
    const [side, top] = saved.swapped ? [1, 0] : [0, 1];
    const [rows, columns] = [ordered(side), ordered(top)];
    const valueAt = (row, column) => value(...pair(side, row, column));
    // La migliore di ogni voce dell'asse non confrontato; nessuna se sono tutte uguali
    const bestOf = (line) => {
      const values = axes[compared].lines.filter(({ pinned }) => !pinned)
        .map((other) => value(...pair(compared, other, line))).filter(Number.isFinite);
      return new Set(values).size > 1 ? Math.max(...values) : NaN;
    };
    const bests = new Map(axes[1 - compared].lines.map((line) => [line, bestOf(line)]));
    const cell = (row, column) => {
      const number = valueAt(row, column);
      const isBest = !row.pinned && !column.pinned && number === bests.get(compared === side ? column : row);
      return el('td', { class: column.pinned ? 'pinned-line' : '' },
        el('span', { class: isBest ? 'best' : '' }, show(number, ...pair(side, row, column)) ?? '–'));
    };
    const line = (row) => el('tr', { class: row.pinned ? 'pinned' : '' }, header(side, row, false), columns.map((column) => cell(row, column)));
    const { scrollLeft, scrollTop } = holder;
    holder.replaceChildren(el('table', {},
      el('thead', {}, el('tr', {}, el('th', { class: 'corner' }, axes[side].label), columns.map((column) => header(top, column, true))),
        rows.filter(({ pinned }) => pinned).map(line)),
      el('tbody', {}, rows.filter(({ pinned }) => !pinned).map(line))));
    holder.scrollTo(scrollLeft, scrollTop);
    swap.setAttribute('aria-pressed', String(saved.swapped));
    reset.hidden = !saved.orders.some(Boolean);
  }

  draw();
  const section = card(title, explanation, el('div', { class: `matrix ${className}` }, holder), ...notes);
  section.classList.add('with-tools');
  section.append(el('div', { class: 'card-tools' }, reset, swap));
  return section;
}

function toolButton(name, label, onclick) {
  const button = el('button', { type: 'button', 'aria-label': label, onclick }, icon(name));
  attachTooltip(button, null, [label]);
  return button;
}
