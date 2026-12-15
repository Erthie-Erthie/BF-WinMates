// Possibili errori: partite incomplete, file non riconosciuti, nickname letti male.
import { send } from '../data.js';
import { attachTooltip, card, el, explained } from '../dom.js';
import * as format from '../format.js';
import { t, translated } from '../i18n.js';
import { FREQUENT_MATCHES, frequentTeammates } from '../stats.js';
import { icon } from '../tiles.js';
import { editMatch } from './matches.js';

export function checks({ allMatches, issues, rejected, renames, aliases, accounts = {}, config, columns, refresh }) {
  const wrong = allMatches.filter((match) => issues[match.id]).reverse();
  return el('div', { class: 'stack' },
    card(t('Partite da controllare'),
      t('Valori mancanti e totali che non tornano. Se i dati sono giusti così, puoi confermarli.'),
      wrong.length
        ? wrong.map((match) => el('div', { class: 'issue' },
          el('div', { class: 'grow' },
            el('strong', {}, `⚠ ${match.file}`),
            el('span', { class: 'note' }, ` ${match.mode ?? ''}, ${format.date(match.date)}`),
            el('ul', {}, issues[match.id].map(({ message }) => el('li', {}, translated(message))))),
          folderButton(match.id),
          el('button', { onclick: () => editMatch(match, { issues, columns, refresh }) }, t('Controlla'))))
        : el('p', {}, t('✓ Tutte le partite sono complete.'))),
    card(t('File non usati'), t('Immagini nella cartella che non vengono usate: non sembrano la schermata "Your squad", oppure sono di partite in cui non c’eri.'),
      rejected.length
        ? rejected.map(({ file, error }) => el('div', { class: 'issue' },
          el('div', { class: 'grow' }, file, el('div', { class: 'note' }, translated(error))), folderButton(file)))
        : el('p', {}, t('✓ Nessuno.'))),
    teammatesCard({ config, allMatches, renames, aliases, accounts, refresh }));
}

// file: l’id di una partita o il percorso di un file non riconosciuto
function folderButton(file) {
  const text = t('Apri la cartella del file');
  const open = async () => {
    try {
      await send('show-file', { file });
    } catch (problem) {
      button.replaceChildren(`⚠ ${translated(problem.message)}`);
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
      result.textContent = `⚠ ${translated(problem.message)}`;
    }
  };
  return { result, run };
}

// Ogni teammate abituale su una riga: nickname da controllare, soprannome e account EA
function teammatesCard({ config, allMatches, renames, aliases, accounts, refresh }) {
  const mates = frequentTeammates(config.nickname, allMatches);
  const isConfirmed = ({ name }) => renames[name] === name;
  const { result, run } = actionRunner('nickname', refresh);
  const confirm = (name, confirmed) => run(async () => {
    await send('nickname/confirm', { name, confirmed });
    return confirmed ? t('✓ {name} è confermato.', { name }) : t('{name} è di nuovo fra quelli da controllare.', { name });
  });
  const correct = (old, corrected) => run(async () => {
    const { matches } = await send('rename', { old, new: corrected });
    return matches === 1
      ? t('✓ Salvato: {old} ora è {corrected} in {matches} partita.', { old, corrected, matches })
      : t('✓ Salvato: {old} ora è {corrected} in {matches} partite.', { old, corrected, matches });
  });
  const find = (name, eaId) => run(async () => {
    await send('nickname/account', { name, ea_id: eaId });
    return t('✓ Trovato l’account EA {account}: da ora si registrano anche i danni di {name}.', { account: eaId || name, name });
  });
  const saveAlias = (name, alias) => run(async () => {
    await send('nickname/alias', { name, alias });
    return alias ? t('✓ {name} ora compare come {alias}.', { name, alias }) : t('✓ {name} compare con il suo nickname.', { name });
  });
  // Prima quelli da controllare
  const ordered = [...mates.filter((mate) => !isConfirmed(mate)), ...mates.filter(isConfirmed)];
  const row = (mate) => el('div', { class: 'mate-row' },
    isConfirmed(mate) ? confirmedName(mate, confirm) : uncheckedName(mate, confirm, correct),
    aliasForm(mate.name, aliases[mate.name], saveAlias),
    accountForm(mate.name, accounts[mate.name], find));
  const unchecked = mates.length - mates.filter(isConfirmed).length;
  const column = (text, explanation) => explained('span', text, explanation);

  return card(t('I tuoi teammates'),
    t('Uno per riga: chi ha almeno {n} partite con te. Passa sulla "i" di ogni colonna per sapere a cosa serve.', { n: FREQUENT_MATCHES }),
    result,
    mates.length ? el('div', { class: 'mates' },
      el('div', { class: 'mate-row mate-head' },
        column(unchecked ? t('Nickname ({n} da controllare)', { n: unchecked }) : t('✓ Nickname controllati'),
          t('Il nome letto dagli screenshot. Nel font del gioco I, l e 1 sono uguali: controlla che sia scritto bene e premi "È giusto", oppure correggilo. Vale per tutte le partite, anche future.')),
        column(t('Partite'), t('Le partite giocate insieme a te.')), el('span', {}),
        column(t('Soprannome'), t('Il nome da mostrare al posto del nickname in tutte le statistiche e nella pagina per gli amici. Per toglierlo, svuota la casella e salva.')),
        column(t('Account EA'), t('Serve per i suoi danni, che arrivano dai totali ufficiali del suo account: solo nelle partite giocate con il programma aperto. Se non viene trovato, scrivi il nome del suo account EA e premi Cerca.')),
        el('span', {})),
      ordered.map(row)) : null,
    el('p', { class: 'note' }, mates.length ? t('Per correggere chi ha giocato con te meno spesso, apri la partita dalla scheda Partite.')
      : t('Compaiono i teammates con almeno {n} partite insieme.', { n: FREQUENT_MATCHES })),
    renameHistory(Object.entries(renames).filter(([old, corrected]) => old !== corrected)));
}

const played = ({ matches }) => el('span', { class: 'note' }, String(matches));

// Le tre celle del nickname: nome (modificabile se da controllare), partite, pulsante
function uncheckedName(mate, confirm, correct) {
  const input = el('input', { value: mate.name, 'aria-label': t('Nickname giusto di {name}', { name: mate.name }) });
  const button = el('button', { class: 'primary' }, t('✓ È giusto'));
  input.addEventListener('input', () => {
    button.textContent = input.value.trim() === mate.name ? t('✓ È giusto') : t('Correggi');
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
    el('button', { type: 'button', onclick: () => confirm(mate.name, false) }, t('Ricontrolla')));
}

// La cella del soprannome
function aliasForm(name, alias, save) {
  const input = el('input', { value: alias ?? '', placeholder: t('Soprannome'), 'aria-label': t('Soprannome di {name}', { name }) });
  return el('form', { onsubmit: (event) => { event.preventDefault(); save(name, input.value.trim()); } },
    el('div', { class: 'field' }, input, el('button', {}, t('Salva'))));
}

// Le due celle dell'account EA: lo stato della ricerca e una casella per scrivere quello giusto
function accountForm(name, account, find) {
  let status = el('span', { class: 'note' }, t('Da cercare'));
  if (account?.user_id) status = el('span', { class: 'ok' }, t('✓ Trovato'));
  else if (account) {
    status = el('span', { class: 'badge', tabindex: '0' }, t('⚠ Non trovato'));
    attachTooltip(status, null, [t('Scrivi il nome del suo account EA e premi Cerca. Il nome che si vede nel gioco può essere diverso, o appartenere a un’altra persona: chiedigli quello del suo account EA (è nell’app EA, anche per chi gioca da Steam, o su ea.com).')]);
  }
  const input = el('input', { value: account?.ea_id ?? '', placeholder: name, 'aria-label': t('Account EA di {name}', { name }) });
  return el('form', { onsubmit: (event) => { event.preventDefault(); find(name, input.value.trim()); } },
    status, el('div', { class: 'field' }, input, el('button', {}, t('Cerca'))));
}

function renameHistory(entries) {
  if (!entries.length) return null;
  return el('details', {}, el('summary', {}, t('Correzioni salvate ({n})', { n: entries.length })),
    el('ul', {}, entries.map(([old, corrected]) => el('li', {}, `${old} → ${corrected}`))));
}
