import { send, sheetScript } from '../data.js';
import { card, el } from '../dom.js';

const sheetIdFrom = (text) => text.match(/\/d\/([\w-]+)/)?.[1] ?? text.trim();

export function settings({ config, version, refresh }) {
  const input = (name, attributes = {}) => el('input', { name, value: config[name] ?? '', ...attributes });
  const folder = input('screenshots_dir');
  const message = el('span', { role: 'status', class: 'note' });

  const guard = (action) => async (event) => {
    event.preventDefault();
    message.textContent = '';
    try {
      await action(event);
    } catch (problem) {
      message.textContent = problem.message;
    }
  };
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
    card('Foglio Google', null, sheetGuide(config, message), el('div', { class: 'form' },
      el('label', {}, 'Link del foglio', input('sheet_id')),
      el('label', {}, 'Indirizzo dello script (finisce con /exec)',
        input('sheet_script_url', { type: 'url', placeholder: 'https://script.google.com/macros/s/…/exec' })))),
    card('Statistiche ufficiali', null, el('div', { class: 'form' },
      el('label', {}, 'ID del profilo tracker.gg (il numero nel link)', input('persona_id', { inputmode: 'numeric' })),
      el('label', {}, 'ID utente EA', input('nucleus_id', { inputmode: 'numeric' })))),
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

function friendsLink({ friends_page_url: page, sheet_id: sheet }) {
  if (!page || !sheet) return el('p', { class: 'note' }, 'Il link da condividere comparirà qui.');
  const link = `${page}?sheet=${encodeURIComponent(sheet)}`;
  return el('p', {}, 'Link da condividere: ', el('a', { href: link, target: '_blank', rel: 'noopener' }, link));
}
