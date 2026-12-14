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
    card('Screenshot', 'Vengono lette anche le sottocartelle.', el('div', { class: 'form' },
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
    card('Statistiche ufficiali', 'Facoltative: servono a confrontare gli screenshot con i totali registrati dal gioco.',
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
