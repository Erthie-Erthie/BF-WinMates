// Tema salvato, applicato prima che la pagina si disegni per evitare il lampo di tema sbagliato
// all'apertura. Senza una scelta segue quello del sistema. Il pulsante è in preferences.js, i colori in style.css.
(() => {
  const saved = localStorage.getItem('theme');
  if (saved) document.documentElement.dataset.theme = saved;
})();
