// Tema chiaro o scuro. Finché non si sceglie, segue quello del sistema.
// È uno script normale, caricato prima della pagina, per evitare il lampo
// di tema sbagliato all'apertura. I colori sono in style.css.
(() => {
  const KEY = 'theme';
  const root = document.documentElement;
  const system = matchMedia('(prefers-color-scheme: dark)');
  const current = () => root.dataset.theme ?? (system.matches ? 'dark' : 'light');

  const saved = localStorage.getItem(KEY);
  if (saved) root.dataset.theme = saved;

  document.addEventListener('DOMContentLoaded', () => {
    const button = document.getElementById('theme');
    const label = () => { button.textContent = current() === 'dark' ? '☀ Tema chiaro' : '☾ Tema scuro'; };
    button.addEventListener('click', () => {
      root.dataset.theme = current() === 'dark' ? 'light' : 'dark';
      localStorage.setItem(KEY, root.dataset.theme);
      label();
    });
    system.addEventListener('change', label);
    label();
  });
})();
