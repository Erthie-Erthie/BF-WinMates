// Il pulsante per inviare un feedback, la sua finestra e la nuvoletta che lo ricorda dopo mezz'ora.
import { send } from '../data.js';
import { closeButton, el } from '../dom.js';
import { t, translated } from '../i18n.js';

const REMIND_AFTER_MS = 30 * 60_000;
const CHECK_MS = 60_000;
// Tornando sulla pagina con un clic, quel clic chiuderebbe la nuvoletta prima che si veda
const SETTLE_MS = 1500;
const THANKS_MS = 2500;
const MAX_LENGTH = 3000;            // come in bfstats/feedback.py
const SENT_KEY = 'feedback-sent';
const REMINDED_KEY = 'feedback-reminded';       // l'avvio del programma in cui la nuvoletta si è già vista
const ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="none" stroke="currentColor" stroke-width="2.2" stroke-linejoin="round"'
  + ' d="M4 4h16a1.5 1.5 0 0 1 1.5 1.5v10A1.5 1.5 0 0 1 20 17h-8l-5 4v-4H4a1.5 1.5 0 0 1-1.5-1.5v-10A1.5 1.5 0 0 1 4 4z"/></svg>';

let draft = '';     // chiudendo la finestra per sbaglio il testo non va perso

// started: l'ora di avvio del programma, in secondi
export function feedbackButton(started) {
  const button = el('button', {
    type: 'button', class: 'help', title: t('Invia un feedback'), 'aria-label': t('Invia un feedback'), onclick: openFeedback,
  });
  button.innerHTML = ICON;        // testo fisso, scritto qui sopra
  const box = el('div', { class: 'feedback' }, button);
  remind(box, started);
  return box;
}

// Solo dentro la pagina e solo mentre la si usa: con il gioco davanti la pagina non ha il focus.
// Una volta per ogni avvio del programma, mai più dopo aver inviato un feedback.
function remind(box, started) {
  const isDue = () => Date.now() - started * 1000 >= REMIND_AFTER_MS
    && !localStorage.getItem(SENT_KEY) && localStorage.getItem(REMINDED_KEY) !== String(started);
  const canShow = () => isDue() && !document.hidden && document.hasFocus()
    && !document.querySelector('dialog[open], .tour, .feedback .bubble');
  const check = () => {
    if (canShow()) setTimeout(() => { if (canShow()) show(); }, SETTLE_MS);
  };
  const show = () => {
    localStorage.setItem(REMINDED_KEY, String(started));
    showBubble(box);
  };
  setInterval(check, CHECK_MS);
  addEventListener('focus', check);
  check();
}

// Si chiude con un clic in qualsiasi punto o con Esc; un clic sulla nuvoletta apre la finestra
function showBubble(box) {
  const closing = new AbortController();
  const close = () => { closing.abort(); bubble.remove(); };
  const bubble = el('div', { class: 'bubble', role: 'status' },
    el('button', { type: 'button', onclick: () => { close(); openFeedback(); } },
      el('strong', {}, t('Come ti trovi con BF WinMates?')),
      el('span', {}, t('Hai riscontrato problemi o hai dei suggerimenti? Scrivimi pure in forma anonima con questo pulsante.'))));
  document.addEventListener('pointerdown', ({ target }) => { if (!bubble.contains(target)) close(); },
    { capture: true, signal: closing.signal });
  document.addEventListener('keydown', ({ key }) => { if (key === 'Escape') close(); }, { signal: closing.signal });
  box.append(bubble);
}

function openFeedback() {
  const text = el('textarea', {
    rows: '8', maxlength: String(MAX_LENGTH), required: true, 'aria-label': 'Feedback',
    placeholder: t('Problemi, suggerimenti o altro. Il messaggio è anonimo.'),
    oninput: () => { draft = text.value; count(); },
  });
  const counter = el('span', { class: 'note' });
  const count = () => { counter.textContent = `${text.value.length} / ${MAX_LENGTH}`; };
  text.value = draft;
  count();
  const submit = el('button', { class: 'primary' }, t('Invia'));
  const outcome = el('p', { class: 'note', role: 'status' }, t('Insieme al testo viene inviata solo la versione del programma.'));
  const form = el('form', { onsubmit: deliver }, text, outcome, el('div', { class: 'actions' }, counter, submit));
  const dialog = el('dialog', { class: 'feedback-form', onclose: () => dialog.remove() },
    closeButton(() => dialog.close()), el('h2', {}, t('Invia un feedback')), form);

  async function deliver(event) {
    event.preventDefault();
    submit.disabled = true;
    text.readOnly = true;       // ciò che si scrivesse durante l'invio andrebbe perso
    try {
      await send('feedback', { text: text.value });
    } catch (problem) {
      outcome.textContent = `⚠ ${translated(problem.message)}`;
      submit.disabled = false;
      text.readOnly = false;
      return;
    }
    draft = '';
    localStorage.setItem(SENT_KEY, 'true');
    form.replaceChildren(el('p', { role: 'status' }, t('Feedback inviato, grazie!')));
    setTimeout(() => dialog.close(), THANKS_MS);
  }

  document.body.append(dialog);
  dialog.showModal();
  text.focus();
}
