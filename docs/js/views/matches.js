// Elenco delle partite e finestra per correggerle.
import { readOnly, screenshotUrl, send } from '../data.js';
import { card, el, table } from '../dom.js';
import * as format from '../format.js';
import { players } from '../stats.js';

export function matchList({ matches, issues, columns, refresh }) {
  const wrong = (match, key) => (issues[match.id] ?? []).some(({ field }) => field === key);
  const column = (key, label, show = (value) => value, text = false) => ({
    label, text, value: (match) => (match[key] === null ? '–' : show(match[key])),
    cellClass: (match) => (wrong(match, key) ? 'wrong' : ''),
  });
  return card('Partite', readOnly ? 'Dalla più recente' : 'Dalla più recente. Clicca una riga per vedere lo screenshot e correggere i dati.',
    table([
      column('date', 'Data', format.date, true),
      column('time', 'Ora', format.hour, true),
      column('placement', 'Posizione', format.place),
      column('duration', 'Durata'),
      column('squad_kills', 'Kill squadra', format.whole),
      column('squad_damage', 'Danni squadra', format.whole),
      {
        label: 'Giocatori (kill)', text: true,
        value: (match) => players(match).map(({ name, kills }) => `${name} (${kills ?? '?'})`).join(', '),
      },
      { label: 'Verifica', text: true, value: (match) => checkLabel(match) },
    ], [...matches].reverse(), readOnly ? null : (match) => editMatch(match, { issues, columns, refresh })));
}

function checkLabel(match) {
  return match.check === 'OK'
    ? el('span', { class: 'ok' }, '✓ OK')
    : el('span', { class: 'badge', title: match.check ?? '' }, '⚠ Da controllare');
}

export function editMatch(match, { issues, columns, refresh }) {
  const found = issues[match.id] ?? [];
  const inputs = new Map();
  const error = el('p', { role: 'alert' });

  const field = (column, label) => {
    const input = el('input', {
      value: String(match[column.key] ?? ''), inputmode: column.kind === 'number' ? 'numeric' : 'text',
    });
    inputs.set(column.key, input);
    return el('label', { class: found.some((issue) => issue.field === column.key) ? 'wrong' : '' }, label, input);
  };
  const group = (title, group_, label = (column) => column.label) => el('fieldset', {},
    el('legend', {}, title), el('div', { class: 'fields' }, group_.map((c) => field(c, label(c)))));

  const editable = columns.filter((column) => column.editable && column.key !== 'confirmed');
  const slots = match.mode === 'Duo' ? [1, 2] : [1, 2, 3, 4];
  const playerGroup = (slot) => group(slot === 1 ? 'Io' : `Compagno ${slot - 1}`,
    editable.filter(({ key }) => key.startsWith(`p${slot}_`)),
    ({ label }) => label.replace(/^(Io|Compagno \d)\s*/, '') || 'nickname');

  const run = async (action) => {
    try {
      await action();
      dialog.close();
      await refresh();
    } catch (problem) {
      error.textContent = problem.message;
    }
  };
  const save = (extra = {}) => run(() => send('match', {
    id: match.id,
    values: { ...Object.fromEntries([...inputs].map(([key, input]) => [key, input.value])), ...extra },
  }));
  const remove = () => {
    if (confirm('Eliminare questa partita? Lo screenshot resta nella cartella ma non verrà più importato.')) {
      run(() => send('match/delete', { id: match.id }));
    }
  };

  const dialog = el('dialog', { onclose: () => dialog.remove() },
    el('h2', {}, `${match.file} – ${format.date(match.date)}, ${format.hour(match.time)}`),
    found.length ? el('ul', {}, found.map(({ message }) => el('li', {}, message))) : null,
    el('img', { src: screenshotUrl(match.id), alt: 'Screenshot della partita', loading: 'lazy', onerror: noScreenshot }),
    el('form', { onsubmit: (event) => { event.preventDefault(); save(); } },
      group('Partita', editable.filter(({ key }) => !/^p\d_/.test(key))),
      slots.map(playerGroup),
      error,
      el('div', { class: 'actions' },
        el('button', { class: 'primary' }, 'Salva'),
        found.length ? el('button', { type: 'button', onclick: () => save({ confirmed: 'Sì' }) }, 'Salva e conferma così') : null,
        el('button', { type: 'button', onclick: () => dialog.close() }, 'Annulla'),
        el('button', { type: 'button', class: 'push', onclick: remove }, 'Elimina partita'))));
  document.body.append(dialog);
  dialog.showModal();
}

// Succede con le partite recuperate dal foglio, che contiene solo i dati
function noScreenshot({ target }) {
  target.replaceWith(el('p', { class: 'note' }, 'Lo screenshot di questa partita non è su questo PC.'));
}
