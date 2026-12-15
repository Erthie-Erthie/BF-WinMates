// Confronto fra gli screenshot e i totali ufficiali della stagione in corso.
import { card, el, table, withDetail } from '../dom.js';
import * as format from '../format.js';
import { t } from '../i18n.js';
import { SCREENSHOT_MODES, gamesOf, summarize } from '../stats.js';

const seasonNumber = (name) => Number(name.replace(/\D/g, ''));

export function officialView({ allMatches, official, config }) {
  if (!official.latest) {
    return el('p', { class: 'empty' }, t('Dati ufficiali non ancora disponibili. Scrivi il numero utente EA nelle impostazioni e premi Aggiorna.'));
  }
  const { totals, taken_at: takenAt } = official.latest;
  const seasons = Object.keys(totals).sort((a, b) => seasonNumber(b) - seasonNumber(a));

  return el('div', { class: 'stack' },
    missingCard(official.comparison, takenAt),
    el('div', { class: 'grid' }, SCREENSHOT_MODES.map((mode) => [mode, totals[seasons[0]][mode],
      summarizeScreenshots(allMatches, mode, config.nickname)])
      .filter(([, total, screenshots]) => total?.matches || screenshots.matches)     // solo le modalità giocate
      .map(([mode, total, screenshots]) => modeCard(mode, seasons[0], total, screenshots))),
    card(t('Storico ufficiale'), t('Fonte: gametools.network, servizio non ufficiale.'),
      el('p', { class: 'note' }, t('Aggiornato il {date}', { date: format.dateTime(takenAt) })),
      table([
        { label: t('Stagione'), text: true, get: (row) => String(seasonNumber(row.season)) },
        { label: t('Modalità'), text: true, get: (row) => row.mode },
        ...OFFICIAL_COLUMNS,
      ], seasons.flatMap((season) => SCREENSHOT_MODES.filter((mode) => totals[season][mode]?.matches)
        .map((mode) => ({ season, mode, ...perGame(totals[season][mode]) }))), { id: 'storico' })),
    config.persona_id ? el('p', {}, el('a', {
      href: `https://tracker.gg/bf6/profile/${encodeURIComponent(config.persona_id)}/overview`,
      target: '_blank', rel: 'noopener',
    }, t('Apri il tuo profilo su tracker.gg'))) : null);
}

const OFFICIAL_COLUMNS = [
  { label: t('Partite'), get: (row) => row.matches, show: format.whole },
  {
    label: t('Vittorie'), get: (row) => row.winRate,
    show: (value, row) => withDetail(format.percent(value), ` ${format.whole(row.wins)}`),
  },
  { label: 'Top 3', get: (row) => row.top3Rate, show: format.percent },
  { label: t('Kill'), get: (row) => row.kills, show: format.decimal },
  { label: t('Morti'), get: (row) => row.deaths, show: format.decimal },
  { label: t('Assist'), get: (row) => row.assists, show: format.decimal },
  { label: t('Punteggio'), get: (row) => row.score, show: format.whole },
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
  const rows = [{ source: t('Ufficiale'), ...perGame(total) }, { source: t('Screenshot'), ...screenshots }];
  return card(t('{mode}, stagione {n}', { mode, n: seasonNumber(season) }),
    t('Medie a partita: più screenshot importi, più le due righe dovrebbero avvicinarsi.'),
    table([{ label: t('Fonte'), text: true, get: (row) => row.source }, ...OFFICIAL_COLUMNS], rows, { id: `ufficiali-${mode}` }));
}

function missingCard(comparison, takenAt) {
  const title = t('Partite senza screenshot');
  if (!comparison) {
    return card(title, null, el('p', {}, t('Il conteggio parte dal {date}: dal prossimo aggiornamento vedrai se a qualche partita manca lo screenshot.', { date: format.dateTime(takenAt) })));
  }
  return card(title, t('I totali ufficiali possono aggiornarsi in ritardo.'), el('p', { class: 'note' },
    t('Dal {since} al {until}', { since: format.dateTime(comparison.since), until: format.dateTime(comparison.until) })), table([
    { label: t('Modalità'), text: true, get: ([mode]) => mode },
    { label: t('Giocate'), get: ([, row]) => row.official },
    { label: t('Con screenshot'), get: ([, row]) => row.screenshots },
    { label: t('Esito'), text: true, get: ([, row]) => outcome(row.official - row.screenshots) },
  ], Object.entries(comparison.modes), { id: 'mancanti' }));
}

function outcome(difference) {
  if (difference === 0) return t('✓ Tornano');
  if (difference < 0) return t('{n} in attesa dei dati ufficiali', { n: -difference });
  return difference === 1 ? t('⚠ Manca {n} screenshot', { n: difference }) : t('⚠ Mancano {n} screenshot', { n: difference });
}
