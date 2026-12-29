// Guida iniziale: una visita guidata della pagina Impostazioni. Il resto della pagina si scurisce, il campo da compilare
// resta illuminato e accanto un riquadro spiega a cosa serve; luce e riquadro si spostano da un passo all'altro. Si
// compilano le caselle vere, che si salvano come sempre. Alla fine, completata o saltata, una finestra mostra lo
// screenshot da fare. Si apre da sola la prima volta (senza nickname e finché non è stata completata o chiusa) e si
// riapre con il pulsante "?" in alto.
// Luce e riquadro stanno nella pagina, non nella finestra: scorrono con lei senza essere ricalcolati, così lo
// scorrimento fino al campo e il loro spostamento non si intralciano (in Firefox gli spostamenti andavano a scatti).
// Lo scuro è l'ombra di un riquadro grande SHADE px che si sposta e si allarga solo con transform: ridisegnare a ogni
// fotogramma un'ombra di dimensioni nuove era la causa degli scatti. I clic fuori dal campo e dal riquadro sono bloccati.
import { send } from '../data.js';
import { el } from '../dom.js';
import { t } from '../i18n.js';
import { languagePicker } from '../preferences.js';

// Lo screenshot di esempio: uno vero, 21:9, con i nickname sfocati
const EXAMPLE = 'example-screenshot.jpg';
const ICON = 'icon.svg';
const MARGIN = 10;      // spazio fra il campo e il bordo della luce
const GAP = 16;         // spazio fra la luce e il riquadro
const SHADE = 100;      // lato del buco nello scuro prima di scale(): deve corrispondere a .tour-shade in style.css
const BLOCKED = ['pointerdown', 'mousedown', 'mouseup', 'click', 'dblclick', 'contextmenu'];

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
    title: t('Foglio Google'), optional: true, targets: [field('sheet_id'), field('sheet_script_url')],
    text: [t('Il foglio Google conserva una copia online di tutte le partite e alimenta la pagina per gli amici, che mostra le tue statistiche in sola lettura. Per collegarlo segui i passaggi di "Come collegarlo", in questa sezione: puoi farlo anche più tardi.')],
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
    title: t('Salva le impostazioni'), targets: [() => document.querySelector('#view form > .actions')],
    text: [t('Le impostazioni si salvano con questo pulsante, che avvia anche l’importazione degli screenshot. Puoi modificarle in qualsiasi momento da questa pagina.')],
  },
];

// Cambiando lingua la pagina si ricarica: la guida riprende dal passo a cui era, con ciò che era già scritto nei campi.
// Resta nella scheda del browser solo per il tempo del ricaricamento
const RESUME_KEY = 'tour';
const FINAL = 'final';        // la finestra finale
const formFields = () => [...document.querySelectorAll('#view form [name]')];
function remember(step) {
  const values = Object.fromEntries(formFields().map(({ name, type, checked, value }) => [name, type === 'checkbox' ? checked : value]));
  sessionStorage.setItem(RESUME_KEY, JSON.stringify({ step, values }));
}

function restore(values) {
  formFields().filter(({ name }) => name in values).forEach((input) => {
    if (input.type === 'checkbox') input.checked = values[input.name];
    else input.value = values[input.name];
    input.dispatchEvent(new Event('input', { bubbles: true }));      // aggiorna ciò che dipende dal campo
  });
}

// Se la pagina è stata ricaricata dalla guida la riprende; dice se l'ha fatto
export function resumeTour(config) {
  const saved = sessionStorage.getItem(RESUME_KEY);
  if (!saved) return false;
  sessionStorage.removeItem(RESUME_KEY);
  const { step, values } = JSON.parse(saved);
  if (step === FINAL) screenshotToTake();
  else startTour(config, step, values);
  return true;
}

// La testata di ogni schermata della guida, con la scelta della lingua. step: a quale passo tornare dopo averla cambiata
const tourHead = (step) => el('div', { class: 'tour-head' }, el('img', { src: ICON, alt: '' }),
  el('span', {}, t('Primi passi con BF WinMates')), languagePicker(() => remember(step())));

let running = false;

export async function startTour(config, step = 0, values = {}) {
  if (running) return;
  running = true;
  if (location.hash !== '#impostazioni') location.hash = 'impostazioni';
  await waitFor(() => document.querySelector('#view input[name="nickname"]'));
  await pause(450);        // la fine del cambio di sezione
  restore(values);

  const shade = el('div', { class: 'tour-shade' });
  const light = el('div', { class: 'tour-light' });
  const title = el('h2', {});
  const text = el('div', { class: 'stack' });
  const counter = el('span', { class: 'note' });
  const back = el('button', { type: 'button', onclick: () => show(current - 1) }, t('Indietro'));
  const next = el('button', { type: 'button', class: 'primary', onclick: () => show(current + 1) }, t('Avanti'));
  const done = el('button', { type: 'button', class: 'primary', onclick: () => finish(true) }, t('Salva e termina'));
  const skip = el('button', { type: 'button', class: 'skip', onclick: () => finish(false) }, t('Salta la guida'));
  const tip = el('div', { class: 'tour-tip', role: 'dialog', 'aria-modal': 'true', 'aria-label': t('Guida iniziale') },
    tourHead(() => current),
    title, text,
    el('div', { class: 'actions' }, back, next, done, skip, counter));
  const layer = el('div', { class: 'tour' }, shade, light, tip);
  document.body.append(layer);
  let current = 0;

  const targets = () => (STEPS[current].targets ?? []).map((find) => find()).filter(Boolean);
  const required = () => {
    const name = STEPS[current].required;
    return !name || Boolean(document.querySelector(`#view input[name="${name}"]`)?.value.trim());
  };
  const update = () => { next.disabled = !required(); };

  // Luce intorno ai campi del passo e il riquadro accanto; senza campi la luce sparisce e il buco nello scuro sta sotto
  // il riquadro, al centro. top: dove sarà la pagina alla fine dello scorrimento appena avviato. Le misure sono
  // relative a `layer`, che sta all'inizio della pagina; per scegliere il lato del riquadro conta dove saranno nella finestra
  function place(top = scrollY) {
    const origin = layer.getBoundingClientRect();
    const shift = top - scrollY;      // di quanto salirà tutto nella finestra
    const found = targets();
    const seen = found.length ? around(found) : null;
    if (seen) { seen.top -= shift; seen.bottom -= shift; }
    const [width, height] = [tip.offsetWidth, tip.offsetHeight];
    const [x, y] = tipPosition(seen, width, height);
    const hole = seen ?? { left: x, top: y, right: x + width, bottom: y + height };
    const [left, upper] = [hole.left - origin.left, hole.top + shift - origin.top];
    const [holeWidth, holeHeight] = [hole.right - hole.left, hole.bottom - hole.top];
    shade.style.transform = `translate(${left}px, ${upper}px) scale(${holeWidth / SHADE}, ${holeHeight / SHADE})`;
    light.classList.toggle('empty', !seen);
    Object.assign(light.style, {
      transform: `translate(${left}px, ${upper}px)`, width: `${holeWidth}px`, height: `${holeHeight}px`,
    });
    tip.style.transform = `translate(${x - origin.left}px, ${y + shift - origin.top}px)`;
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
    const found = targets();
    const [first] = found;
    // Il campo nel terzo alto della finestra, o più su se serve perché il riquadro ci stia sotto (non sotto la barra)
    let top = scrollY;
    if (first) {
      const hole = around(found);
      const room = innerHeight - (hole.bottom - hole.top) - tip.offsetHeight - 2 * GAP;
      const bar = document.querySelector('.topbar')?.offsetHeight ?? 0;
      const at = Math.max(bar + GAP, Math.min(innerHeight * 0.28, room));
      top = Math.round(Math.min(document.documentElement.scrollHeight - innerHeight, Math.max(0, scrollY + hole.top - at)));
    }
    animate();
    place(top);
    scrollTo({ top, behavior: smooth() });
    const input = step.required && first?.querySelector('input');
    (input || (done.hidden ? next : done)).focus({ preventScroll: true });
  }

  // Gli spostamenti animati: cambiando passo e alla fine di uno scorrimento. Se cambia la pagina luce e riquadro si
  // adeguano subito
  let moving = 0;
  const animate = () => {
    layer.classList.add('moving');
    clearTimeout(moving);
    moving = setTimeout(() => layer.classList.remove('moving'), 500);
  };
  let frame = 0;
  const follow = () => { cancelAnimationFrame(frame); frame = requestAnimationFrame(() => place()); };
  // Lo scorrimento può finire altrove (pagina cambiata nel frattempo, o scorsa a mano): il riquadro torna dove si vede
  const settle = () => { animate(); place(); };
  addEventListener('scrollend', settle);
  const resized = new ResizeObserver(follow);      // la pagina cambia, es. la spunta del tasto rapido mostra altri campi
  resized.observe(document.body);
  const keys = (event) => {
    if (event.key === 'Escape') finish(false);
  };
  // Si può usare solo ciò che è illuminato e il riquadro
  const block = (event) => {
    if (tip.contains(event.target) || targets().some((node) => node.contains(event.target))) return;
    event.preventDefault();
    event.stopPropagation();
  };
  BLOCKED.forEach((type) => addEventListener(type, block, true));
  addEventListener('resize', follow);
  document.addEventListener('input', update);
  document.addEventListener('keydown', keys);

  // Completata: salva le impostazioni con il pulsante della pagina. In tutti e due i casi poi lo screenshot da fare
  async function finish(save) {
    BLOCKED.forEach((type) => removeEventListener(type, block, true));
    resized.disconnect();
    removeEventListener('scrollend', settle);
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

  show(step);
}

// La finestra finale: lo screenshot di esempio e quando farlo
function screenshotToTake() {
  const dialog = el('dialog', { class: 'welcome', onclose: () => dialog.remove() },
    tourHead(() => FINAL),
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

// Il rettangolo che contiene tutti gli elementi, con un po' di margine
function around(nodes) {
  const rects = nodes.map((node) => node.getBoundingClientRect());
  return {
    left: Math.min(...rects.map((r) => r.left)) - MARGIN,
    top: Math.min(...rects.map((r) => r.top)) - MARGIN,
    right: Math.max(...rects.map((r) => r.right)) + MARGIN,
    bottom: Math.max(...rects.map((r) => r.bottom)) + MARGIN,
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
