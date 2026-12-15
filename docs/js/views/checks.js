// Possibili errori: partite incomplete, file non riconosciuti, nickname letti male.
import { send } from '../data.js';
import { attachTooltip, card, el } from '../dom.js';
import * as format from '../format.js';
import { FREQUENT_MATCHES, frequentTeammates } from '../stats.js';
import { icon } from '../tiles.js';
import { editMatch } from './matches.js';

export function checks({ allMatches, issues, rejected, renames, aliases, accounts = {}, config, columns, refresh }) {
  const wrong = allMatches.filter((match) => issues[match.id]).reverse();
  return el('div', { class: 'stack' },
    card('Partite da controllare',
      'Valori mancanti e totali che non tornano. Se i dati sono giusti così, puoi confermarli.',
      wrong.length
        ? wrong.map((match) => el('div', { class: 'issue' },
          el('div', { class: 'grow' },
            el('strong', {}, `⚠ ${match.file}`),
            el('span', { class: 'note' }, ` ${match.mode ?? ''}, ${format.date(match.date)}`),
            el('ul', {}, issues[match.id].map(({ message }) => el('li', {}, message)))),
          folderButton(match.id),
          el('button', { onclick: () => editMatch(match, { issues, columns, refresh }) }, 'Controlla')))
        : el('p', {}, '✓ Tutte le partite sono complete.')),
    card('File non riconosciuti', 'Immagini nella cartella che non sembrano la schermata "Your squad".',
      rejected.length
        ? rejected.map(({ file, error }) => el('div', { class: 'issue' },
          el('div', { class: 'grow' }, file, el('div', { class: 'note' }, error)), folderButton(file)))
        : el('p', {}, '✓ Nessuno.')),
    aliasCard({ config, allMatches, aliases, refresh }),
    nicknameCard({ config, allMatches, renames, accounts, refresh }));
}

// file: l’id di una partita o il percorso di un file non riconosciuto
function folderButton(file) {
  const text = 'Apri la cartella del file';
  const open = async () => {
    try {
      await send('show-file', { file });
    } catch (problem) {
      button.replaceChildren(`⚠ ${problem.message}`);
    }
  };
  const button = el('button', { type: 'button', class: 'open-folder', 'aria-label': text, onclick: open }, icon('folder'));
  attachTooltip(button, null, [text]);
  return button;
}

// Dopo una modifica la pagina si ridisegna: l’esito di ogni scheda va ricordato per poterlo mostrare
const lastResults = {};

// action: fa la modifica e restituisce il testo dell’esito
function actionRunner(id, refresh) {
  const result = el('p', { role: 'status' }, lastResults[id] ?? '');
  const run = async (action) => {
    try {
      lastResults[id] = await action();
      await refresh();
    } catch (problem) {
      result.textContent = `⚠ ${problem.message}`;
    }
  };
  return { result, run };
}

function aliasCard({ config, allMatches, aliases, refresh }) {
  const mates = frequentTeammates(config.nickname, allMatches);
  const { result, run } = actionRunner('alias', refresh);
  const row = ({ name }) => {
    const input = el('input', { value: aliases[name] ?? '', placeholder: 'Soprannome', 'aria-label': `Soprannome di ${name}` });
    const save = async () => {
      const alias = input.value.trim();
      await send('nickname/alias', { name, alias });
      return alias ? `✓ ${name} ora compare come ${alias}.` : `✓ ${name} compare con il suo nickname.`;
    };
    return el('form', { class: 'nickname', onsubmit: (event) => { event.preventDefault(); run(save); } },
      el('strong', {}, name), input, el('button', {}, 'Salva'));
  };
  return card('Soprannomi dei teammates',
    'Il nome che vuoi vedere al posto del nickname, in tutte le statistiche e nella pagina per gli amici. '
      + 'Le partite salvate tengono il nickname del gioco. Per toglierlo, svuota la casella e salva.',
    result, mates.length ? el('div', { class: 'grid aliases' }, mates.map(row))
      : el('p', { class: 'note' }, `Compaiono i teammates con almeno ${FREQUENT_MATCHES} partite insieme.`));
}

// Nickname da controllare e account EA: ogni teammate ha un riquadro con tutte e due le cose
function nicknameCard({ config, allMatches, renames, accounts, refresh }) {
  const mates = frequentTeammates(config.nickname, allMatches);
  const isConfirmed = ({ name }) => renames[name] === name;
  const { result, run } = actionRunner('nickname', refresh);
  const confirm = (name, confirmed) => run(async () => {
    await send('nickname/confirm', { name, confirmed });
    return confirmed ? `✓ ${name} è confermato.` : `${name} è di nuovo fra quelli da controllare.`;
  });
  const correct = (old, corrected) => run(async () => {
    const { matches } = await send('rename', { old, new: corrected });
    return `✓ Salvato: ${old} ora è ${corrected} in ${matches} ${matches === 1 ? 'partita' : 'partite'}.`;
  });
  const find = (name, eaId) => run(async () => {
    await send('nickname/account', { name, ea_id: eaId });
    return `✓ Trovato l’account EA ${eaId || name}: da ora si registrano anche i danni di ${name}.`;
  });
  // Prima quelli da controllare; ognuno su una riga sola
  const ordered = [...mates.filter((mate) => !isConfirmed(mate)), ...mates.filter(isConfirmed)];
  const row = (mate) => el('div', { class: 'mate-row' },
    isConfirmed(mate) ? confirmedName(mate, confirm) : uncheckedName(mate, confirm, correct),
    accountForm(mate.name, accounts[mate.name], find));
  const unchecked = mates.length - mates.filter(isConfirmed).length;

  return card('Nickname e account EA dei teammates',
    'Alcune lettere sono identiche nel font del gioco (I, l, 1): controlla che i nomi siano scritti bene. '
      + 'Conferme e correzioni valgono per tutte le partite, anche future, e vengono salvate nel foglio Google. '
      + 'L’account EA serve per i danni di ogni giocatore, che arrivano dai totali ufficiali del suo account: il programma '
      + 'lo cerca con il nickname; se non lo trova, scrivi il nome dell’account EA e premi Cerca. Il profilo deve essere '
      + 'pubblico, e i danni si registrano solo nelle partite giocate con il programma aperto.',
    result,
    mates.length ? el('div', { class: 'mates' },
      el('div', { class: 'mate-row mate-head' },
        el('span', {}, unchecked ? `Nickname (${unchecked} da controllare)` : '✓ Nickname tutti controllati'),
        el('span', {}, 'Partite'), el('span', {}), el('span', {}, 'Account EA'), el('span', {})),
      ordered.map(row)) : null,
    el('p', { class: 'note' }, `Compaiono i teammates con almeno ${FREQUENT_MATCHES} partite insieme. `
      + 'Per gli altri apri la partita dalla scheda Partite.'),
    renameHistory(Object.entries(renames).filter(([old, corrected]) => old !== corrected)));
}

const played = ({ matches }) => el('span', { class: 'note' }, String(matches));

// Le tre celle del nickname: nome (modificabile se da controllare), partite, pulsante
function uncheckedName(mate, confirm, correct) {
  const input = el('input', { value: mate.name, 'aria-label': `Nickname giusto di ${mate.name}` });
  const button = el('button', { class: 'primary' }, '✓ È giusto');
  input.addEventListener('input', () => {
    button.textContent = input.value.trim() === mate.name ? '✓ È giusto' : 'Correggi';
  });
  return el('form', {
    onsubmit: (event) => {
      event.preventDefault();
      const name = input.value.trim();
      if (name === mate.name) confirm(name, true);
      else correct(mate.name, name);
    },
  }, input, played(mate), button);
}

function confirmedName(mate, confirm) {
  return el('div', { class: 'cells' }, el('strong', { class: 'ok' }, `✓ ${mate.name}`), played(mate),
    el('button', { type: 'button', onclick: () => confirm(mate.name, false) }, 'Ricontrolla'));
}

// Le due celle dell'account EA: lo stato della ricerca e una casella per scrivere quello giusto
function accountForm(name, account, find) {
  let status = el('span', { class: 'note' }, 'Da cercare');
  if (account?.user_id) status = el('span', { class: 'ok' }, '✓ Trovato');
  else if (account) {
    status = el('span', { class: 'badge', tabindex: '0' }, '⚠ Non trovato');
    attachTooltip(status, null, ['Scrivi il nome del suo account EA e premi Cerca. Il nome che si vede nel gioco può '
      + 'essere diverso, o appartenere a un’altra persona: chiedigli quello del suo account EA (è nell’app EA, anche '
      + 'per chi gioca da Steam, o su ea.com).']);
  }
  const input = el('input', { value: account?.ea_id ?? '', placeholder: name, 'aria-label': `Account EA di ${name}` });
  return el('form', { onsubmit: (event) => { event.preventDefault(); find(name, input.value.trim()); } },
    status, el('div', { class: 'field' }, input, el('button', {}, 'Cerca')));
}

function renameHistory(entries) {
  if (!entries.length) return null;
  return el('details', {}, el('summary', {}, `Correzioni salvate (${entries.length})`),
    el('ul', {}, entries.map(([old, corrected]) => el('li', {}, `${old} → ${corrected}`))));
}
