// La scelta della lingua, in alto a destra e nella guida iniziale. Resta salvata nel browser.
import { el } from './dom.js';
import { language, LANGUAGES, setLanguage, t } from './i18n.js';

// Le bandiere sono disegnate qui: Windows non ha le emoji delle bandiere
const FLAGS = {
  it: '<svg viewBox="0 0 3 2"><path fill="#009246" d="M0 0h1v2H0z"/><path fill="#fff" d="M1 0h1v2H1z"/>'
    + '<path fill="#ce2b37" d="M2 0h1v2H2z"/></svg>',
  en: '<svg viewBox="0 0 60 30" preserveAspectRatio="xMidYMid slice"><clipPath id="flag-uk-N"><path d="M30 15h30v15zv15H0zH0V0zV0h30z"/></clipPath>'
    + '<path fill="#012169" d="M0 0h60v30H0z"/><path stroke="#fff" stroke-width="6" d="m0 0 60 30m0-30L0 30"/>'
    + '<path stroke="#c8102e" stroke-width="4" d="m0 0 60 30m0-30L0 30" clip-path="url(#flag-uk-N)"/>'
    + '<path stroke="#fff" stroke-width="10" d="M30 0v30M0 15h60"/><path stroke="#c8102e" stroke-width="6" d="M30 0v30M0 15h60"/></svg>',
};

// Ogni bandiera ha il suo ritaglio (clipPath): quello di una bandiera in un menu chiuso non varrebbe per le altre
let flags = 0;
function flag(code) {
  const box = el('span', { class: 'flag', 'aria-hidden': 'true' });
  flags += 1;
  box.innerHTML = FLAGS[code].replaceAll('flag-uk-N', `flag-uk-${flags}`);        // testo fisso, scritto qui sopra
  return box;
}

// La bandiera della lingua in uso; premendola si apre l'elenco delle altre. beforeChange: chiamata prima di cambiare
// lingua, che ricarica la pagina
export function languagePicker(beforeChange = () => {}) {
  const current = LANGUAGES.find(({ code }) => code === language);
  const menu = el('div', { class: 'menu', role: 'menu', hidden: true }, LANGUAGES.filter(({ code }) => code !== language)
    .map(({ code, name }) => el('button', { type: 'button', role: 'menuitem', onclick: () => { beforeChange(); setLanguage(code); } }, [flag(code), name])));
  const button = el('button', {
    type: 'button', class: 'current', title: `${t('Lingua')}: ${current.name}`, 'aria-haspopup': 'menu', 'aria-expanded': 'false',
  }, [flag(language), el('span', { class: 'chevron', 'aria-hidden': 'true' })]);
  const show = (open) => { menu.hidden = !open; button.setAttribute('aria-expanded', String(open)); };
  button.addEventListener('click', () => show(menu.hidden));
  document.addEventListener('click', (event) => { if (!picker.contains(event.target)) show(false); });
  // Esc chiude solo l'elenco, non la finestra o la guida in cui si trova
  document.addEventListener('keydown', (event) => {
    if (event.key !== 'Escape' || menu.hidden || !picker.isConnected) return;
    show(false);
    event.preventDefault();
    event.stopImmediatePropagation();
  });
  const picker = el('div', { class: 'languages' }, [button, menu]);
  return picker;
}
