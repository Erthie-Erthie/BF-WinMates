// Confronto fra gli screenshot e i totali ufficiali della stagione in corso.
import { card, el, table } from '../dom.js';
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
    card('Storico ufficiale', `Aggiornato il ${format.dateTime(takenAt)}. Fonte: gametools.network, servizio non ufficiale.`,
      table([
        { label: 'Stagione', text: true, value: (row) => seasonNumber(row.season) },
        { label: 'Modalità', text: true, value: (row) => row.mode },
        ...OFFICIAL_COLUMNS,
      ], seasons.flatMap((season) => MODES.filter((mode) => totals[season][mode]?.matches)
        .map((mode) => ({ season, mode, ...perGame(totals[season][mode]) }))))),
    config.persona_id ? el('p', {}, el('a', {
      href: `https://tracker.gg/bf6/profile/${encodeURIComponent(config.persona_id)}/overview`,
      target: '_blank', rel: 'noopener',
    }, 'Apri il tuo profilo su tracker.gg')) : null);
}

const OFFICIAL_COLUMNS = [
  { label: 'Partite', value: (row) => format.whole(row.matches) },
  { label: 'Vittorie', value: (row) => `${format.whole(row.wins)} (${format.percent(row.winRate)})` },
  { label: 'Top 3', value: (row) => format.percent(row.top3Rate) },
  { label: 'Kill', value: (row) => format.decimal(row.kills) },
  { label: 'Morti', value: (row) => format.decimal(row.deaths) },
  { label: 'Assist', value: (row) => format.decimal(row.assists) },
  { label: 'Punteggio', value: (row) => format.whole(row.score) },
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
    table([{ label: 'Fonte', text: true, value: (row) => row.source }, ...OFFICIAL_COLUMNS], rows));
}

function missingCard(comparison, takenAt) {
  const title = 'Partite senza screenshot';
  if (!comparison) {
    return card(title, null, el('p', {}, `Il conteggio parte dal ${format.dateTime(takenAt)}: dal prossimo `
      + 'aggiornamento vedrai se a qualche partita manca lo screenshot.'));
  }
  return card(title, `Dal ${format.dateTime(comparison.since)} al ${format.dateTime(comparison.until)}. `
    + 'I totali ufficiali possono aggiornarsi in ritardo.', table([
    { label: 'Modalità', text: true, value: ([mode]) => mode },
    { label: 'Giocate', value: ([, row]) => row.official },
    { label: 'Con screenshot', value: ([, row]) => row.screenshots },
    { label: 'Esito', text: true, value: ([, row]) => outcome(row.official - row.screenshots) },
  ], Object.entries(comparison.modes)));
}

function outcome(difference) {
  if (difference === 0) return '✓ Tornano';
  return difference > 0 ? `⚠ Mancano ${difference} screenshot` : `${-difference} in attesa dei dati ufficiali`;
}
