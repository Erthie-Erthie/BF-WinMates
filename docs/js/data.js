// Da dove arrivano i dati: dal programma in locale oppure, per gli amici,
// direttamente dal foglio Google (pagina aperta con ?sheet=ID_DEL_FOGLIO).

const sheetId = new URLSearchParams(location.search).get('sheet');
export const readOnly = Boolean(sheetId);

// Finché la pagina è aperta il programma resta attivo, poi si chiude da solo.
export function keepProgramOpen() {
  if (!readOnly) new EventSource('/api/presence');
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
  throw new Error('Il programma non è ripartito: riaprilo dall’icona sul desktop');
}

async function request(path, options) {
  const response = await fetch(path, options).catch(() => {
    throw new Error('Il programma è chiuso: riaprilo dall’icona sul desktop');
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error ?? 'Errore imprevisto');
  return data;
}

const sheetAddress = (id, page) => `https://docs.google.com/spreadsheets/d/${encodeURIComponent(id)}/${page}`;
export const sheetUrl = (id) => sheetAddress(id, 'edit');
export const sheetCsvUrl = (id) => sheetAddress(id, 'export?format=csv');

async function loadFromSheet() {
  const [response, aliases] = await Promise.all([fetch(sheetCsvUrl(sheetId)), loadAliases()]);
  if (!response.ok) throw new Error('Foglio Google non accessibile: deve essere visibile a chiunque abbia il link');
  // Riga 1: chiavi, riga 2: intestazioni, dalla 3: partite
  const [keys = [], , ...rows] = parseCsv(await response.text());
  const matches = rows
    .map((row) => Object.fromEntries(keys.map((key, i) => [key, toValue(key, row[i])])))
    .filter((match) => match.id)
    .sort((a, b) => `${a.date}${a.time}`.localeCompare(`${b.date}${b.time}`));
  return { matches, aliases, issues: {}, config: { nickname: mostFrequent(matches, 'p1_name') } };
}

// I soprannomi sono facoltativi: senza, si vedono i nickname. Se la scheda non esiste Google risponde
// con la prima del foglio, e salta la riga nascosta delle chiavi: si riconosce dall'intestazione.
async function loadAliases() {
  try {
    const response = await fetch(sheetAddress(sheetId, 'gviz/tq?tqx=out:csv&headers=0&sheet=Soprannomi'));
    const rows = parseCsv(await response.text());
    const heading = rows.findIndex(([, label]) => label === 'Soprannome');
    return heading < 0 ? {} : Object.fromEntries(rows.slice(heading + 1).filter(([name, alias]) => name && alias));
  } catch {
    return {};
  }
}

function toValue(key, text) {
  if (!text) return null;
  return /_name$|^(id|file|map)$/.test(key) || !/^\d+$/.test(text) ? text : Number(text);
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
