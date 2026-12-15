// Impostazioni degli screenshot fatti dal programma con un tasto rapido (bfstats/capture.py)
import { card, el, explained } from '../dom.js';
import { t, translated } from '../i18n.js';

// Valori come in capture.tokens: la settimana è quella ISO, con il suo anno
const TOKENS = [
  ['{year}', t('anno')], ['{month}', t('mese')], ['{day}', t('giorno')], ['{week}', t('settimana, es. 2026-W51')],
  ['{hour}', t('ora')], ['{minute}', t('minuti')], ['{second}', t('secondi')], ['{number}', t('numero progressivo')],
];
const FOLDERS = [
  ['{week}', t('Una a settimana')], ['{year}-{month}', t('Una al mese')], ['{year}-{month}-{day}', t('Una al giorno')],
  ['', t('Nessuna: tutto nella stessa cartella')],
];
const CUSTOM = 'custom';
// I nomi dei tasti come in bfstats/hotkey.py
const SPECIAL_KEYS = ['PrintScreen', 'Pause', 'ScrollLock', 'Insert', 'Delete', 'Home', 'End', 'PageUp', 'PageDown'];
const pad = (value) => String(value).padStart(2, '0');

export function captureCard(config, status, folderInput) {
  const enabled = el('input', { type: 'checkbox', name: 'capture_enabled', checked: Boolean(config.capture_enabled) });
  const folder = el('input', { name: 'capture_folder', value: config.capture_folder ?? '' });
  const name = el('input', { name: 'capture_file_name', value: config.capture_file_name ?? '' });
  const example = el('p', { class: 'note' });
  const showExample = () => { example.textContent = t('Esempio: {path}', { path: examplePath(folderInput.value, folder.value, name.value) }); };
  const presets = el('select', { onchange: () => { if (presets.value !== CUSTOM) folder.value = presets.value; showExample(); } },
    FOLDERS.map(([value, label]) => el('option', { value }, label)), el('option', { value: CUSTOM }, t('Personalizzata')));
  const matchPreset = () => { presets.value = FOLDERS.some(([value]) => value === folder.value) ? folder.value : CUSTOM; };
  [folder, name, folderInput].forEach((input) => input.addEventListener('input', () => { matchPreset(); showExample(); }));
  matchPreset();
  showExample();

  return card(t('Screenshot con il tasto rapido'), t('Facoltativo: il programma fa lo screenshot al posto di ShareX, della Game Bar o di Steam, e lo controlla subito.'),
    el('div', { class: 'message info' },
      el('strong', {}, t('Funzione in più: il programma fa lo screenshot quando premi il tasto rapido.')),
      el('ul', {},
        el('li', {}, t('Lo salva nella cartella degli screenshot qui sopra e lo legge subito. Due note acute: tutto a posto. Una nota bassa: c’è qualcosa da controllare, per esempio la schermata con le armi (premi F e rifallo). Due note basse: non era la schermata di fine partita e non viene tenuto.')),
        el('li', {}, t('Per qualche secondo compare anche un piccolo avviso in alto sullo schermo del gioco, con il risultato. Non toglie il controllo al gioco.')),
        el('li', {}, t('Se i numeri stanno ancora salendo, riprova da solo per qualche secondo.')),
        el('li', {}, t('Funziona finché la pagina del programma è aperta, anche in secondo piano. Chiudendo la pagina il programma si chiude, come sempre.')),
        el('li', {}, t('Non tocca il gioco: cattura lo schermo come Discord, OBS o ShareX. Funziona anche a schermo intero.')))),
    el('div', { class: 'form' },
      el('label', { class: 'check' }, enabled, t('Fai gli screenshot con il programma')),
      statusLine(config, status),
      el('label', {}, explained('span', t('Tasto rapido'), t('Clicca nella casella e premi la combinazione. Meglio una che il gioco non usa.')),
        hotkeyField(config.capture_hotkey ?? '')),
      el('label', {}, t('Sottocartelle'), el('div', { class: 'row' }, presets, folder)),
      el('label', {}, t('Nome del file'), name),
      example,
      el('p', { class: 'note' }, t('Nei nomi puoi usare:'), ' ',
        TOKENS.flatMap(([token, meaning], i) => [i ? ', ' : '', el('code', {}, token), ` ${meaning}`]))));
}

function statusLine({ capture_enabled: enabled, capture_hotkey: key }, { active, error, last } = {}) {
  const lines = [];
  if (error) lines.push(`⚠ ${translated(error)}`);
  else if (active) lines.push(t('✓ Attivo: nella schermata "Your squad" premi {key}.', { key }));
  else if (enabled) lines.push(t('Si attiva quando premi "Salva e aggiorna".'));
  if (last) {
    const result = {
      ok: () => t('✓ letto senza problemi'),
      wrong: () => t('scartato: {reason}', { reason: translated(last.message) }),
    }[last.verdict]?.() ?? `⚠ ${translated(last.message)}`;
    lines.push(t('Ultimo screenshot alle {time}: {result}', { time: last.time, result }) + (last.file ? ` (${last.file})` : ''));
  }
  return lines.length ? el('div', { class: 'note', role: 'status' }, lines.map((line) => el('p', {}, line))) : null;
}

// La combinazione si registra premendola. Un tasto da solo si può premere per sbaglio mentre si gioca
function hotkeyField(value) {
  const input = el('input', { name: 'capture_hotkey', value, readonly: true, placeholder: t('Premi la combinazione') });
  const warning = el('p', { class: 'note warning', role: 'status' });
  const check = () => {
    warning.textContent = input.value && !input.value.includes('+')
      ? t('⚠ Un tasto da solo si può premere per sbaglio mentre giochi: meglio una combinazione, per esempio Ctrl+F12.') : '';
  };
  const record = (event) => {
    const key = keyName(event.code);
    if (event.key === 'Tab' || (!key && event.type === 'keyup')) return;
    event.preventDefault();
    if (!key) return;       // finora solo Ctrl, Alt o Maiusc
    input.value = [event.ctrlKey && 'Ctrl', event.altKey && 'Alt', event.shiftKey && 'Shift', event.metaKey && 'Win', key]
      .filter(Boolean).join('+');
    check();
  };
  input.addEventListener('keydown', record);
  // Windows manda Stamp solo quando si rilascia
  input.addEventListener('keyup', (event) => { if (event.code === 'PrintScreen') record(event); });
  check();
  return el('span', { class: 'hotkey' }, input, warning);
}

function keyName(code) {
  if (/^F\d{1,2}$/.test(code) || SPECIAL_KEYS.includes(code)) return code;
  return code.match(/^Key([A-Z])$/)?.[1] ?? code.match(/^Digit(\d)$/)?.[1] ?? code.replace(/^Numpad(\d)$/, 'Num$1').match(/^Num\d$/)?.[0] ?? null;
}

// Come capture.target_path, per mostrare un esempio con l'ora attuale
function examplePath(root, folder, name) {
  const now = new Date();
  const values = {
    year: now.getFullYear(), month: pad(now.getMonth() + 1), day: pad(now.getDate()), week: isoWeek(now),
    hour: pad(now.getHours()), minute: pad(now.getMinutes()), second: pad(now.getSeconds()), number: 1,
  };
  const fill = (pattern) => pattern.replace(/\{(\w+)\}/g, (all, token) => values[token] ?? all).replace(/[<>:"|?*]/g, '');
  const trim = (text) => text.replace(/^[ .]+|[ .]+$/g, '');
  const parts = fill(folder).split(/[\\/]/).map(trim).filter(Boolean);
  const file = trim(fill(name).replace(/[\\/]/g, '-'))
    || `${values.year}-${values.month}-${values.day} ${values.hour}-${values.minute}-${values.second}`;
  return [root.replace(/[\\/]+$/, ''), ...parts, `${file}.jpg`].join('\\');
}

// "2026-W51": la settimana ISO, da lunedì; l'anno è quello del suo giovedì
function isoWeek(date) {
  const thursday = new Date(Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()));
  thursday.setUTCDate(thursday.getUTCDate() + 4 - (thursday.getUTCDay() || 7));
  const year = thursday.getUTCFullYear();
  return `${year}-W${pad(Math.ceil(((thursday - Date.UTC(year, 0, 1)) / 86400000 + 1) / 7))}`;
}
