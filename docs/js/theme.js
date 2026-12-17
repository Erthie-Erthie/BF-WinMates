// Tema salvato, applicato prima che la pagina si disegni per evitare il lampo di tema sbagliato
// all'apertura. Senza una scelta è scuro. Il pulsante è in preferences.js, i colori in style.css.
(() => {
  document.documentElement.dataset.theme = localStorage.getItem('theme') ?? 'dark';
})();
