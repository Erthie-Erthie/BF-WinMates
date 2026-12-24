// Periodo natalizio: dall'Immacolata (8 dicembre) all'Epifania (6 gennaio) compresi.
// In quei giorni la scheda Teammates ha il tema natalizio (neve, lucine, augurio).
export function isChristmas(date = new Date()) {
  const [month, day] = [date.getMonth(), date.getDate()];
  return (month === 11 && day >= 8) || (month === 0 && day <= 6);
}
