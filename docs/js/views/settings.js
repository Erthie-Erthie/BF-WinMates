import { send, sheetCsvUrl, sheetUrl, waitForRestart } from '../data.js';
import { card, el, externalLink } from '../dom.js';
import { locale, t, tParts, translated } from '../i18n.js';
import { captureCard, postMatchCard } from './capture.js';
import { backupNotice, restoreFromSheet, sheetGuide } from './sheet.js';

// La sezione aperta, Setup o Opzioni, resta la stessa quando la pagina si ridisegna
let shownSection = 'setup';

const FRIENDS_PAGE = 'https://erthie-erthie.github.io/BF-WinMates/';

// Si salva solo l'ID, ma nella pagina si mostra sempre il link completo
const sheetIdFrom = (text) => text.match(/\/d\/([\w-]+)/)?.[1] ?? text.trim();

// "1,4 GB": l'unità più grande in cui il numero resta almeno 1
function size(bytes) {
  const units = [['gigabyte', 1e9], ['megabyte', 1e6], ['kilobyte', 1e3]];
  const [unit, factor] = units.find(([, value]) => bytes >= value) ?? units.at(-1);
  return new Intl.NumberFormat(locale, { style: 'unit', unit, maximumFractionDigits: 1 }).format(bytes / factor);
}

function folderUsage(usage) {
  if (!usage) return null;
  return el('p', { class: 'note' }, usage.screenshots === 1
    ? t('1 screenshot, {size} in tutto', { size: size(usage.bytes) })
    : t('{n} screenshot, {size} in tutto', { n: usage.screenshots, size: size(usage.bytes) }));
}

// Compare in ogni schermata finché manca la cartella o il nickname: senza, nessuno screenshot diventa una partita
export function setupNotice({ screenshots_dir: folder, nickname }, inSettings) {
  if (folder && nickname) return null;
  return el('div', { class: 'message warning', role: 'alert' },
    el('strong', {}, t('⚠ Il programma non può creare le statistiche')),
    el('p', {}, t('Per usare gli screenshot servono la cartella in cui sono salvati e il tuo nickname nel gioco, con cui il programma ti riconosce fra i giocatori.')),
    el('ul', {},
      folder ? null : el('li', {}, t('Manca la cartella degli screenshot.')),
      nickname ? null : el('li', {}, t('Manca il tuo nickname nel gioco.'))),
    inSettings ? null : el('p', {}, el('a', { href: '#impostazioni' }, t('Completa le impostazioni'))));
}

export function settings({ config, version, capture, folder: usage, refresh }) {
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
      output.textContent = translated(problem.message);
    }
  };
  const findUser = guard(async () => {
    eaMessage.textContent = t('Ricerca sul sito EA…');
    userId.value = (await send('find-ea-user', { ea_id: eaId.value })).user_id;
    eaMessage.textContent = t('Trovato. Premi "Salva e aggiorna" in fondo alla pagina.');
  }, eaMessage);
  const choose = guard(async () => {
    const chosen = await send('choose-folder');
    if (chosen.folder) {
      folder.value = chosen.folder;
      folder.dispatchEvent(new Event('input'));     // aggiorna l'esempio degli screenshot
    }
  });
  const save = guard(async (event) => {
    const values = Object.fromEntries(new FormData(event.target));
    values.sheet_id = sheetIdFrom(values.sheet_id);
    // Le spunte tolte non sono nel modulo
    ['capture_enabled', 'post_match', 'teammate_damage', 'tray_icon']
      .forEach((name) => { values[name] = event.target.elements[name].checked; });
    await send('config', values);
    await refresh();
  });

  const setup = [
    el('p', { class: 'legend parts' },
      el('span', { class: 'required' }, el('i'), t('Necessario: senza questi dati il programma non può creare le statistiche')),
      el('span', { class: 'optional' }, el('i'), t('Facoltativo: il programma funziona anche senza'))),
    part(true, card(t('Screenshot'), t('Vengono lette anche le sottocartelle.'), screenshotGuide(config), el('div', { class: 'form' },
      el('label', {}, t('Il tuo nickname nel gioco'), input('nickname')),
      el('label', {}, t('Cartella'), el('div', { class: 'row' }, folder,
        el('button', { type: 'button', onclick: choose }, t('Sfoglia…')),
        config.screenshots_dir ? openFolderLink() : null), folderUsage(usage))),
      el('p', { class: 'note' }, t('I nickname scritti con caratteri non latini vengono letti solo se la lingua corrispondente è installata in Windows (Impostazioni > Data/ora e lingua > Lingua). In caso contrario il nickname non viene riconosciuto: il giocatore resta senza nome e i suoi dati non vengono attribuiti a nessuno finché non lo inserisci a mano nella partita.')))),
    part(false, captureCard(config, capture, folder)),
    part(false, card(t('Foglio Google'), null, backupNotice(config), sheetGuide(config), el('div', { class: 'form' },
      el('label', {}, t('Link del foglio'), el('div', { class: 'row' },
        input('sheet_id', { value: config.sheet_id ? sheetUrl(config.sheet_id) : '' }),
        config.sheet_id ? externalLink(sheetUrl(config.sheet_id), t('Apri il foglio')) : null)),
      el('label', {}, t('Indirizzo dello script (finisce con /exec)'),
        input('sheet_script_url', { type: 'url', placeholder: 'https://script.google.com/macros/s/…/exec' }))),
      restoreFromSheet(config, refresh))),
    part(false, card(t('Statistiche ufficiali'), t('Mentre il programma è aperto, ogni 5 minuti legge i totali del tuo account: registra le partite senza screenshot, di ogni modalità, e confronta gli screenshot con i numeri ufficiali.'),
      officialGuide(), el('div', { class: 'form' },
        el('label', {}, t('Nome del tuo account EA (EA ID)'), el('div', { class: 'row' }, eaId,
          el('button', { type: 'button', onclick: findUser }, t('Trova il numero')))),
        el('label', {}, t('Numero utente EA'), userId),
        eaMessage))),
  ];
  const options = [
    postMatchCard(config),
    card(t('Danni dei teammates'), null, el('div', { class: 'form' }, teammateDamage(config))),
    card(t('Icona nell’area di notifica'), t('Il menu dell’icona (tasto destro) apre la pagina nel browser e la cartella degli screenshot, ricorda il tasto rapido per gli screenshot, se attivo, e chiude il programma.'),
      el('div', { class: 'form' },
        el('label', { class: 'check' },
          el('input', { type: 'checkbox', name: 'tray_icon', checked: Boolean(config.tray_icon) }), t('Mostra l’icona nell’area di notifica di Windows')),
        el('p', { class: 'note' }, t('Windows può collocarla fra le icone nascoste (freccia ^ sulla barra delle applicazioni): trascinala sulla barra per tenerla sempre in vista.')))),
    card(t('Pagina per gli amici'), t('Sola lettura: mostra i dati del foglio Google anche quando questo PC è spento.'),
      friendsLink(config)),
    ...(version ? [card(t('Versione del programma'), null, ...versionInfo(version).map((text) => el('p', {}, text)),
      version.development ? null : updateButton(version))] : []),
  ];
  // Un modulo solo: "Salva e aggiorna" vale per tutte e due le sezioni, anche per quella che non si vede
  const sections = { setup: el('div', { class: 'stack' }, setup), options: el('div', { class: 'stack' }, options) };
  const tabs = [['setup', t('Setup')], ['options', t('Opzioni')]].map(([key, label]) => el('button', {
    type: 'button', id: `settings-${key}`, onclick: () => show(key),
  }, label));
  function show(key) {
    shownSection = key;
    Object.entries(sections).forEach(([name, section]) => { section.hidden = name !== key; });
    tabs.forEach((tab) => tab.setAttribute('aria-pressed', String(tab.id === `settings-${key}`)));
  }
  show(shownSection);
  const form = el('form', { class: 'stack', onsubmit: save },
    el('div', {}, el('div', { class: 'segmented', role: 'group', 'aria-label': t('Impostazioni') }, tabs)),
    sections.setup, sections.options,
    el('div', { class: 'actions' }, el('button', { class: 'primary' }, t('Salva e aggiorna')), message));
  // Una casella non valida nella sezione nascosta bloccherebbe il salvataggio senza spiegazioni: la si mostra
  form.addEventListener('invalid', ({ target }) => show(sections.setup.contains(target) ? 'setup' : 'options'), true);
  return form;
}

// Le parti del Setup, con due colori: quelle necessarie e quelle facoltative
function part(required, section) {
  section.classList.add('part', required ? 'required' : 'optional');
  section.querySelector('h2').append(el('span', { class: 'tag' }, required ? t('Necessario') : t('Facoltativo')));
  return section;
}

// Come "Apri il foglio", ma la apre il programma in Esplora file: la cartella salvata, non quella scritta nella casella
function openFolderLink() {
  const open = async (event) => {
    event.preventDefault();
    try {
      await send('open-folder');
    } catch (problem) {
      link.textContent = `⚠ ${translated(problem.message)}`;
    }
  };
  const link = el('a', { href: '#', onclick: open }, t('Apri la cartella'));
  return link;
}

function versionInfo({ installed, development, problem }) {
  if (development) return [t('Su questo PC il programma viene modificato: gli aggiornamenti da GitHub sono disattivati.')];
  const published = new Date(installed.date).toLocaleString(locale, { dateStyle: 'short', timeStyle: 'short' });
  return [
    installed.version
      ? [t('Versione {version} del {date}.', { version: installed.version, date: published }), ' ', externalLink(installed.url, t('Novità'))]
      : t('Nessun aggiornamento ancora installato.'),
    problem ? t('⚠ Ultimo controllo non riuscito: {problem}', { problem: translated(problem) }) : t('Gli aggiornamenti vengono installati a ogni avvio, oppure subito con il pulsante.'),
  ];
}

function updateButton({ started }) {
  const result = el('span', { role: 'status' });
  const update = async ({ target: button }) => {
    button.disabled = true;
    result.textContent = t('Controllo se c’è una versione nuova…');
    try {
      if ((await send('update')).installed) {
        result.textContent = t('Versione nuova installata, riavvio del programma…');
        await waitForRestart(started);
        location.reload();
        return;
      }
      result.textContent = t('✓ Hai già l’ultima versione.');
    } catch (problem) {
      result.textContent = `⚠ ${translated(problem.message)}`;
    }
    button.disabled = false;
  };
  return el('div', { class: 'restore' }, el('div', { class: 'row' },
    el('button', { type: 'button', onclick: update }, t('Aggiorna all’ultima versione')), result));
}

function screenshotGuide({ screenshots_dir: folder }) {
  const section = (title, ...items) => [el('h3', {}, title), el('ul', {}, items.map((item) => el('li', {}, item)))];
  return el('details', { class: 'guide', open: !folder },
    el('summary', {}, t('Quali screenshot servono e quali dati se ne ricavano')),
    section(t('Quale screenshot fare'),
      t('Uno per partita, battle royale (Quad, Duo o Trio) o multiplayer, nella schermata "Your squad" che compare alla fine.'),
      t('Aspetta che i numeri smettano di salire: le kill e i danni di squadra compaiono per ultimi. Se scatti troppo presto mancano o sono sbagliati, e la partita finisce in Controlli.'),
      t('Il gioco può essere in inglese o in italiano, con lo schermo in 16:9 o 21:9 e l’immagine intera, non ritagliata.'),
      t('Vanno bene i file PNG, JPG, BMP e WEBP. Anche lo screenshot di un compagno: se la partita c’è già, completa solo i dati mancanti.')),
    section(t('Dati letti da ogni screenshot'),
      t('Della partita: modalità, mappa, durata, posizione finale, kill e danni di squadra.'),
      t('Di ogni giocatore della squadra: nickname, livello, punteggio, kill, morti, assist e specialità con il suo valore.'),
      t('Data e ora non sono nell’immagine: si ricavano dal nome del file, per esempio "3 - 2026-12-13 - 16h.png", oppure dalla data di modifica.')),
    section(t('Cosa mancherebbe usando solo gametools.network'),
      t('I compagni: non dice con chi hai giocato né cosa hanno fatto. Senza screenshot la scheda Teammates sarebbe vuota.'),
      t('La mappa, la durata, i danni e le kill di squadra, il livello e la specialità assegnata a fine partita.'),
      t('La posizione esatta: si sa solo se hai vinto o se sei arrivato fra i primi 2, 3, 5 o 10.'),
      t('Le partite giocate a programma chiuso: il servizio dà solo i totali, quindi quelle finite fra due letture restano sommate.')),
    section(t('Partite senza screenshot'),
      t('Con il numero utente EA compilato, il programma legge i totali ogni 5 minuti e registra da solo le tue partite di ogni modalità: risultato, kill, morti, assist e punteggio. Per separarle, lascia aperta questa pagina mentre giochi, anche in secondo piano.'),
      t('Le Quad, le Duo e le Trio contano sempre nelle tue statistiche. Le altre modalità solo con la spunta "Conta anche le altre modalità".'),
      t('Quando importi lo screenshot di una partita già registrata, vale lo screenshot e la partita non viene contata due volte.'),
      t('Le partite Portal non si possono registrare: il servizio non dice quante ne hai giocate.')));
}

function officialGuide() {
  return el('details', {},
    el('summary', {}, t('Cosa sono e dove si trovano')),
    el('ol', {},
      el('li', {}, ...tParts('L’EA ID è il nome pubblico del tuo account EA. Di solito è il nickname che hai nel gioco; puoi controllarlo nelle impostazioni dell’account, su {link}.',
        { link: externalLink('https://myaccount.ea.com/', 'myaccount.ea.com') })),
      el('li', {}, t('Se giochi da Steam la procedura è la stessa: Battlefield 6 richiede comunque un account EA collegato. Scrivi il nome dell’account EA, non quello di Steam.')),
      el('li', {}, t('Il numero utente EA identifica il tuo account. Premi "Trova il numero" e viene compilato da solo.')),
      el('li', {}, t('Se la ricerca non riesce, apri nel browser ea.com/games/battlefield/battlefield-6/player-stats/ seguito dal tuo EA ID, premi Ctrl+U, cerca "userId" con Ctrl+F e copia il numero che segue.'))));
}

// I danni dei teammates costano una risposta di gametools.network in più a ogni lettura per ognuno (bfstats/damage.py):
// circa 300 KB compressi, misurati il 17/12/2026
function teammateDamage({ teammate_damage: enabled }) {
  return el('div', {},
    el('label', { class: 'check' },
      el('input', { type: 'checkbox', name: 'teammate_damage', checked: Boolean(enabled) }), t('Registra i danni dei teammates')),
    el('p', { class: 'note' }, t('Mentre il programma è aperto, ogni 5 minuti scarica i totali ufficiali di ogni teammate seguito (scheda Controlli): circa 300 KB per teammate a ogni lettura, quindi circa 3,5 MB l’ora per teammate. Sconsigliato con una connessione molto lenta. I tuoi danni vengono registrati comunque, senza dati aggiuntivi. Senza la spunta i danni dei teammates non vengono né scaricati né mostrati nelle statistiche, nemmeno nella pagina per gli amici; quelli già registrati restano salvati e ricompaiono riattivandola.')));
}

// Il link si mostra solo se funziona davvero: pagina online e foglio leggibile da chiunque abbia il link
function friendsLink({ sheet_id: sheet }) {
  const holder = el('p', { class: 'note', role: 'status' }, t('Controllo in corso…'));
  const isReachable = (url) => fetch(url, { cache: 'no-store' }).then(({ ok }) => ok, () => false);
  const check = async () => {
    if (!sheet) return [t('Scrivi prima il link del foglio Google qui sopra e salva.')];
    const [page, data] = await Promise.all([isReachable(FRIENDS_PAGE), isReachable(sheetCsvUrl(sheet))]);
    if (!page) return [t('⚠ La pagina non è ancora online (GitHub Pages non è attivo) oppure manca la connessione.')];
    if (!data) return [t('⚠ Il foglio Google non è visibile agli altri: aprilo, premi Condividi e scegli "Chiunque abbia il link".')];
    const link = `${FRIENDS_PAGE}?sheet=${encodeURIComponent(sheet)}`;
    const copy = async ({ target: button }) => {
      await navigator.clipboard.writeText(link);
      button.textContent = t('✓ Link copiato');
    };
    return [el('span', { class: 'row' }, externalLink(link, t('Apri la pagina per gli amici')),
      el('button', { type: 'button', onclick: copy }, t('Copia il link')))];
  };
  check().then((content) => holder.replaceChildren(...content));
  return holder;
}
