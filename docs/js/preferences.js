// Le scelte della pagina in alto a destra: lingua e tema chiaro o scuro. Restano salvate nel browser.
import { el } from './dom.js';
import { language, LANGUAGES, setLanguage, t } from './i18n.js';

// Le bandiere sono disegnate qui: Windows non ha le emoji delle bandiere
const FLAGS = {
  it: '<svg viewBox="0 0 3 2"><path fill="#009246" d="M0 0h1v2H0z"/><path fill="#fff" d="M1 0h1v2H1z"/>'
    + '<path fill="#ce2b37" d="M2 0h1v2H2z"/></svg>',
  en: '<svg viewBox="0 0 60 30" preserveAspectRatio="xMidYMid slice"><clipPath id="flag-uk"><path d="M30 15h30v15zv15H0zH0V0zV0h30z"/></clipPath>'
    + '<path fill="#012169" d="M0 0h60v30H0z"/><path stroke="#fff" stroke-width="6" d="m0 0 60 30m0-30L0 30"/>'
    + '<path stroke="#c8102e" stroke-width="4" d="m0 0 60 30m0-30L0 30" clip-path="url(#flag-uk)"/>'
    + '<path stroke="#fff" stroke-width="10" d="M30 0v30M0 15h60"/><path stroke="#c8102e" stroke-width="6" d="M30 0v30M0 15h60"/></svg>',
  es: '<svg viewBox="0 0 3 2"><path fill="#aa151b" d="M0 0h3v2H0z"/><path fill="#f1bf00" d="M0 .5h3v1H0z"/></svg>',
};

function flag(code) {
  const box = el('span', { class: 'flag', 'aria-hidden': 'true' });
  box.innerHTML = FLAGS[code];        // testo fisso, scritto qui sopra
  return box;
}

export function languagePicker() {
  return el('div', { class: 'languages', role: 'group', 'aria-label': t('Lingua') }, LANGUAGES.map(({ code, name }) => el('button', {
    type: 'button', title: name, 'aria-label': name, 'aria-pressed': String(code === language),
    onclick: () => { if (code !== language) setLanguage(code); },
  }, flag(code))));
}

export function themeButton() {
  const root = document.documentElement;
  const system = matchMedia('(prefers-color-scheme: dark)');
  const current = () => root.dataset.theme ?? (system.matches ? 'dark' : 'light');
  const button = el('button', { type: 'button', class: 'theme' });
  const label = () => { button.textContent = current() === 'dark' ? `☀ ${t('Tema chiaro')}` : `☾ ${t('Tema scuro')}`; };
  button.addEventListener('click', () => {
    root.dataset.theme = current() === 'dark' ? 'light' : 'dark';
    localStorage.setItem('theme', root.dataset.theme);
    label();
  });
  system.addEventListener('change', label);
  label();
  return button;
}
