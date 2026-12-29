// Impostazioni degli screenshot fatti dal programma con un tasto rapido (bfstats/capture.py) e del post-partita
import { card, el, explained } from '../dom.js';
import { t, translated } from '../i18n.js';

// Valori come in capture.tokens: la settimana è quella ISO, senza l'anno
const TOKENS = [
  ['{year}', t('anno')], ['{month}', t('mese')], ['{day}', t('giorno')], ['{week}', t('settimana, es. W51')],
  ['{hour}', t('ora')], ['{minute}', t('minuti')], ['{second}', t('secondi')],
  ['{number}', t('numero progressivo, da 1 in ogni sottocartella')],
];
const FOLDERS = [
  ['{year} - {week}', t('Una a settimana')], ['{year}-{month}', t('Una al mese')], ['{year}-{month}-{day}', t('Una al giorno')],
  ['', t('Nessuna: tutto nella stessa cartella')],
];
const CUSTOM = 'custom';
const pad = (value) => String(value).padStart(2, '0');
const range = (count, make) => Array.from({ length: count }, (_, i) => make(i));

// I nomi salvati sono quelli di bfstats/hotkey.py; accanto, come si leggono sulla tastiera
const MODIFIERS = [['Ctrl', 'Ctrl'], ['Alt', 'Alt'], ['Shift', t('Maiusc')], ['Win', 'Win']];
const KEY_GROUPS = [
  [t('Tasti funzione'), range(24, (i) => [`F${i + 1}`, `F${i + 1}`])],
  [t('Tastierino numerico'), [...range(10, (i) => [`Num${i}`, `Num ${i}`]),
    ['NumAdd', 'Num +'], ['NumSubtract', 'Num −'], ['NumMultiply', 'Num *'], ['NumDivide', 'Num /'], ['NumDecimal', 'Num .']]],
  [t('Lettere'), range(26, (i) => [String.fromCharCode(65 + i), String.fromCharCode(65 + i)])],
  [t('Numeri'), range(10, (i) => [String(i), String(i)])],
  [t('Altri tasti'), [['PrintScreen', t('Stamp')], ['Pause', t('Pausa')], ['ScrollLock', t('Bloc Scorr')], ['Insert', t('Ins')],
    ['Delete', t('Canc')], ['Home', t('Home')], ['End', t('Fine')], ['PageUp', t('Pag su')], ['PageDown', t('Pag giù')]]],
];
const LABELS = Object.fromEntries([...MODIFIERS, ...KEY_GROUPS.flatMap(([, keys]) => keys)]);

// "Ctrl+Alt+NumAdd" -> "Ctrl + Alt + Num +"
const hotkeyLabel = (value) => value.split('+').map((part) => LABELS[part] ?? part).join(' + ');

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

  return card(t('Screenshot con il tasto rapido'), t('Cattura la schermata di fine partita, la salva nella cartella degli screenshot e la legge subito.'),
    el('details', { open: !config.capture_enabled },
      el('summary', {}, t('Come funziona')),
      el('ul', {},
        el('li', {}, t('Esito con un suono e un breve avviso sullo schermo del gioco: due note acute, letto correttamente; una nota bassa, da controllare (con la schermata delle armi premi F e rifallo); due note basse, non è la schermata di fine partita e il file viene eliminato.')),
        el('li', {}, t('Attendi che l\'animazione finisca e compaiano Kill di squadra e Danni di squadra.')),
        el('li', {}, t('Cattura lo schermo senza intervenire sul gioco, anche a schermo intero.')),
        el('li', {}, t('Il tasto è attivo finché la pagina del programma è aperta, anche in secondo piano.')))),
    el('div', { class: 'form' },
      el('label', { class: 'check' }, enabled, t('Fai gli screenshot con il programma')),
      statusLine(config, status),
      el('div', { class: 'field' }, explained('span', t('Tasto rapido'), t('Scegli una combinazione che il gioco non usa.')),
        hotkeyField('capture_hotkey', config.capture_hotkey ?? '')),
      el('label', {}, t('Sottocartelle'), el('div', { class: 'row' }, presets, folder)),
      el('label', {}, t('Nome del file'), name),
      example,
      el('p', { class: 'note' }, t('Nei nomi puoi usare:'), ' ',
        TOKENS.flatMap(([token, meaning], i) => [i ? ', ' : '', el('code', {}, token), ` ${meaning}`]))));
}

// Il riepilogo della partita sopra il gioco, dopo lo screenshot (bfstats/post_match.py)
export function postMatchCard(config, status) {
  return card(t('Post-partita'), t('Dopo ogni screenshot fatto con il tasto rapido, un riquadro sopra il gioco riepiloga la partita rispetto alle medie dei giocatori. In basso si scelgono il grafico e la partita: questa o le due precedenti della stessa modalità.'),
    el('ul', {},
      el('li', {}, t('Due grafici con danni, kill, assist e K/D di ogni giocatore: la classifica della squadra in ogni statistica e i petali, dove l’arco bianco è la media del giocatore e quello arancione, sui teammates, la tua. Passa con il mouse su un valore per vedere la media.')),
      el('li', {}, t('I danni dei singoli giocatori arrivano dai totali ufficiali: compaiono qualche minuto dopo la partita, se il riquadro è ancora aperto.')),
      el('li', {}, t('Se un dato è stato letto male, il pulsante Correggi apre la partita nella pagina del programma.')),
      el('li', {}, t('Resta visibile finché non lo chiudi con la X; se torni a giocare sparisce da solo.')),
      el('li', {}, t('Si sposta trascinando la barra del titolo e si ridimensiona dall’angolo in basso a destra: posizione e dimensione restano salvate.'))),
    el('div', { class: 'form' },
      el('label', { class: 'check' },
        el('input', { type: 'checkbox', name: 'post_match', checked: Boolean(config.post_match) }), t('Mostra il post-partita sopra il gioco')),
      config.capture_enabled ? null : el('p', { class: 'note' }, t('Funziona con gli screenshot fatti dal programma: attiva il tasto rapido nella sezione Setup.')),
      el('div', { class: 'field' }, explained('span', t('Tasto per riaprirlo o chiuderlo'), t('Mostra di nuovo l’ultimo post-partita, o lo chiude se è aperto. Scegli una combinazione diversa da quella degli screenshot.')),
        hotkeyField('recap_hotkey', config.recap_hotkey ?? '')),
      status?.recap_error ? el('p', { class: 'note', role: 'status' }, `⚠ ${translated(status.recap_error)}`) : null));
}

function statusLine({ capture_enabled: enabled, capture_hotkey: key }, { active, error, last } = {}) {
  const lines = [];
  if (error) lines.push(`⚠ ${translated(error)}`);
  else if (active) lines.push(t('✓ Attivo: nella schermata "Your squad" premi {key}.', { key: hotkeyLabel(key) }));
  else if (enabled) lines.push(t('Si attiva quando premi "Salva e aggiorna".'));
  if (last) {
    const result = {
      ok: () => t('✓ letto senza problemi'),
      small: () => t('✓ letto senza problemi: {players} giocatori nella squadra', { players: last.message }),
      foreign: () => t('✓ letto senza problemi, tranne i nickname in alfabeti non latini'),
      wrong: () => t('scartato: {reason}', { reason: translated(last.message) }),
      already: () => t('non salvato: uguale a quello di prima'),
    }[last.verdict]?.() ?? `⚠ ${translated(last.message)}`;
    lines.push(t('Ultimo screenshot alle {time}: {result}', { time: last.time, result }) + (last.file ? ` (${last.file})` : ''));
  }
  return lines.length ? el('div', { class: 'note', role: 'status' }, lines.map((line) => el('p', {}, line))) : null;
}

// La combinazione si sceglie con i pulsanti e l'elenco, non premendola: il browser intercetterebbe Alt, Win e le sue
// scorciatoie. Un tasto da solo si può premere per sbaglio mentre si gioca
function hotkeyField(name, value) {
  const input = el('input', { type: 'hidden', name, value });
  const key = el('select', { 'aria-label': t('Tasto') }, KEY_GROUPS.map(([group, keys]) =>
    el('optgroup', { label: group }, keys.map(([code, label]) => el('option', { value: code }, label)))));
  const modifiers = MODIFIERS.map(([code, label]) => el('button', {
    type: 'button', 'data-key': code,
    onclick: ({ currentTarget }) => { currentTarget.setAttribute('aria-pressed', String(currentTarget.getAttribute('aria-pressed') !== 'true')); update(); },
  }, label));
  const warning = el('p', { class: 'note warning', role: 'status' });
  const update = () => {
    const chosen = MODIFIERS.filter((_, i) => modifiers[i].getAttribute('aria-pressed') === 'true').map(([code]) => code);
    input.value = [...chosen, key.value].join('+');
    warning.textContent = chosen.length ? ''
      : t('⚠ Un tasto da solo si può premere per sbaglio mentre giochi: meglio una combinazione, per esempio Ctrl + F12.');
  };
  const show = (combination) => {
    const parts = combination.split('+');
    key.value = parts.at(-1) in LABELS ? parts.at(-1) : 'F12';
    modifiers.forEach((button) => button.setAttribute('aria-pressed', String(parts.slice(0, -1).includes(button.dataset.key))));
    update();
  };
  key.addEventListener('change', update);
  // La guida iniziale rimette la combinazione già scelta dopo il cambio della lingua (views/welcome.js)
  input.addEventListener('input', () => show(input.value));
  show(value);
  return el('div', { class: 'hotkey' }, el('div', { class: 'toggles' }, modifiers, el('span', {}, '+'), key), input, warning);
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

// "W51": la settimana ISO, da lunedì; si conta nell'anno del suo giovedì
function isoWeek(date) {
  const thursday = new Date(Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()));
  thursday.setUTCDate(thursday.getUTCDate() + 4 - (thursday.getUTCDay() || 7));
  const year = thursday.getUTCFullYear();
  return `W${pad(Math.ceil(((thursday - Date.UTC(year, 0, 1)) / 86400000 + 1) / 7))}`;
}
