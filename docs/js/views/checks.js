// Possibili errori: partite incomplete, file non riconosciuti, nickname letti male, RP ranked da rimettere a posto.
import { send } from '../data.js';
import { attachTooltip, card, el, explained } from '../dom.js';
import * as format from '../format.js';
import { t, translated } from '../i18n.js';
import { FREQUENT_MATCHES, frequentTeammates, isRanked } from '../stats.js';
import { icon } from '../tiles.js';
import { editMatch } from './matches.js';
import { rankedSeason, readingsCard } from './ranked.js';

export function checks({
  allMatches, issues, rejected, retakes = [], renames, aliases, accounts = {}, config, columns, refresh,
  ranked_points: readings = [],
}) {
  const wrong = allMatches.filter((match) => issues[match.id]).reverse();
  // Gli RP letti nel gioco servono solo a chi gioca le ranked
  const ranked = rankedSeason(allMatches, config.nickname, readings);
  const playsRanked = ranked && (ranked.readings.length || allMatches.some(isRanked));
  // Sopra gli screenshot uniti per il tempo, se ce ne sono; poi i due elenchi affiancati, ognuno scorre da solo;
  // sotto teammates e RP
  return el('div', { class: 'stack checks fill' },
    retakes.length ? retakesCard(retakes, allMatches, refresh) : null,
    el('div', { class: 'pair' },
    card(t('Partite da controllare'),
      t('Valori mancanti e totali che non tornano. Se i dati sono giusti così, puoi confermarli.'),
      wrong.length
        ? el('div', { class: 'list' }, wrong.map((match) => el('div', { class: 'issue' },
          el('div', { class: 'grow' },
            el('strong', {}, `⚠ ${match.file}`),
            el('span', { class: 'note' }, ` ${match.mode ?? ''}, ${format.date(match.date)}`),
            el('ul', {}, issues[match.id].map(({ message }) => el('li', {}, translated(message))))),
          folderButton(match.id),
          el('button', { onclick: () => editMatch(match, { issues, columns, refresh }) }, t('Controlla')))))
        : el('p', {}, t('✓ Tutte le partite sono complete.'))),
    card(t('File non usati'), t('Immagini nella cartella che non vengono usate: non sembrano la schermata "Your squad", oppure sono di partite in cui non c’eri.'),
      rejected.length
        ? el('div', { class: 'list' }, rejected.map(({ file, error }) => el('div', { class: 'issue' },
          el('div', { class: 'grow' }, file, el('div', { class: 'note' }, translated(error))), folderButton(file))))
        : el('p', {}, t('✓ Nessuno.')),
      deleteUnused(rejected.length, refresh))),
    teammatesCard({ config, allMatches, renames, aliases, accounts, refresh }),
    playsRanked ? readingsCard(ranked, refresh) : null);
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

// Screenshot uniti alla partita di un altro fatto meno di un minuto prima. "Separa" chiede conferma come il Cestino
function retakesCard(retakes, allMatches, refresh) {
  const { result, run } = actionRunner('retakes', refresh);
  const accept = (path) => run(async () => {
    await send('retake/accept', { path });
    return t('✓ Unione confermata.');
  });
  const split = (path) => run(async () => {
    await send('retake/split', { path });
    return t('✓ Separato: lo screenshot ora è una partita a sé.');
  });
  const splitButton = (path) => {
    const button = el('button', { type: 'button' }, t('Separa'));
    button.addEventListener('click', () => {
      if (!button.classList.contains('primary')) {
        button.classList.add('primary');
        button.textContent = t('Conferma: separa');
        return;
      }
      button.disabled = true;
      split(path).then(() => { button.disabled = false; });
    });
    return button;
  };
  const row = ({ path, file, match_id: id }) => {
    const match = allMatches.find((other) => other.id === id);
    return el('div', { class: 'issue' },
      el('div', { class: 'grow' },
        el('strong', {}, `⚠ ${file}`),
        el('div', { class: 'note' }, match
          ? t('Unito a {file} ({mode}, {date} {time})', { file: match.file ?? '', mode: match.mode ?? '', date: format.date(match.date), time: match.time ?? '' })
          : t('Unito a un’altra partita'))),
      match ? folderButton(id) : null,
      el('button', { type: 'button', onclick: () => accept(path) }, t('✓ Va bene')),
      splitButton(path));
  };
  return card(t('Screenshot uniti a un’altra partita'),
    t('Fatti meno di un minuto dopo un altro, con la stessa modalità e gli stessi dati fissi: sono stati considerati la stessa partita e uniti, tenendo la lettura migliore. Se erano due partite diverse, premi Separa: la partita torna com’era e lo screenshot diventa una partita a sé.'),
    result,
    el('div', { class: 'list' }, retakes.map(row)));
}

// Nel Cestino, non eliminati per sempre: si possono recuperare. Il primo clic chiede conferma, il secondo esegue
function deleteUnused(count, refresh) {
  const { result, run } = actionRunner('unused', refresh);
  const button = el('button', { type: 'button' }, t('Sposta tutti nel Cestino'));
  button.addEventListener('click', () => {
    if (!button.classList.contains('primary')) {
      button.classList.add('primary');
      button.textContent = count === 1 ? t('Conferma: sposta 1 file nel Cestino') : t('Conferma: sposta {n} file nel Cestino', { n: count });
      return;
    }
    button.disabled = true;
    run(async () => {
      const { deleted } = await send('delete-unused-files');
      return deleted === 1 ? t('✓ 1 file spostato nel Cestino.') : t('✓ {n} file spostati nel Cestino.', { n: deleted });
    }).then(() => { button.disabled = false; });
  });
  return el('div', { class: 'actions unused' }, count ? button : null, result);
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
  const isTracked = (name) => accounts[name]?.tracked ?? true;
  const find = (name, eaId) => run(async () => {
    await send('nickname/account', { name, ea_id: eaId });
    const account = eaId || name;
    return isTracked(name) ? t('✓ Trovato l’account EA {account}: da ora si registrano anche i danni di {name}.', { account, name })
      : t('✓ Trovato l’account EA {account}.', { account });
  });
  const track = (name, tracked) => run(async () => {
    await send('nickname/track', { name, tracked });
    return tracked ? t('✓ Da ora si leggono i totali ufficiali di {name}.', { name })
      : t('I totali ufficiali di {name} non vengono più letti. Le partite e i danni già registrati restano.', { name });
  });
  const saveAlias = (name, alias) => run(async () => {
    await send('nickname/alias', { name, alias });
    return alias ? t('✓ {name} ora compare come {alias}.', { name, alias }) : t('✓ {name} compare con il suo nickname.', { name });
  });
  // Prima quelli da controllare
  const ordered = [...mates.filter((mate) => !isConfirmed(mate)), ...mates.filter(isConfirmed)];
  // Le colonne sono in quattro gruppi separati da una linea: nickname, partite, soprannome, account EA.
  // L'account serve solo per i danni: senza i danni dei teammates (Impostazioni) l'ultimo gruppo non c'è.
  const withAccounts = Boolean(config.teammate_damage);
  const row = (mate) => el('div', { class: 'mate-row' },
    isConfirmed(mate) ? confirmedName(mate, confirm) : uncheckedName(mate, confirm, correct),
    played(mate),
    aliasForm(mate.name, aliases[mate.name], saveAlias),
    withAccounts ? [trackBox(mate.name, isTracked(mate.name), track),
      accountForm(mate.name, accounts[mate.name], isTracked(mate.name), find)] : null);
  const unchecked = mates.length - mates.filter(isConfirmed).length;
  const column = (text, explanation, className) => explained('span', text, explanation, className);

  return card(t('I tuoi teammates'),
    t('Uno per riga: chi ha almeno {n} partite con te. Passa sulla "i" di ogni colonna per sapere a cosa serve.', { n: FREQUENT_MATCHES }),
    result,
    mates.length ? el('div', { class: withAccounts ? 'mates' : 'mates without-accounts' },
      el('div', { class: 'mate-row mate-head' },
        column(unchecked ? t('Nickname ({n} da controllare)', { n: unchecked }) : t('✓ Nickname controllati'),
          t('Il nome letto dagli screenshot. Nel font del gioco I, l e 1 sono uguali: controlla che sia scritto bene e premi "È giusto", oppure correggilo. Vale per tutte le partite, anche future.'), 'span-2'),
        column(t('Partite'), t('Le partite giocate insieme a te.'), 'group'),
        column(t('Soprannome'), t('Il nome da mostrare al posto del nickname in tutte le statistiche e nella pagina per gli amici. Per toglierlo, svuota la casella e salva.'), 'group'),
        withAccounts ? [
          column(t('Segui'), t('Con la spunta, mentre il programma è aperto, i totali ufficiali del suo account EA vengono letti ogni 5 minuti da gametools.network: da questi si ricavano i suoi danni in ogni partita. Toglila ai giocatori con cui non giochi più, per evitare richieste inutili: le partite e i danni già registrati restano. Chi raggiunge {n} partite con te è seguito automaticamente.', { n: FREQUENT_MATCHES }), 'group'),
          column(t('Account EA'), t('Serve per i suoi danni, che arrivano dai totali ufficiali del suo account: solo nelle partite giocate con il programma aperto. Se non viene trovato, scrivi il nome del suo account EA e premi Cerca.'), 'span-2'),
        ] : null),
      ordered.map(row)) : null,
    el('p', { class: 'note' }, mates.length ? t('Per correggere chi ha giocato con te meno spesso, apri la partita dalla scheda Partite.')
      : t('Compaiono i teammates con almeno {n} partite insieme.', { n: FREQUENT_MATCHES })),
    renameHistory(Object.entries(renames).filter(([old, corrected]) => old !== corrected)));
}

const played = ({ matches }) => el('span', { class: 'note group' }, String(matches));

// Le due celle del nickname: nome (modificabile se da controllare) e pulsante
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
  }, input, button);
}

function confirmedName(mate, confirm) {
  return el('div', { class: 'cells' }, el('strong', { class: 'ok' }, `✓ ${mate.name}`),
    el('button', { type: 'button', onclick: () => confirm(mate.name, false) }, t('Ricontrolla')));
}

// La cella del soprannome
function aliasForm(name, alias, save) {
  const input = el('input', { value: alias ?? '', placeholder: t('Soprannome'), 'aria-label': t('Soprannome di {name}', { name }) });
  return el('form', { onsubmit: (event) => { event.preventDefault(); save(name, input.value.trim()); } },
    el('div', { class: 'field group' }, input, el('button', {}, t('Salva'))));
}

// La spunta che decide se leggere i suoi totali ufficiali
function trackBox(name, tracked, track) {
  return el('label', { class: 'group' }, el('input', {
    type: 'checkbox', checked: tracked, 'aria-label': t('Segui {name} su gametools.network', { name }),
    onchange: ({ target }) => track(name, target.checked),
  }));
}

// Le due celle dell'account EA: lo stato della ricerca e una casella per scrivere quello giusto
function accountForm(name, account, tracked, find) {
  let status = el('span', { class: 'note' }, t('Da cercare'));
  if (account?.user_id) status = el('span', { class: 'ok' }, t('✓ Trovato'));
  else if (account?.checked_at) {      // senza, c’è solo la scelta di seguirlo o no
    status = el('span', { class: 'badge', tabindex: '0' }, t('⚠ Non trovato'));
    attachTooltip(status, null, [t('Scrivi il nome del suo account EA e premi Cerca. Il nome che si vede nel gioco può essere diverso, o appartenere a un’altra persona: chiedigli quello del suo account EA (è nell’app EA, anche per chi gioca da Steam, o su ea.com).')]);
  }
  const input = el('input', { value: account?.ea_id ?? '', placeholder: name, 'aria-label': t('Account EA di {name}', { name }) });
  const field = el('div', { class: 'field' }, input, el('button', {}, t('Cerca')));
  // Chi non è seguito resta modificabile, ma in secondo piano
  if (!tracked) [status, field].forEach((cell) => cell.classList.add('off'));
  return el('form', { onsubmit: (event) => { event.preventDefault(); find(name, input.value.trim()); } }, status, field);
}

function renameHistory(entries) {
  if (!entries.length) return null;
  return el('details', {}, el('summary', {}, t('Correzioni salvate ({n})', { n: entries.length })),
    el('ul', {}, entries.map(([old, corrected]) => el('li', {}, `${old} → ${corrected}`))));
}
