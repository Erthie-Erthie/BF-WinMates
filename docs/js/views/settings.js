import { send, sheetScript } from '../data.js';
import { card, el } from '../dom.js';

const sheetIdFrom = (text) => text.match(/\/d\/([\w-]+)/)?.[1] ?? text.trim();

export function settings({ config, version, refresh }) {
  const input = (name, attributes = {}) => el('input', { name, value: config[name] ?? '', ...attributes });
  const folder = input('screenshots_dir');
  const message = el('span', { role: 'status', class: 'note' });

  const eaId = el('input', { value: config.nickname });      // serve solo per la ricerca: non si salva
  const userId = input('nucleus_id', { inputmode: 'numeric' });
  const eaMessage = el('p', { role: 'status', class: 'note' });

  const guard = (action, output = message) => async (event) => {
    event.preventDefault();
    output.textContent = '';
    try {
      await action(event);
    } catch (problem) {
      output.textContent = problem.message;
    }
  };
  const findUser = guard(async () => {
    eaMessage.textContent = 'Ricerca sul sito EA…';
    userId.value = (await send('find-ea-user', { ea_id: eaId.value })).user_id;
    eaMessage.textContent = 'Trovato. Premi "Salva e aggiorna" in fondo alla pagina.';
  }, eaMessage);
  const choose = guard(async () => {
    const chosen = await send('choose-folder');
    if (chosen.folder) folder.value = chosen.folder;
  });
  const save = guard(async (event) => {
    const values = Object.fromEntries(new FormData(event.target));
    values.sheet_id = sheetIdFrom(values.sheet_id);
    await send('config', values);
    await refresh();
  });

  return el('form', { class: 'stack', onsubmit: save },
    card('Screenshot', 'Vengono lette anche le sottocartelle.', el('div', { class: 'form' },
      el('label', {}, 'Cartella', el('div', { class: 'row' }, folder,
        el('button', { type: 'button', onclick: choose }, 'Sfoglia…'))),
      el('label', {}, 'Il tuo nickname nel gioco', input('nickname')))),
    card('Foglio Google', null, backupNotice(config), sheetGuide(config, message), el('div', { class: 'form' },
      el('label', {}, 'Link del foglio', input('sheet_id')),
      el('label', {}, 'Indirizzo dello script (finisce con /exec)',
        input('sheet_script_url', { type: 'url', placeholder: 'https://script.google.com/macros/s/…/exec' }))),
      restoreFromSheet(config, refresh)),
    card('Statistiche ufficiali', 'Facoltative: servono a confrontare gli screenshot con i totali registrati dal gioco.',
      officialGuide(), el('div', { class: 'form' },
        el('label', {}, 'Nome del tuo account EA (EA ID)', el('div', { class: 'row' }, eaId,
          el('button', { type: 'button', onclick: findUser }, 'Trova il numero'))),
        el('label', {}, 'Numero utente EA', userId),
        eaMessage,
        el('label', {}, 'Numero del profilo tracker.gg (solo per avere il link nella scheda Dati ufficiali)',
          input('persona_id', { inputmode: 'numeric' })))),
    card('Pagina per gli amici', 'Sola lettura: mostra i dati del foglio Google anche quando questo PC è spento.',
      el('div', { class: 'form' },
        el('label', {}, 'Indirizzo della pagina pubblica', input('friends_page_url', { type: 'url' })),
        friendsLink(config))),
    version ? card('Versione del programma', null, ...versionInfo(version).map((text) => el('p', {}, text))) : null,
    el('div', { class: 'actions' }, el('button', { class: 'primary' }, 'Salva e aggiorna'), message));
}

function versionInfo({ installed, development, problem }) {
  if (development) return ['Su questo PC il programma viene modificato: gli aggiornamenti da GitHub sono disattivati.'];
  const published = new Date(installed.date).toLocaleString('it-IT', { dateStyle: 'short', timeStyle: 'short' });
  return [
    installed.sha ? `Versione del ${published}: ${installed.message}` : 'Nessun aggiornamento ancora installato.',
    problem ? `⚠ Ultimo controllo non riuscito: ${problem}` : 'Gli aggiornamenti arrivano da GitHub a ogni avvio.',
  ];
}

function backupNotice({ sheet_script_url: connected }) {
  return el('div', { class: `message ${connected ? 'info' : 'warning'}` },
    el('strong', {}, 'Il foglio Google è la copia di backup online delle tue partite.'),
    el('p', {}, connected
      ? 'A ogni aggiornamento le partite vengono copiate nel foglio. Se cambi PC o perdi i dati, puoi recuperarle da lì.'
      : '⚠ Non è ancora collegato: le partite sono salvate solo su questo PC. Se il PC si rompe o lo cambi, le perdi.'));
}

// Dopo il ripristino la pagina si ridisegna: l’esito va ricordato per poterlo mostrare
let lastRestore = '';

function restoreFromSheet({ sheet_script_url: connected }, refresh) {
  const result = el('span', { role: 'status' }, lastRestore);
  const restore = async ({ target: button }) => {
    button.disabled = true;
    result.textContent = 'Ripristino in corso…';
    try {
      const { restored } = await send('restore');
      lastRestore = restored
        ? `✓ ${restored} ${restored === 1 ? 'partita recuperata' : 'partite recuperate'} dal foglio.`
        : '✓ Nessuna partita da recuperare: quelle del foglio sono già su questo PC.';
      await refresh();
    } catch (problem) {
      result.textContent = `⚠ ${problem.message}`;
      button.disabled = false;
    }
  };
  return el('div', { class: 'restore' },
    el('div', { class: 'row' },
      el('button', { type: 'button', disabled: !connected, onclick: restore }, 'Ripristina le partite dal foglio'), result),
    el('p', { class: 'note' }, connected
      ? 'Aggiunge le partite che sono nel foglio ma non su questo PC. Non cancella nulla.'
      : 'Disponibile dopo aver collegato il foglio. Su un PC nuovo ripeti la procedura qui sopra con lo stesso foglio, '
        + 'salva e poi premi questo pulsante.'));
}

function sheetGuide(config, message) {
  const copy = async () => {
    await navigator.clipboard.writeText(await sheetScript());
    message.textContent = 'Script copiato.';
  };
  return el('details', { open: !config.sheet_script_url },
    el('summary', {}, 'Come collegarlo (una volta sola)'),
    el('ol', {},
      el('li', {}, 'Premi ', el('button', { type: 'button', onclick: copy }, 'Copia lo script')),
      el('li', {}, 'Nel foglio Google apri Estensioni > Apps Script, cancella quello che c’è e incolla.'),
      el('li', {}, 'Salva, poi Esegui il deployment > Nuovo deployment > tipo "App web".'),
      el('li', {}, 'Imposta "Esegui come: me" e "Chi può accedere: Chiunque", poi conferma e autorizza. Google avvisa che l’app non è verificata: è lo script appena incollato. '
        + 'Controlla che lo sviluppatore indicato sia il tuo account, poi premi Avanzate > Vai a…'),
      el('li', {}, 'Copia l’indirizzo dell’app web, incollalo qui sotto e salva.')));
}

function officialGuide() {
  return el('details', {},
    el('summary', {}, 'Cosa sono e dove si trovano'),
    el('ol', {},
      el('li', {}, 'L’EA ID è il nome pubblico del tuo account EA. Di solito è il nickname che hai nel gioco; '
        + 'puoi controllarlo nelle impostazioni dell’account, su ', externalLink('https://myaccount.ea.com/', 'myaccount.ea.com'), '.'),
      el('li', {}, 'Se giochi da Steam la procedura è la stessa: Battlefield 6 richiede comunque un account EA collegato. '
        + 'Scrivi il nome dell’account EA, non quello di Steam.'),
      el('li', {}, 'Il numero utente EA identifica il tuo account. Premi "Trova il numero" e viene compilato da solo.'),
      el('li', {}, 'Se la ricerca non riesce, apri nel browser ea.com/games/battlefield/battlefield-6/player-stats/ seguito '
        + 'dal tuo EA ID, premi Ctrl+U, cerca "userId" con Ctrl+F e copia il numero che segue.'),
      el('li', {}, 'Il numero di tracker.gg si trova nel link del tuo profilo: tracker.gg/bf6/profile/NUMERO/overview.')));
}

const externalLink = (href, text) => el('a', { href, target: '_blank', rel: 'noopener' }, text);

function friendsLink({ friends_page_url: page, sheet_id: sheet }) {
  if (!page || !sheet) return el('p', { class: 'note' }, 'Il link da condividere comparirà qui.');
  const link = `${page}?sheet=${encodeURIComponent(sheet)}`;
  return el('p', {}, 'Link da condividere: ', externalLink(link, link));
}
