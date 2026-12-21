// Collegamento con il foglio Google: guida, backup, ripristino, aggiornamento dello script.
import { send, sheetScript, sheetUrl } from '../data.js';
import { el, externalLink } from '../dom.js';
import { t, tParts, translated } from '../i18n.js';

const sheetName = ({ sheet_id: id }) => (id ? externalLink(sheetUrl(id), t('foglio Google')) : t('foglio Google'));

export function backupNotice({ sheet_script_url: connected }) {
  return el('div', { class: `message ${connected ? 'info' : 'warning'}` },
    el('strong', {}, t('Il foglio Google è la copia di backup online delle tue partite.')),
    el('p', {}, connected
      ? t('A ogni aggiornamento vengono copiate nel foglio, insieme a quelle senza screenshot, ai nickname controllati, ai soprannomi e allo storico dei totali ufficiali.')
      : t('⚠ Non è ancora collegato: le partite sono salvate solo su questo PC. Se il PC si rompe o lo cambi, le perdi.')));
}

// Dopo il ripristino la pagina si ridisegna: l’esito va ricordato per poterlo mostrare
let lastRestore = '';

export function restoreFromSheet({ sheet_script_url: connected }, refresh) {
  const result = el('span', { role: 'status' }, lastRestore);
  const restore = async ({ target: button }) => {
    button.disabled = true;
    result.textContent = t('Ripristino in corso…');
    try {
      const { restored } = await send('restore');
      if (!restored) lastRestore = t('✓ Nessuna partita da recuperare: quelle del foglio sono già su questo PC.');
      else if (restored === 1) lastRestore = t('✓ {n} partita recuperata dal foglio.', { n: restored });
      else lastRestore = t('✓ {n} partite recuperate dal foglio.', { n: restored });
      await refresh();
    } catch (problem) {
      result.textContent = `⚠ ${translated(problem.message)}`;
      button.disabled = false;
    }
  };
  return el('div', { class: 'restore' },
    el('div', { class: 'row' },
      el('button', { type: 'button', disabled: !connected, onclick: restore }, t('Ripristina le partite dal foglio')), result),
    el('p', { class: 'note' }, connected
      ? t('Aggiunge le partite che sono nel foglio ma non su questo PC. Non cancella nulla.')
      : t('Disponibile dopo aver collegato il foglio. Su un PC nuovo ripeti la procedura qui sopra con lo stesso foglio, salva e poi premi questo pulsante.')));
}

export function sheetGuide(config) {
  return el('details', { open: !config.sheet_script_url },
    el('summary', {}, t('Come collegarlo (una volta sola)')),
    el('ol', {},
      el('li', {}, t('Crea un nuovo file di Google Sheet. Nominalo come vuoi e salvalo.')),
      el('li', {}, tParts('Premi {button}', { button: copyButton() })),
      el('li', {}, tParts('Nel {sheet} apri Estensioni > Apps Script, cancella quello che c’è e incolla.',{ sheet: sheetName(config) })),
      // Il deployment non sempre chiede l'autorizzazione: senza, Google rifiuta le richieste del programma (403)
      el('li', {}, t('Salva e premi Esegui, poi Rivedi autorizzazioni e scegli il tuo account. Google avvisa che l’app non è verificata: è lo script appena incollato. Controlla che lo sviluppatore indicato sia il tuo account, poi premi Avanzate > Vai a… > Consenti.')),
      el('li', {}, t('Premi Esegui il deployment > Nuovo deployment > tipo "App web".')),
      el('li', {}, t('Imposta "Esegui come: me" e "Chi può accedere: Chiunque", poi conferma.')),
      el('li', {}, t('Copia l’indirizzo dell’app web, incollalo qui sotto e salva.'))));
}

// Compare in ogni schermata: il programma si aggiorna da solo, lo script nel foglio no
export function scriptNotice(config) {
  return el('div', { class: 'message update', role: 'alert' },
    el('strong', {}, t('⚠ Lo script del foglio Google va aggiornato')),
    el('p', {}, t('Il programma è cambiato e nel foglio c’è ancora lo script vecchio: il backup delle partite potrebbe non funzionare bene.')),
    el('ol', {},
      el('li', {}, tParts('Premi {button}', { button: copyButton() })),
      el('li', {}, tParts('Nel {sheet} apri Estensioni > Apps Script, cancella quello che c’è, incolla e salva.', { sheet: sheetName(config) })),
      el('li', {}, t('Premi Esegui il deployment > Gestisci deployment, poi la matita. In "Versione" scegli "Nuova versione" e conferma. L’indirizzo resta lo stesso.')),
      el('li', {}, t('Torna qui e premi Aggiorna: questo avviso sparisce.'))));
}

function copyButton() {
  const copy = async ({ target: button }) => {
    try {
      await navigator.clipboard.writeText(await sheetScript());
      button.textContent = t('✓ Script copiato');
    } catch (problem) {
      button.textContent = t('⚠ Non copiato: {error}', { error: translated(problem.message) });
    }
  };
  return el('button', { type: 'button', onclick: copy }, t('Copia lo script'));
}
