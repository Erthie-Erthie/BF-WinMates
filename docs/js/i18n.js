// Lingua della pagina. I testi sono scritti in italiano nel codice e quello stesso testo è la chiave
// delle traduzioni in locales/. Un testo senza traduzione resta in italiano.
// I valori variabili si scrivono fra graffe: t('{n} partite', { n: 3 }).
import en from './locales/en.js';
import es from './locales/es.js';

export const LANGUAGES = [
  { code: 'it', name: 'Italiano' },
  { code: 'en', name: 'English' },
  { code: 'es', name: 'Español' },
];
const DICTIONARIES = { it: {}, en, es };
const LOCALES = { it: 'it-IT', en: 'en-GB', es: 'es-ES' };
const KEY = 'lang';         // la scelta resta salvata nel browser

// Quella scelta, altrimenti quella del browser, altrimenti l'inglese
export const language = [localStorage.getItem(KEY), ...navigator.languages.map((code) => code.slice(0, 2))]
  .find((code) => code in DICTIONARIES) ?? 'en';
export const locale = LOCALES[language];
const dictionary = DICTIONARIES[language];
document.documentElement.lang = language;

// Si ricarica la pagina: così cambiano anche i testi preparati all'avvio
export function setLanguage(code) {
  localStorage.setItem(KEY, code);
  location.reload();
}

const PLACEHOLDER = /\{(\w+)\}/g;

export function t(text, values = {}) {
  return (dictionary[text] ?? text).replace(PLACEHOLDER, (all, name) => (name in values ? String(values[name]) : all));
}

// Come t, ma i valori possono essere elementi della pagina: restituisce i pezzi da inserire in ordine
export function tParts(text, values) {
  return (dictionary[text] ?? text).split(/\{(\w+)\}/).map((part, i) => (i % 2 ? values[part] : part));
}

// Un testo che arriva dal programma (messaggi, errori, nomi delle colonne): può contenere valori, quindi si
// cerca anche fra le traduzioni con le graffe. I valori trovati si traducono a loro volta ("Manca: Le mie kill").
export const translated = (text) => (typeof text !== 'string' || !text || language === 'it' ? text : translate(text) ?? text);

let templates = null;
function translate(text) {
  if (text in dictionary) return dictionary[text];
  templates ??= compileTemplates();
  for (const { key, names, pattern } of templates) {
    const found = text.match(pattern);
    if (found) return t(key, Object.fromEntries(names.map((name, i) => [name, translated(found[i + 1])])));
  }
  // Un elenco ("kill 3 invece di 8, morti 2 invece di 1"): solo se si conoscono tutte le parti
  const parts = text.split(', ').map((part) => (part === text ? null : translate(part)));
  return parts.every((part) => part !== null) ? parts.join(', ') : null;
}

function compileTemplates() {
  const escape = (part) => part.replace(/[.*+?^$()|[\]\\]/g, '\\$&');
  return Object.keys(dictionary).filter((key) => key.includes('{'))
    .map((key) => ({
      key,
      names: [...key.matchAll(PLACEHOLDER)].map(([, name]) => name),
      pattern: new RegExp(`^${key.split(/\{\w+\}/).map(escape).join('(.+?)')}$`, 's'),
      fixed: key.replace(PLACEHOLDER, '').length,
    }))
    .sort((a, b) => b.fixed - a.fixed);     // prima le più precise
}
