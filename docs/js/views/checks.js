// Possibili errori: partite incomplete, file non riconosciuti, nickname letti male.
import { send } from '../data.js';
import { card, el } from '../dom.js';
import * as format from '../format.js';
import { playerNames } from '../stats.js';
import { editMatch } from './matches.js';

export function checks({ allMatches, issues, rejected, columns, refresh }) {
  const wrong = allMatches.filter((match) => issues[match.id]).reverse();
  return el('div', { class: 'stack' },
    card('Partite da controllare',
      'Valori mancanti, totali che non tornano e partite doppie. Se i dati sono giusti così, puoi confermarli.',
      wrong.length
        ? wrong.map((match) => el('div', { class: 'issue' },
          el('div', { class: 'grow' },
            el('strong', {}, `⚠ ${match.file}`),
            el('span', { class: 'note' }, ` ${match.mode ?? ''}, ${format.date(match.date)}`),
            el('ul', {}, issues[match.id].map(({ message }) => el('li', {}, message)))),
          el('button', { onclick: () => editMatch(match, { issues, columns, refresh }) }, 'Controlla')))
        : el('p', {}, '✓ Tutte le partite sono complete.')),
    card('File non riconosciuti', 'Immagini nella cartella che non sembrano la schermata "Your squad".',
      rejected.length
        ? rejected.map(({ file, error }) => el('div', { class: 'issue' },
          el('div', { class: 'grow' }, file, el('div', { class: 'note' }, error))))
        : el('p', {}, '✓ Nessuno.')),
    card('Correggi un nickname',
      'Alcune lettere sono identiche nel font del gioco (I, l, 1). La correzione vale per tutte le partite, anche future.',
      renameForm(allMatches, refresh)));
}

function renameForm(matches, refresh) {
  const select = el('select', { 'aria-label': 'Nickname letto male' },
    playerNames(matches).map(({ name }) => el('option', {}, name)));
  const input = el('input', { placeholder: 'Nickname corretto', 'aria-label': 'Nickname corretto' });
  const error = el('p', { role: 'alert' });
  select.addEventListener('change', () => { input.value = select.value; });
  return el('form', {
    onsubmit: async (event) => {
      event.preventDefault();
      try {
        await send('rename', { old: select.value, new: input.value });
        await refresh();
      } catch (problem) {
        error.textContent = problem.message;
      }
    },
  }, el('div', { class: 'row' }, select, input, el('button', { class: 'primary' }, 'Correggi')), error);
}
