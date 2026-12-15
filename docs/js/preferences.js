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

// La bandiera della lingua in uso; premendola si apre l'elenco delle altre
export function languagePicker() {
  const current = LANGUAGES.find(({ code }) => code === language);
  const menu = el('div', { class: 'menu', role: 'menu', hidden: true }, LANGUAGES.filter(({ code }) => code !== language)
    .map(({ code, name }) => el('button', { type: 'button', role: 'menuitem', onclick: () => setLanguage(code) }, [flag(code), name])));
  const button = el('button', {
    type: 'button', class: 'current', title: `${t('Lingua')}: ${current.name}`, 'aria-haspopup': 'menu', 'aria-expanded': 'false',
  }, [flag(language), el('span', { class: 'chevron', 'aria-hidden': 'true' })]);
  const show = (open) => { menu.hidden = !open; button.setAttribute('aria-expanded', String(open)); };
  button.addEventListener('click', () => show(menu.hidden));
  document.addEventListener('click', (event) => { if (!picker.contains(event.target)) show(false); });
  document.addEventListener('keydown', (event) => { if (event.key === 'Escape') show(false); });
  const picker = el('div', { class: 'languages' }, [button, menu]);
  return picker;
}

export function themeButton() {
  const root = document.documentElement;
  const system = matchMedia('(prefers-color-scheme: dark)');
  const current = () => root.dataset.theme ?? (system.matches ? 'dark' : 'light');
  const button = el('button', { type: 'button', class: 'theme' });
  // Solo il simbolo, come la bandiera della lingua: il nome compare passandoci sopra
  const label = () => {
    const dark = current() === 'dark';
    button.textContent = dark ? '☀' : '☾';
    button.title = dark ? t('Tema chiaro') : t('Tema scuro');
    button.setAttribute('aria-label', button.title);
  };
  button.addEventListener('click', () => {
    root.dataset.theme = current() === 'dark' ? 'light' : 'dark';
    localStorage.setItem('theme', root.dataset.theme);
    label();
  });
  system.addEventListener('change', label);
  label();
  return button;
}
