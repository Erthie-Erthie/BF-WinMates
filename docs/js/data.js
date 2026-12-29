// Da dove arrivano i dati: dal programma in locale oppure, per gli amici,
// direttamente dal foglio Google (pagina aperta con ?sheet=ID_DEL_FOGLIO).
import { t } from './i18n.js';

const sheetId = new URLSearchParams(location.search).get('sheet');
export const readOnly = Boolean(sheetId);

// Finché la pagina è aperta il programma resta attivo, poi si chiude da solo.
// Una sola connessione per browser: Chrome ed Edge ne permettono 6 per indirizzo, quindi con una per
// scheda dalla sesta in poi la pagina restava bianca. Il lucchetto lo tiene una scheda; quando quella
// si chiude passa subito a un'altra ancora aperta.
// onCorrection: il programma chiede di correggere una partita; chi ha la connessione avvisa anche le altre schede.
export function keepProgramOpen(onCorrection) {
  if (readOnly) return;
  const others = new BroadcastChannel('bfstats-correction');
  others.addEventListener('message', onCorrection);
  const follow = () => new EventSource('/api/presence').addEventListener('correction', () => {
    onCorrection();
    others.postMessage(null);
  });
  if (navigator.locks) navigator.locks.request('bfstats-presence', () => new Promise(follow));
  else follow();
}

export async function loadState() {
  return readOnly ? loadFromSheet() : request('/api/state');
}

export async function send(path, data = {}) {
  return request(`/api/${path}`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data),
  });
}

export const sheetScript = async () => (await request('/api/sheet-script')).script;
export const screenshotUrl = (id) => `/api/screenshot?id=${encodeURIComponent(id)}`;

// Dopo un aggiornamento il programma riparte: "started" è l'ora di avvio di quello di prima
export async function waitForRestart(started) {
  for (let attempt = 0; attempt < 60; attempt += 1) {
    await new Promise((resolve) => { setTimeout(resolve, 1000); });
    const state = await loadState().catch(() => null);
    if (state && state.version.started !== started) return;
  }
  throw new Error(t('Il programma non è ripartito: riaprilo dall’icona sul desktop'));
}

async function request(path, options) {
  const response = await fetch(path, options).catch(() => {
    throw new Error(t('Il programma è chiuso: riaprilo dall’icona sul desktop'));
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error ?? t('Errore imprevisto'));
  return data;
}

const sheetAddress = (id, page) => `https://docs.google.com/spreadsheets/d/${encodeURIComponent(id)}/${page}`;
export const sheetUrl = (id) => sheetAddress(id, 'edit');
export const sheetCsvUrl = (id) => sheetAddress(id, 'export?format=csv');

async function loadFromSheet() {
  const [response, aliases, others, rankedPoints, settings] = await Promise.all([
    fetch(sheetCsvUrl(sheetId)), sheetRows('Soprannomi', 'Nickname'), sheetRows('Altre partite', 'Riferimento'),
    sheetRows('RP ranked', 'Letti il'), sheetRows('Impostazioni', 'Impostazione')]);
  if (!response.ok) throw new Error(t('Foglio Google non accessibile: deve essere visibile a chiunque abbia il link'));
  // Riga 1: chiavi, riga 2: intestazioni, dalla 3: partite
  const [keys = [], , ...rows] = parseCsv(await response.text());
  const matches = rows
    .map((row) => Object.fromEntries(keys.map((key, i) => [key, toValue(key, row[i])])))
    .filter((match) => match.id)
    .sort((a, b) => `${a.date}${a.time}`.localeCompare(`${b.date}${b.time}`));
  return {
    matches,
    aliases: Object.fromEntries(aliases.filter(([, alias]) => alias)),
    others: others.map((row) => Object.fromEntries(OTHER_KEYS.map((key, i) => [key, toValue(key, row[i])]))),
    // Gli RP letti nel gioco: senza valore sono quelli tolti dall'utente (RANKED_POINTS in bfstats/sheet_backup.py)
    ranked_points: rankedPoints.filter(([, points]) => /^\d+$/.test(points))
      .map(([at, points]) => ({ at, points: Number(points) })),
    issues: {},
    // Le scrive il programma (SETTINGS in bfstats/sheet_backup.py). Senza la scheda i danni dei teammates restano
    // nascosti, come nel programma finché non si attivano
    config: {
      nickname: mostFrequent(matches, 'p1_name'),
      teammate_damage: settings.some(([name, value]) => name === 'Danni dei teammates' && value === 'Sì'),
    },
  };
}

// Nell'ordine delle colonne di OTHER_MATCHES in bfstats/sheet_backup.py
const OTHER_KEYS = ['id', 'date', 'time', 'mode', 'since', 'until', 'matches', 'wins', 'top2', 'top3', 'top5', 'top10',
  'kills', 'deaths', 'assists', 'score', 'screenshots', 'seconds'];

// Le righe di una scheda facoltativa del foglio. Se la scheda non esiste Google risponde con la prima, e salta
// la riga nascosta delle chiavi: si riconosce dall'intestazione della prima colonna.
async function sheetRows(tab, firstLabel) {
  try {
    const page = `gviz/tq?tqx=out:csv&headers=1&sheet=${encodeURIComponent(tab)}`;
    const [labels, ...rows] = parseCsv(await (await fetch(sheetAddress(sheetId, page))).text());
    return labels[0] === firstLabel ? rows.filter(([id]) => id) : [];
  } catch {
    return [];
  }
}

function toValue(key, text) {
  if (!text) return null;
  return /_name$|^(id|file|map)$/.test(key) || !/^-?\d+$/.test(text) ? text : Number(text);      // -30: RP ricevuti
}

function mostFrequent(matches, key) {
  const count = {};
  matches.forEach((match) => { count[match[key]] = (count[match[key]] ?? 0) + 1; });
  return Object.keys(count).sort((a, b) => count[b] - count[a])[0] ?? '';
}

function parseCsv(text) {
  const rows = [[]];
  // Ogni cella: tra virgolette (con "" come virgolette) oppure semplice, poi , o a capo
  for (const [, quoted, plain, end] of text.matchAll(/(?:"((?:[^"]|"")*)"|([^,\r\n]*))(,|\r?\n|$)/g)) {
    rows.at(-1).push(quoted?.replaceAll('""', '"') ?? plain);
    if (end === '') break;
    if (end !== ',') rows.push([]);
  }
  return rows;
}
