// Il passaggio animato da una sezione all'altra, con la View Transitions API del browser: niente librerie.
// Qui si decide quando parte e in che verso; come si muove ogni parte è in style.css ("Cambio di sezione").
const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');

// draw: ridisegna la pagina; forward: la nuova sezione sta a destra della precedente.
// Se il browser non conosce le transizioni, o l'utente ha chiesto meno animazioni, la pagina cambia e basta.
export function changePage(draw, forward) {
  const update = () => { draw(); scrollTo(0, 0); };
  if (!document.startViewTransition || reducedMotion.matches) {
    update();
    return;
  }
  const { style } = document.documentElement;
  style.setProperty('--direction', forward ? 1 : -1);
  // La pagina nuova parte dall'alto: quella vecchia deve sfumare da dov'era, senza saltare
  style.setProperty('--scrolled', `${-scrollY}px`);
  // Cambiando scheda in fretta la transizione precedente si interrompe: non è un errore
  document.startViewTransition(update).ready.catch(() => {});
}
