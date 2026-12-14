// Confronto fra gli screenshot e i totali ufficiali della stagione in corso.
import { card, el, table, withDetail } from '../dom.js';
import * as format from '../format.js';
import { gamesOf, summarize } from '../stats.js';

const MODES = ['Quad', 'Duo'];
const seasonNumber = (name) => Number(name.replace(/\D/g, ''));

export function officialView({ allMatches, official, config }) {
  if (!official.latest) {
    return el('p', { class: 'empty' }, 'Dati ufficiali non ancora disponibili. Scrivi il numero utente EA nelle impostazioni e premi Aggiorna.');
  }
  const { totals, taken_at: takenAt } = official.latest;
  const seasons = Object.keys(totals).sort((a, b) => seasonNumber(b) - seasonNumber(a));

  return el('div', { class: 'stack' },
    missingCard(official.comparison, takenAt),
    el('div', { class: 'grid' }, MODES.map((mode) => modeCard(
      mode, seasons[0], totals[seasons[0]][mode], summarizeScreenshots(allMatches, mode, config.nickname)))),
    card('Storico ufficiale', 'Fonte: gametools.network, servizio non ufficiale.',
      el('p', { class: 'note' }, `Aggiornato il ${format.dateTime(takenAt)}`),
      table([
        { label: 'Stagione', text: true, get: (row) => String(seasonNumber(row.season)) },
        { label: 'Modalità', text: true, get: (row) => row.mode },
        ...OFFICIAL_COLUMNS,
      ], seasons.flatMap((season) => MODES.filter((mode) => totals[season][mode]?.matches)
        .map((mode) => ({ season, mode, ...perGame(totals[season][mode]) }))), { id: 'storico' })),
    config.persona_id ? el('p', {}, el('a', {
      href: `https://tracker.gg/bf6/profile/${encodeURIComponent(config.persona_id)}/overview`,
      target: '_blank', rel: 'noopener',
    }, 'Apri il tuo profilo su tracker.gg')) : null);
}

const OFFICIAL_COLUMNS = [
  { label: 'Partite', get: (row) => row.matches, show: format.whole },
  {
    label: 'Vittorie', get: (row) => row.winRate, bar: 1,
    show: (value, row) => withDetail(format.percent(value), ` ${format.whole(row.wins)}`),
  },
  { label: 'Top 3', get: (row) => row.top3Rate, show: format.percent, bar: 1 },
  { label: 'Kill', get: (row) => row.kills, show: format.decimal },
  { label: 'Morti', get: (row) => row.deaths, show: format.decimal },
  { label: 'Assist', get: (row) => row.assists, show: format.decimal },
  { label: 'Punteggio', get: (row) => row.score, show: format.whole },
];

function perGame(total = {}) {
  const rate = (field) => total[field] / total.matches;     // dato assente -> "–"
  return {
    matches: total.matches ?? 0, wins: total.wins ?? 0,
    winRate: rate('wins'), top3Rate: rate('top3'), kills: rate('kills'),
    deaths: rate('deaths'), assists: rate('assists'), score: rate('score'),
  };
}

const summarizeScreenshots = (matches, mode, name) =>
  summarize(gamesOf(name, matches.filter((match) => match.mode === mode)));

function modeCard(mode, season, total, screenshots) {
  const rows = [{ source: 'Ufficiale', ...perGame(total) }, { source: 'Screenshot', ...screenshots }];
  return card(`${mode}, stagione ${seasonNumber(season)}`,
    'Medie a partita: più screenshot importi, più le due righe dovrebbero avvicinarsi.',
    table([{ label: 'Fonte', text: true, get: (row) => row.source }, ...OFFICIAL_COLUMNS], rows, { id: `ufficiali-${mode}` }));
}

function missingCard(comparison, takenAt) {
  const title = 'Partite senza screenshot';
  if (!comparison) {
    return card(title, null, el('p', {}, `Il conteggio parte dal ${format.dateTime(takenAt)}: dal prossimo `
      + 'aggiornamento vedrai se a qualche partita manca lo screenshot.'));
  }
  return card(title, 'I totali ufficiali possono aggiornarsi in ritardo.', el('p', { class: 'note' },
    `Dal ${format.dateTime(comparison.since)} al ${format.dateTime(comparison.until)}`), table([
    { label: 'Modalità', text: true, get: ([mode]) => mode },
    { label: 'Giocate', get: ([, row]) => row.official },
    { label: 'Con screenshot', get: ([, row]) => row.screenshots },
    { label: 'Esito', text: true, get: ([, row]) => outcome(row.official - row.screenshots) },
  ], Object.entries(comparison.modes), { id: 'mancanti' }));
}

function outcome(difference) {
  if (difference === 0) return '✓ Tornano';
  return difference > 0 ? `⚠ ${difference === 1 ? 'Manca' : 'Mancano'} ${difference} screenshot` : `${-difference} in attesa dei dati ufficiali`;
}
