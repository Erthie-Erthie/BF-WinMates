// Battlefield Stats - da incollare in Estensioni > Apps Script del foglio Google.
// Riga 1 (nascosta): chiavi usate dal programma. Riga 2: intestazioni. Dalla 3: partite.
/**
 * Chiede il permesso solo per questo foglio, non per tutti quelli dell'account:
 * @OnlyCurrentDoc
 */
const TOKEN = '__TOKEN__';
const VERSION = '__VERSION__';     // se non è l'ultima, il programma avvisa
const SHEET_NAME = 'Partite';
const HEADER_ROWS = 2;

function doPost(event) {
  const lock = LockService.getScriptLock();
  lock.waitLock(30000);
  try {
    const request = JSON.parse(event.postData.contents);
    if (request.token !== TOKEN) return reply({ error: 'lo script appartiene a un altro PC. Ripeti la procedura "Come collegarlo" nelle Impostazioni' });
    if (request.action === 'read') return reply({ rows: readRows() });
    if (request.action === 'write') {
      writeRows(request);
      return reply({ ok: true });
    }
    return reply({ error: 'azione sconosciuta' });
  } catch (error) {
    return reply({ error: String(error) });
  } finally {
    lock.releaseLock();
  }
}

function reply(data) {
  return ContentService.createTextOutput(JSON.stringify({ version: VERSION, ...data }))
    .setMimeType(ContentService.MimeType.JSON);
}

function readRows() {
  const sheet = SpreadsheetApp.getActive().getSheetByName(SHEET_NAME);
  if (!sheet || sheet.getLastRow() === 0) return [];
  return sheet.getDataRange().getDisplayValues();
}

// Aggiorna le righe esistenti (riconosciute dall'ID) e aggiunge in fondo le nuove.
// Non tocca le righe senza ID né le colonne aggiunte a destra.
function writeRows({ columns, rows, deleted }) {
  const sheet = prepareSheet(columns);
  deleteRows(sheet, deleted);

  const position = rowsById(sheet);
  const added = [];
  rows.forEach((row) => {
    const cells = row.map((value, i) =>
      value !== '' && columns[i].kind === 'number' ? Number(value) : value);
    const line = position[cells[0]];
    if (line) sheet.getRange(line, 1, 1, cells.length).setValues([cells]);
    else added.push(cells);
  });
  if (!added.length) return;

  const first = sheet.getLastRow() + 1;
  const missing = first + added.length - 1 - sheet.getMaxRows();
  if (missing > 0) sheet.insertRowsAfter(sheet.getMaxRows(), missing);
  formatColumns(sheet, columns, first, added.length);
  sheet.getRange(first, 1, added.length, columns.length).setValues(added);
}

function prepareSheet(columns) {
  const file = SpreadsheetApp.getActive();
  let sheet = file.getSheetByName(SHEET_NAME);
  if (!sheet) {
    const firstSheet = file.getSheets()[0];
    sheet = firstSheet.getLastRow() === 0
      ? firstSheet.setName(SHEET_NAME)
      : file.insertSheet(SHEET_NAME, 0);
  }
  const missing = columns.length - sheet.getMaxColumns();
  if (missing > 0) sheet.insertColumnsAfter(sheet.getMaxColumns(), missing);
  if (sheet.getLastRow() === 0) {
    sheet.getRange(2, 1, 1, columns.length)
      .setFontWeight('bold').setBackground('#1f2a33').setFontColor('#ffffff');
    sheet.setFrozenRows(HEADER_ROWS);
    sheet.hideRows(1);
    sheet.hideColumns(1);
  }
  sheet.getRange(1, 1, HEADER_ROWS, columns.length).setValues([
    columns.map((column) => column.key),
    columns.map((column) => column.label),
  ]);
  return sheet;
}

// Date, ore e durate restano testo: altrimenti Google le reinterpreta.
function formatColumns(sheet, columns, firstRow, count) {
  const formats = columns.map((column) => (column.kind === 'number' ? '0' : '@'));
  sheet.getRange(firstRow, 1, count, columns.length)
    .setNumberFormats(Array.from({ length: count }, () => formats));
}

function rowsById(sheet) {
  const count = sheet.getLastRow() - HEADER_ROWS;
  const position = {};
  if (count > 0) {
    sheet.getRange(HEADER_ROWS + 1, 1, count, 1).getDisplayValues()
      .forEach(([id], i) => { if (id) position[id] = HEADER_ROWS + 1 + i; });
  }
  return position;
}

function deleteRows(sheet, ids) {
  const position = rowsById(sheet);
  ids.map((id) => position[id]).filter(Boolean).sort((a, b) => b - a)
    .forEach((line) => sheet.deleteRow(line));
}
