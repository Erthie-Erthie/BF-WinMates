// Calcolo delle statistiche, senza nulla di grafico.
// "match" è una partita con le chiavi di bfstats/columns.py (p1_name, p1_kills, ...).

const SLOTS = [1, 2, 3, 4];

const isNumber = (value) => typeof value === 'number';
const sum = (values) => values.filter(isNumber).reduce((total, value) => total + value, 0);
export function average(values) {
  const valid = values.filter(isNumber);
  return valid.length ? sum(valid) / valid.length : NaN;
}

export function players(match) {
  return SLOTS.filter((slot) => match[`p${slot}_name`]).map((slot) => ({
    name: match[`p${slot}_name`],
    level: match[`p${slot}_level`],
    score: match[`p${slot}_score`],
    kills: match[`p${slot}_kills`],
    deaths: match[`p${slot}_deaths`],
    assists: match[`p${slot}_assists`],
    highlight: match[`p${slot}_highlight`],
    highlightValue: match[`p${slot}_highlight_value`],
  }));
}

// Le stesse partite con i soprannomi al posto dei nickname. Solo da mostrare: non vanno salvate.
export function withAliases(matches, aliases = {}) {
  const known = new Map(Object.entries(aliases));
  return matches.map((match) => ({
    ...match,
    ...Object.fromEntries(SLOTS.map((slot) => `p${slot}_name`).map((key) => [key, known.get(match[key]) ?? match[key]])),
  }));
}

export const isWin = (match) => match.placement === 1;
export const isTop3 = (match) => match.placement >= 1 && match.placement <= 3;

// La data di "days" giorni prima, come AAAA-MM-GG nel fuso orario locale
function daysBefore(today, days) {
  const day = new Date(today);
  day.setDate(day.getDate() - days);
  return day.toLocaleDateString('sv');
}

// Senza "mode" restano sia le Quad sia le Duo
export function filterMatches(matches, { mode, days }, today = new Date()) {
  const from = days ? daysBefore(today, days - 1) : '';
  return matches.filter((match) => (!mode || match.mode === mode) && (match.date ?? '') >= from);
}

// Le partite senza screenshot da contare: quelle della modalità scelta e, se richieste, le altre.
// Le Quad e le Duo non si mescolano mai fra loro.
const SCREENSHOT_MODES = ['Quad', 'Duo'];
export function filterOthers(records = [], { mode, days, otherModes }) {
  return filterMatches(records, { days }).filter((record) => record.mode === mode
    || (otherModes && !SCREENSHOT_MODES.includes(record.mode)));
}

// Le stesse nella forma usata dalle statistiche. Ogni riga può contenere più partite: i suoi valori sono totali.
// Il piazzamento esatto manca: si conosce solo quando è buono, quindi falserebbe la media.
export const officialGames = (records, name) => records.map((record) => ({
  match: { id: record.id, date: record.date, time: record.time, mode: record.mode, official: record },
  player: { name, kills: record.kills, deaths: record.deaths, assists: record.assists, score: record.score },
}));
const countOf = ({ match }) => match.official?.matches ?? 1;
const countAll = (games) => sum(games.map(countOf));

// Le partite di un giocatore, ognuna con i suoi dati: [{ match, player }]
export function gamesOf(name, matches) {
  return matches.flatMap((match) => {
    const player = players(match).find((candidate) => candidate.name === name);
    return player ? [{ match, player }] : [];
  });
}

// Il totale letto può essere più basso del vero, se lo screenshot è stato fatto durante l'animazione,
// e anche la somma, se manca un giocatore: quello giusto è il più alto dei due.
const squadKills = (match) => Math.max(sum(players(match).map((player) => player.kills)), match.squad_kills ?? 0);

export function summarize(games) {
  const finished = games.filter(({ match }) => match.official || isNumber(match.placement));
  // La top 3 esiste solo nelle battle royale
  const ranked = finished.filter(({ match }) => !match.official || isNumber(match.official.top3));
  const of = (field) => games.map(({ player }) => player[field]);
  const mean = (field) => {
    const known = games.filter(({ player }) => isNumber(player[field]));
    return known.length ? sum(known.map(({ player }) => player[field])) / countAll(known) : NaN;
  };
  const wins = sum(finished.map(({ match }) => match.official?.wins ?? Number(isWin(match))));
  const top3 = sum(ranked.map(({ match }) => match.official?.top3 ?? Number(isTop3(match))));
  const deaths = sum(of('deaths'));
  return {
    matches: countAll(games),
    wins,
    top3,
    ranked: countAll(ranked),
    winRate: wins / countAll(finished),
    top3Rate: top3 / countAll(ranked),
    placement: average(games.map(({ match }) => match.placement)),
    kills: mean('kills'),
    totalKills: sum(of('kills')),
    deaths: mean('deaths'),
    assists: mean('assists'),
    score: mean('score'),
    killDeath: deaths ? sum(of('kills')) / deaths : NaN,
    kda: deaths ? (sum(of('kills')) + sum(of('assists'))) / deaths : NaN,
    bestKills: Math.max(...games.filter((game) => countOf(game) === 1).map(({ player }) => player.kills).filter(isNumber)),
    squadKills: average(games.filter(({ match }) => !match.official).map(({ match }) => squadKills(match))),
    squadDamage: average(games.map(({ match }) => match.squad_damage)),
  };
}

// Un riepilogo per ogni giorno in cui si è giocato: [{ date, ...summarize }]
export function byDay(games) {
  const days = Map.groupBy(games.filter(({ match }) => match.date), ({ match }) => match.date);
  return [...days].map(([date, played]) => ({ date, ...summarize(played) }))
    .sort((a, b) => a.date.localeCompare(b.date));
}

// La crescita del livello: la prima partita, poi l'ultima di ogni giorno. [{ date, time, level, gained }]
export function levels(games) {
  const known = games.filter(({ match, player }) => match.date && isNumber(player.level));
  const points = [...new Map(known.map((game) => [game.match.date, game])).values()];
  if (points.length && points[0] !== known[0]) points.unshift(known[0]);
  return points.map(({ match, player }, i) => ({
    date: match.date, time: match.time, level: player.level, gained: i ? player.level - points[i - 1].player.level : 0,
  }));
}

// La partita con il punteggio più alto di oggi, della settimana (da lunedì) e di sempre
export function bestGames(games, today = new Date()) {
  const daysFromMonday = (today.getDay() + 6) % 7;
  const bestSince = (from) => games
    .filter((game) => isNumber(game.player.score) && countOf(game) === 1 && (game.match.date ?? '') >= from)
    .reduce((best, game) => (best && best.player.score >= game.player.score ? best : game), null);
  return {
    today: bestSince(daysBefore(today, 0)),
    week: bestSince(daysBefore(today, daysFromMonday)),
    ever: bestSince(''),
  };
}

// Tutti i nomi incontrati, dal più frequente
export function playerNames(matches) {
  const count = new Map();
  matches.flatMap(players).forEach(({ name }) => count.set(name, (count.get(name) ?? 0) + 1));
  return [...count].map(([name, total]) => ({ name, matches: total }))
    .sort((a, b) => b.matches - a.matches || a.name.localeCompare(b.name));
}

// Media bayesiana: è come se ognuno avesse già PRIOR_MATCHES partite nella media generale.
// Con poche partite il valore resta vicino alla media, con tante conta il risultato reale.
export const PRIOR_MATCHES = 10;
export function weightedAverage(values, overall) {
  const valid = values.filter(isNumber);
  return (sum(valid) + PRIOR_MATCHES * overall) / (valid.length + PRIOR_MATCHES);
}

const weightedWinRate = (games, overall) => weightedAverage(
  games.filter(({ match }) => isNumber(match.placement)).map(({ match }) => Number(isWin(match))),
  overall,
);

export const byWinRate = (a, b) => b.weightedWinRate - a.weightedWinRate || b.matches - a.matches
  || a.placement - b.placement;

// Come va "name" con ogni compagno: risultati insieme e medie di entrambi
export function teammates(name, matches) {
  const games = gamesOf(name, matches);
  const together = games.map(({ match }) => match);
  const usualWinRate = summarize(games).winRate;
  const usualScore = average(together.flatMap(players)
    .filter((player) => player.name !== name).map((player) => player.score));
  return playerNames(together).filter((other) => other.name !== name).map((other) => {
    const shared = gamesOf(other.name, together);
    const mine = gamesOf(name, shared.map(({ match }) => match));
    return {
      name: other.name,
      ...summarize(shared),
      weightedWinRate: weightedWinRate(shared, usualWinRate),
      weightedScore: weightedAverage(shared.map(({ player }) => player.score), usualScore),
      killsOfPlayer: summarize(mine).kills,
    };
  }).sort(byWinRate);
}

// I compagni abituali, dal più frequente: esclude chi ha solo riempito la squadra.
// Il minimo si conta su tutte le partite, le statistiche solo su quelle del periodo scelto.
export const FREQUENT_MATCHES = 5;
export function frequentTeammates(name, matches, allMatches = matches) {
  const frequent = new Set(teammates(name, allMatches)
    .filter((mate) => mate.matches >= FREQUENT_MATCHES).map((mate) => mate.name));
  return teammates(name, matches).filter((mate) => frequent.has(mate.name))
    .sort((a, b) => b.matches - a.matches);
}

// I team con cui "name" ha giocato, dal più frequente. Contano solo i compagni abituali ("regular",
// un Set di nomi): chi ha riempito la squadra non distingue un team dall'altro.
export function teams(name, matches, regular) {
  const allGames = gamesOf(name, matches);
  const usualWinRate = summarize(allGames).winRate;
  const groups = Map.groupBy(allGames, ({ match }) => players(match).map((player) => player.name)
    .filter((other) => regular.has(other)).sort((a, b) => a.localeCompare(b)).join('\n'));
  groups.delete('');
  return [...groups].map(([key, games]) => {
    const others = key.split('\n');
    return {
      key,
      others,
      withFillers: games.some(({ match }) => players(match).length > others.length + 1),
      games,
      ...summarize(games),
      weightedWinRate: weightedWinRate(games, usualWinRate),
    };
  }).sort((a, b) => b.matches - a.matches);
}

// Quanto fanno in media, sommati, i giocatori che non sono in "names"
export function othersAverage(games, names, field) {
  const totals = games.map(({ match }) => players(match).filter((player) => !names.includes(player.name)))
    .map((others) => sum(others.map((player) => player[field])));
  return average(totals);
}

// [{ label, value }] per ogni piazzamento dal primo al peggiore ottenuto
export function placements(games) {
  const values = games.map(({ match }) => match.placement).filter(isNumber);
  return Array.from({ length: Math.max(0, ...values) }, (_, i) => ({
    place: i + 1, count: values.filter((value) => value === i + 1).length,
  }));
}

// Le specialità di un giocatore, dalla più frequente. I valori (es. le kill) si conoscono
// solo nelle partite in cui il gioco ha messo in evidenza quella specialità.
export function highlights(games) {
  const groups = Map.groupBy(
    games.map(({ player }) => player).filter((player) => player.highlight),
    (player) => player.highlight,
  );
  return [...groups].map(([label, taken]) => {
    const values = taken.map((player) => player.highlightValue).filter(isNumber);
    return {
      label, times: taken.length, total: sum(values), average: average(values), best: values.length ? Math.max(...values) : NaN,
    };
  }).sort((a, b) => b.times - a.times || b.total - a.total);
}

// La stessa specialità per più giocatori, dalla media più alta. people: [{ name, games }]
export function compareHighlight(label, people) {
  return people.map(({ name, games }) => {
    const taken = highlights(games).find((each) => each.label === label) ?? { times: 0 };
    return { ...taken, name, matches: games.length, share: taken.times / games.length };
  }).sort((a, b) => (b.average || 0) - (a.average || 0));
}
