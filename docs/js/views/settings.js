import { send, sheetCsvUrl, sheetUrl, waitForRestart } from '../data.js';
import { card, el, externalLink } from '../dom.js';
import { backupNotice, restoreFromSheet, sheetGuide } from './sheet.js';

const FRIENDS_PAGE = 'https://erthie-erthie.github.io/Battlefield-Stats/';

// Si salva solo l'ID, ma nella pagina si mostra sempre il link completo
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
    card('Screenshot', 'Vengono lette anche le sottocartelle.', screenshotGuide(config), el('div', { class: 'form' },
      el('label', {}, 'Cartella', el('div', { class: 'row' }, folder,
        el('button', { type: 'button', onclick: choose }, 'Sfoglia…'))),
      el('label', {}, 'Il tuo nickname nel gioco', input('nickname')))),
    card('Foglio Google', null, backupNotice(config), sheetGuide(config), el('div', { class: 'form' },
      el('label', {}, 'Link del foglio', el('div', { class: 'row' },
        input('sheet_id', { value: config.sheet_id ? sheetUrl(config.sheet_id) : '' }),
        config.sheet_id ? externalLink(sheetUrl(config.sheet_id), 'Apri il foglio') : null)),
      el('label', {}, 'Indirizzo dello script (finisce con /exec)',
        input('sheet_script_url', { type: 'url', placeholder: 'https://script.google.com/macros/s/…/exec' }))),
      restoreFromSheet(config, refresh)),
    card('Statistiche ufficiali', 'Facoltative: servono a registrare le tue partite senza screenshot, di ogni modalità, '
      + 'e a confrontare gli screenshot con i totali del gioco. Il programma li legge ogni 5 minuti finché questa pagina resta aperta.',
      officialGuide(), el('div', { class: 'form' },
        el('label', {}, 'Nome del tuo account EA (EA ID)', el('div', { class: 'row' }, eaId,
          el('button', { type: 'button', onclick: findUser }, 'Trova il numero'))),
        el('label', {}, 'Numero utente EA', userId),
        eaMessage,
        el('label', {}, 'Numero del profilo tracker.gg (solo per avere il link nella scheda Dati ufficiali)',
          input('persona_id', { inputmode: 'numeric' })))),
    card('Pagina per gli amici', 'Sola lettura: mostra i dati del foglio Google anche quando questo PC è spento.',
      friendsLink(config)),
    version ? card('Versione del programma', null, ...versionInfo(version).map((text) => el('p', {}, text)),
      version.development ? null : updateButton(version)) : null,
    el('div', { class: 'actions' }, el('button', { class: 'primary' }, 'Salva e aggiorna'), message));
}

function versionInfo({ installed, development, problem }) {
  if (development) return ['Su questo PC il programma viene modificato: gli aggiornamenti da GitHub sono disattivati.'];
  const published = new Date(installed.date).toLocaleString('it-IT', { dateStyle: 'short', timeStyle: 'short' });
  return [
    installed.sha ? `Versione del ${published}: ${installed.message}` : 'Nessun aggiornamento ancora installato.',
    problem ? `⚠ Ultimo controllo non riuscito: ${problem}` : 'Gli aggiornamenti vengono installati a ogni avvio, oppure subito con il pulsante.',
  ];
}

function updateButton({ started }) {
  const result = el('span', { role: 'status' });
  const update = async ({ target: button }) => {
    button.disabled = true;
    result.textContent = 'Controllo se c’è una versione nuova…';
    try {
      if ((await send('update')).installed) {
        result.textContent = 'Versione nuova installata, riavvio del programma…';
        await waitForRestart(started);
        location.reload();
        return;
      }
      result.textContent = '✓ Hai già l’ultima versione.';
    } catch (problem) {
      result.textContent = `⚠ ${problem.message}`;
    }
    button.disabled = false;
  };
  return el('div', { class: 'restore' }, el('div', { class: 'row' },
    el('button', { type: 'button', onclick: update }, 'Aggiorna all’ultima versione'), result));
}

function screenshotGuide({ screenshots_dir: folder }) {
  const section = (title, ...items) => [el('h3', {}, title), el('ul', {}, items.map((item) => el('li', {}, item)))];
  return el('details', { class: 'guide', open: !folder },
    el('summary', {}, 'Quali screenshot servono e quali dati se ne ricavano'),
    section('Quale screenshot fare',
      'Uno per partita, Quad o Duo, nella schermata "Your squad" che compare alla fine.',
      'Aspetta che i numeri smettano di salire: le kill e i danni di squadra compaiono per ultimi. '
        + 'Se scatti troppo presto mancano o sono sbagliati, e la partita finisce in Controlli.',
      'Il gioco deve essere in inglese, con lo schermo in 16:9 o 21:9 e l’immagine intera, non ritagliata.',
      'Vanno bene i file PNG, JPG e BMP. Anche lo screenshot di un compagno: se la partita c’è già, completa solo i dati mancanti.'),
    section('Dati letti da ogni screenshot',
      'Della partita: modalità, mappa, durata, posizione finale, kill e danni di squadra.',
      'Di ogni giocatore della squadra: nickname, livello, punteggio, kill, morti, assist e specialità con il suo valore.',
      'Data e ora non sono nell’immagine: si ricavano dal nome del file, per esempio "3 - 2026-12-13 - 16h.png", '
        + 'oppure dalla data di modifica.'),
    section('Cosa mancherebbe usando solo gametools.network',
      'I compagni: non dice con chi hai giocato né cosa hanno fatto. Senza screenshot la scheda Teammates sarebbe vuota.',
      'La mappa, la durata, i danni e le kill di squadra, il livello e la specialità assegnata a fine partita.',
      'La posizione esatta: si sa solo se hai vinto o se sei arrivato fra i primi 2, 3, 5 o 10.',
      'Le partite giocate a programma chiuso: il servizio dà solo i totali, quindi quelle finite fra due letture restano sommate.'),
    section('Partite senza screenshot',
      'Con il numero utente EA compilato, il programma legge i totali ogni 5 minuti e registra da solo le tue partite di ogni modalità: '
        + 'risultato, kill, morti, assist e punteggio. Per separarle, lascia aperta questa pagina mentre giochi, anche in secondo piano.',
      'Le Quad e le Duo contano sempre nelle tue statistiche. Le altre modalità solo con la spunta "Conta anche le altre modalità".',
      'Quando importi lo screenshot di una partita già registrata, vale lo screenshot e la partita non viene contata due volte.',
      'Le partite Portal non si possono registrare: il servizio non dice quante ne hai giocate.'));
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

// Il link si mostra solo se funziona davvero: pagina online e foglio leggibile da chiunque abbia il link
function friendsLink({ sheet_id: sheet }) {
  const holder = el('p', { class: 'note', role: 'status' }, 'Controllo in corso…');
  const isReachable = (url) => fetch(url, { cache: 'no-store' }).then(({ ok }) => ok, () => false);
  const check = async () => {
    if (!sheet) return ['Scrivi prima il link del foglio Google qui sopra e salva.'];
    const [page, data] = await Promise.all([isReachable(FRIENDS_PAGE), isReachable(sheetCsvUrl(sheet))]);
    if (!page) return ['⚠ La pagina non è ancora online (GitHub Pages non è attivo) oppure manca la connessione.'];
    if (!data) return ['⚠ Il foglio Google non è visibile agli altri: aprilo, premi Condividi e scegli "Chiunque abbia il link".'];
    const link = `${FRIENDS_PAGE}?sheet=${encodeURIComponent(sheet)}`;
    const copy = async ({ target: button }) => {
      await navigator.clipboard.writeText(link);
      button.textContent = '✓ Link copiato';
    };
    return [el('span', { class: 'row' }, externalLink(link, 'Apri la pagina per gli amici'),
      el('button', { type: 'button', onclick: copy }, 'Copia il link'))];
  };
  check().then((content) => holder.replaceChildren(...content));
  return holder;
}
