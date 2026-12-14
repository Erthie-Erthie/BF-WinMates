// Collegamento con il foglio Google: guida, backup, ripristino, aggiornamento dello script.
import { send, sheetScript, sheetUrl } from '../data.js';
import { el, externalLink } from '../dom.js';

const sheetName = ({ sheet_id: id }) => (id ? externalLink(sheetUrl(id), 'foglio Google') : 'foglio Google');

export function backupNotice({ sheet_script_url: connected }) {
  return el('div', { class: `message ${connected ? 'info' : 'warning'}` },
    el('strong', {}, 'Il foglio Google è la copia di backup online delle tue partite.'),
    el('p', {}, connected
      ? 'A ogni aggiornamento vengono copiate nel foglio, insieme a quelle senza screenshot, ai nickname controllati, ai soprannomi e allo storico dei totali ufficiali.'
      : '⚠ Non è ancora collegato: le partite sono salvate solo su questo PC. Se il PC si rompe o lo cambi, le perdi.'));
}

// Dopo il ripristino la pagina si ridisegna: l’esito va ricordato per poterlo mostrare
let lastRestore = '';

export function restoreFromSheet({ sheet_script_url: connected }, refresh) {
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

export function sheetGuide(config) {
  return el('details', { open: !config.sheet_script_url },
    el('summary', {}, 'Come collegarlo (una volta sola)'),
    el('ol', {},
      el('li', {}, 'Premi ', copyButton()),
      el('li', {}, 'Nel ', sheetName(config), ' apri Estensioni > Apps Script, cancella quello che c’è e incolla.'),
      el('li', {}, 'Salva, poi Esegui il deployment > Nuovo deployment > tipo "App web".'),
      el('li', {}, 'Imposta "Esegui come: me" e "Chi può accedere: Chiunque", poi conferma e autorizza. Google avvisa che l’app non è verificata: è lo script appena incollato. '
        + 'Controlla che lo sviluppatore indicato sia il tuo account, poi premi Avanzate > Vai a…'),
      el('li', {}, 'Copia l’indirizzo dell’app web, incollalo qui sotto e salva.')));
}

// Compare in ogni schermata: il programma si aggiorna da solo, lo script nel foglio no
export function scriptNotice(config) {
  return el('div', { class: 'message update', role: 'alert' },
    el('strong', {}, '⚠ Lo script del foglio Google va aggiornato'),
    el('p', {}, 'Il programma è cambiato e nel foglio c’è ancora lo script vecchio: il backup delle partite potrebbe non funzionare bene.'),
    el('ol', {},
      el('li', {}, 'Premi ', copyButton()),
      el('li', {}, 'Nel ', sheetName(config), ' apri Estensioni > Apps Script, cancella quello che c’è, incolla e salva.'),
      el('li', {}, 'Premi Esegui il deployment > Gestisci deployment, poi la matita. In "Versione" scegli "Nuova versione" e conferma. '
        + 'L’indirizzo resta lo stesso.'),
      el('li', {}, 'Torna qui e premi Aggiorna: questo avviso sparisce.')));
}

function copyButton() {
  const copy = async ({ target: button }) => {
    try {
      await navigator.clipboard.writeText(await sheetScript());
      button.textContent = '✓ Script copiato';
    } catch (problem) {
      button.textContent = `⚠ Non copiato: ${problem.message}`;
    }
  };
  return el('button', { type: 'button', onclick: copy }, 'Copia lo script');
}
