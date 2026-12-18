// Guida iniziale: una visita guidata della pagina Impostazioni. Il resto della pagina si scurisce, il campo da compilare
// resta illuminato e accanto un riquadro spiega a cosa serve; scurimento, riquadro e luce si spostano da un passo
// all'altro. Si compilano le caselle vere, che si salvano come sempre. Alla fine, completata o saltata, una finestra
// mostra lo screenshot da fare. Si apre da sola la prima volta (senza nickname e finché non è stata completata o
// chiusa) e si riapre con il pulsante "?" in alto.
import { send } from '../data.js';
import { closeButton, el } from '../dom.js';
import { t } from '../i18n.js';

// Lo screenshot di esempio: uno vero, 21:9, con i nickname sfocati
const EXAMPLE = 'example-screenshot.jpg';
const ICON = 'icon.svg';
const MARGIN = 10;      // spazio fra il campo e il bordo della luce
const GAP = 16;         // spazio fra la luce e il riquadro

export const isFirstVisit = (config) => !config.welcome_seen && !config.nickname;

// I campi delle Impostazioni (views/settings.js, capture.js): uno o più elementi illuminati insieme
const field = (name, container = 'label') => () => document.querySelector(`#view input[name="${name}"]`)?.closest(container);
const STEPS = [
  {
    title: t('Come funziona'),
    text: [t('BF WinMates ricava le statistiche tue e dei tuoi teammates dagli screenshot della schermata di fine partita. Per iniziare servono due dati: il tuo nickname e la cartella degli screenshot. Gli altri passi sono facoltativi e si possono completare in qualsiasi momento dalle Impostazioni.')],
  },
  {
    title: t('Il tuo nickname'), targets: [field('nickname')], required: 'nickname',
    text: [t('Scrivilo esattamente come appare nel gioco: serve a riconoscerti fra i giocatori. Gli screenshot in cui non compare non vengono usati.')],
  },
  {
    title: t('La cartella degli screenshot'), targets: [field('screenshots_dir')], required: 'screenshots_dir',
    text: [t('La cartella in cui salvi gli screenshot, sottocartelle comprese. Le partite nuove vengono importate a ogni avvio e con il pulsante Aggiorna.')],
  },
  {
    title: t('Screenshot con il tasto rapido'), optional: true,
    targets: [field('capture_enabled'), () => document.querySelector('#view .hotkey')?.closest('.field')],
    text: [t('Con una combinazione di tasti il programma cattura la schermata di fine partita, la salva nella cartella degli screenshot e la legge subito; un suono e un breve avviso sullo schermo del gioco ne indicano l’esito. In alternativa puoi usare qualsiasi altro programma per gli screenshot.')],
  },
  {
    title: t('Statistiche ufficiali'), optional: true,
    // Il nome dell'account EA e, nella riga prima, il numero
    targets: [field('nucleus_id'), () => field('nucleus_id')()?.previousElementSibling],
    text: [
      t('Con il numero utente EA, mentre il programma è aperto, ogni 5 minuti vengono letti i totali ufficiali del tuo account: così vengono registrate anche le partite giocate senza screenshot, in ogni modalità, e gli screenshot vengono confrontati con i numeri ufficiali.'),
      t('Il numero utente EA identifica il tuo account. Premi "Trova il numero" e viene compilato da solo.'),
    ],
  },
  {
    title: t('Foglio Google'), optional: true, targets: [field('sheet_id'), field('sheet_script_url')],
    text: [t('Il foglio Google conserva una copia online di tutte le partite e alimenta la pagina per gli amici, che mostra le tue statistiche in sola lettura. Per collegarlo segui i passaggi di "Come collegarlo", in questa sezione: puoi farlo anche più tardi.')],
  },
  {
    title: t('Salva le impostazioni'), targets: [() => document.querySelector('#view form > .actions')],
    text: [t('Le impostazioni si salvano con questo pulsante, che avvia anche l’importazione degli screenshot. Puoi modificarle in qualsiasi momento da questa pagina.')],
  },
];

let running = false;

export async function startTour(config) {
  if (running) return;
  running = true;
  if (location.hash !== '#impostazioni') location.hash = 'impostazioni';
  await waitFor(() => document.querySelector('#view input[name="nickname"]'));
  await pause(450);        // la fine del cambio di sezione

  const shades = ['top', 'right', 'bottom', 'left'].map((side) => el('div', { class: `tour-shade ${side}` }));
  const light = el('div', { class: 'tour-light' });
  const title = el('h2', {});
  const text = el('div', { class: 'stack' });
  const counter = el('span', { class: 'note' });
  const back = el('button', { type: 'button', onclick: () => show(current - 1) }, t('Indietro'));
  const next = el('button', { type: 'button', class: 'primary', onclick: () => show(current + 1) }, t('Avanti'));
  const done = el('button', { type: 'button', class: 'primary', onclick: () => finish(true) }, t('Salva e termina'));
  const skip = el('button', { type: 'button', class: 'skip', onclick: () => finish(false) }, t('Salta la guida'));
  const tip = el('div', { class: 'tour-tip', role: 'dialog', 'aria-modal': 'true', 'aria-label': t('Guida iniziale') },
    el('div', { class: 'tour-head' }, el('img', { src: ICON, alt: '' }), el('span', {}, t('Primi passi con BF WinMates')),
      closeButton(() => finish(false))),
    title, text,
    el('div', { class: 'actions' }, back, next, done, skip, counter));
  const layer = el('div', { class: 'tour' }, shades, light, tip);
  document.body.append(layer);
  let current = 0;

  const targets = () => (STEPS[current].targets ?? []).map((find) => find()).filter(Boolean);
  const required = () => {
    const name = STEPS[current].required;
    return !name || Boolean(document.querySelector(`#view input[name="${name}"]`)?.value.trim());
  };
  const update = () => { next.disabled = !required(); };

  // Scurimento e luce intorno ai campi del passo; senza campi, tutta la pagina scura e il riquadro al centro
  function place() {
    const found = targets();
    const hole = found.length ? around(found) : null;
    const [w, h] = [innerWidth, innerHeight];
    const box = hole ?? { left: w / 2, top: h / 2, right: w / 2, bottom: h / 2 };
    const set = (node, left, top, width, height) => Object.assign(node.style, {
      left: `${left}px`, top: `${top}px`, width: `${Math.max(0, width)}px`, height: `${Math.max(0, height)}px`,
    });
    set(shades[0], 0, 0, w, box.top);
    set(shades[1], box.right, box.top, w - box.right, box.bottom - box.top);
    set(shades[2], 0, box.bottom, w, h - box.bottom);
    set(shades[3], 0, box.top, box.left, box.bottom - box.top);
    light.hidden = !hole;
    if (hole) set(light, hole.left, hole.top, hole.right - hole.left, hole.bottom - hole.top);
    const [left, top] = tipPosition(hole, tip.offsetWidth, tip.offsetHeight);
    Object.assign(tip.style, { left: `${left}px`, top: `${top}px` });
  }

  async function show(index) {
    current = index;
    const step = STEPS[index];
    title.replaceChildren(...[step.title, step.optional ? el('span', { class: 'tag' }, t('Facoltativo')) : null].filter(Boolean));
    text.replaceChildren(...step.text.map((paragraph) => el('p', {}, paragraph)));
    counter.textContent = t('Passo {n} di {total}', { n: index + 1, total: STEPS.length });
    back.hidden = index === 0;
    next.hidden = index === STEPS.length - 1;
    done.hidden = index !== STEPS.length - 1;
    update();
    const [first] = targets();
    // Il campo nel terzo alto della finestra: sotto resta posto per il riquadro
    if (first) scrollTo({ top: scrollY + first.getBoundingClientRect().top - innerHeight * 0.28, behavior: smooth() });
    layer.classList.add('moving');      // solo cambiando passo: scorrendo la pagina la luce la segue subito
    setTimeout(() => layer.classList.remove('moving'), 500);
    place();
    const input = step.required && first?.querySelector('input');
    (input || (done.hidden ? next : done)).focus({ preventScroll: true });
  }

  let frame = 0;
  const follow = () => { cancelAnimationFrame(frame); frame = requestAnimationFrame(place); };
  const keys = (event) => {
    if (event.key === 'Escape') finish(false);
  };
  addEventListener('scroll', follow, true);
  addEventListener('resize', follow);
  document.addEventListener('input', update);
  document.addEventListener('keydown', keys);

  // Completata: salva le impostazioni con il pulsante della pagina. In tutti e due i casi poi lo screenshot da fare
  async function finish(save) {
    removeEventListener('scroll', follow, true);
    removeEventListener('resize', follow);
    document.removeEventListener('input', update);
    document.removeEventListener('keydown', keys);
    layer.remove();
    running = false;
    if (!config.welcome_seen) await send('config', { welcome_seen: true }).catch(() => {});
    config.welcome_seen = true;
    if (save) document.querySelector('#view form')?.requestSubmit();
    screenshotToTake();
  }

  show(0);
}

// La finestra finale: lo screenshot di esempio e quando farlo
function screenshotToTake() {
  const dialog = el('dialog', { class: 'welcome', onclose: () => dialog.remove() },
    el('div', { class: 'tour-head' }, el('img', { src: ICON, alt: '' }), el('span', {}, t('Primi passi con BF WinMates')),
      closeButton(() => dialog.close())),
    el('h2', {}, t('Lo screenshot da fare')),
    el('div', { class: 'important' }, el('strong', {}, t('IMPORTANTE')),
      el('p', {}, t('Fai lo screenshot nella schermata "Your squad" solo quando i numeri hanno smesso di salire: nelle battle royale le kill e i danni di squadra compaiono per ultimi. Se scatti troppo presto mancano o sono sbagliati, e la partita finisce in Controlli.'))),
    el('img', { src: EXAMPLE, alt: t('Esempio della schermata "Your squad" a fine partita') }),
    el('ul', {},
      el('li', {}, t('Uno per partita, battle royale (Quad, Duo o Trio) o multiplayer, nella schermata "Your squad" che compare alla fine.')),
      el('li', {}, t('Lo screenshot deve comprendere l’intero schermo: i formati supportati sono 16:9 e 21:9.'))),
    el('div', { class: 'actions' }, el('button', { type: 'button', class: 'primary', onclick: () => dialog.close() }, t('Ho capito'))));
  document.body.append(dialog);
  dialog.showModal();
}

// Il rettangolo che contiene tutti gli elementi, con un po' di margine, dentro la finestra
function around(nodes) {
  const rects = nodes.map((node) => node.getBoundingClientRect());
  return {
    left: Math.max(0, Math.min(...rects.map((r) => r.left)) - MARGIN),
    top: Math.max(0, Math.min(...rects.map((r) => r.top)) - MARGIN),
    right: Math.min(innerWidth, Math.max(...rects.map((r) => r.right)) + MARGIN),
    bottom: Math.min(innerHeight, Math.max(...rects.map((r) => r.bottom)) + MARGIN),
  };
}

// Sotto la luce se c'è posto, altrimenti sopra, a destra o a sinistra; sempre dentro la finestra
function tipPosition(hole, width, height) {
  const clamp = (value, max) => Math.min(Math.max(GAP, value), Math.max(GAP, max - GAP));
  if (!hole) return [(innerWidth - width) / 2, (innerHeight - height) / 2];
  const x = clamp(hole.left, innerWidth - width);
  const y = clamp(hole.top, innerHeight - height);
  if (innerHeight - hole.bottom >= height + 2 * GAP) return [x, hole.bottom + GAP];
  if (hole.top >= height + 2 * GAP) return [x, hole.top - GAP - height];
  if (innerWidth - hole.right >= width + 2 * GAP) return [hole.right + GAP, y];
  if (hole.left >= width + 2 * GAP) return [hole.left - GAP - width, y];
  return [innerWidth - width - GAP, innerHeight - height - GAP];
}

const smooth = () => (matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth');
const pause = (ms) => new Promise((resolve) => { setTimeout(resolve, ms); });

async function waitFor(find, timeout = 3000) {
  for (let waited = 0; waited < timeout && !find(); waited += 50) await pause(50);
}
