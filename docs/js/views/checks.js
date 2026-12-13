// Possibili errori: partite incomplete, file non riconosciuti, nickname letti male.
import { send } from '../data.js';
import { card, el } from '../dom.js';
import * as format from '../format.js';
import { FREQUENT_MATCHES, frequentTeammates } from '../stats.js';
import { editMatch } from './matches.js';

export function checks({ allMatches, issues, rejected, renames, config, columns, refresh }) {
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
      'Facoltativo: serve solo se un nome qui sotto è scritto male. Alcune lettere sono identiche nel font del gioco '
        + '(I, l, 1). La correzione vale per tutte le partite, anche future.',
      renameForm(frequentTeammates(config.nickname, allMatches), refresh),
      renameHistory(renames ?? {})));
}

// Dopo una correzione la pagina si ridisegna: l’esito va ricordato per poterlo mostrare
let lastRename = '';

function renameForm(mates, refresh) {
  if (!mates.length) return el('p', {}, `Nessun compagno con almeno ${FREQUENT_MATCHES} partite insieme.`);
  const select = el('select', { 'aria-label': 'Nickname letto male' },
    mates.map(({ name, matches }) => el('option', { value: name }, `${name} (${matches} partite)`)));
  const input = el('input', { value: select.value, 'aria-label': 'Nickname corretto' });
  const result = el('p', { role: 'status' }, lastRename);
  select.addEventListener('change', () => { input.value = select.value; });
  return el('form', {
    onsubmit: async (event) => {
      event.preventDefault();
      const [old, corrected] = [select.value, input.value.trim()];
      try {
        const { matches } = await send('rename', { old, new: corrected });
        lastRename = `✓ Salvato: ${old} ora è ${corrected} in ${matches} ${matches === 1 ? 'partita' : 'partite'}.`;
        await refresh();
      } catch (problem) {
        result.textContent = `⚠ ${problem.message}`;
      }
    },
  },
  el('div', { class: 'row' }, select, input, el('button', { class: 'primary' }, 'Correggi')),
  result,
  el('p', { class: 'note' }, `Compaiono i compagni con almeno ${FREQUENT_MATCHES} partite insieme. `
    + 'Per gli altri apri la partita dalla scheda Partite.'));
}

function renameHistory(renames) {
  const entries = Object.entries(renames);
  if (!entries.length) return null;
  return el('details', {}, el('summary', {}, `Correzioni salvate (${entries.length})`),
    el('ul', {}, entries.map(([old, corrected]) => el('li', {}, `${old} → ${corrected}`))));
}
