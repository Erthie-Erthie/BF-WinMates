// Calcolo delle statistiche, senza nulla di grafico.
// "match" è una partita con le chiavi di bfstats/columns.py (p1_name, p1_kills, ...).
// I valori delle ranked sono in un file a parte, uguale per tutti: EA non li pubblica, si copiano dal gioco
import SEASON_FILE from '../ranked-seasons.json' with { type: 'json' };

const SLOTS = [1, 2, 3, 4];

const isNumber = (value) => typeof value === 'number';
const sum = (values) => values.filter(isNumber).reduce((total, value) => total + value, 0);
export function average(values) {
  const valid = values.filter(isNumber);
  return valid.length ? sum(valid) / valid.length : NaN;
}

// I giocatori di una partita. Si calcolano una volta per partita: le partite non si modificano mai, ogni
// aggiornamento ne crea di nuove (anche withAliases). Il risultato è condiviso: non va modificato.
const playersCache = new WeakMap();
export function players(match) {
  if (!playersCache.has(match)) playersCache.set(match, readPlayers(match));
  return playersCache.get(match);
}

function readPlayers(match) {
  return SLOTS.filter((slot) => match[`p${slot}_name`]).map((slot) => {
    const [kills, assists] = [match[`p${slot}_kills`], match[`p${slot}_assists`]];
    return {
      name: match[`p${slot}_name`],
      level: match[`p${slot}_level`],
      score: match[`p${slot}_score`],
      kills,
      deaths: match[`p${slot}_deaths`],
      assists,
      highlight: match[`p${slot}_highlight`],
      highlightValue: match[`p${slot}_highlight_value`],
      // Dai totali ufficiali, solo in alcune partite
      damage: match[`p${slot}_damage`],
      // Solo nelle ranked: gli RP della partita, prima del costo d'ingresso
      rankedPoints: isRanked(match) ? matchRankedPoints(match, kills, assists) : null,
    };
  });
}

// Le stesse partite con i soprannomi al posto dei nickname. Solo da mostrare: non vanno salvate.
export function withAliases(matches, aliases = {}) {
  const known = new Map(Object.entries(aliases));
  return matches.map((match) => ({
    ...match,
    ...Object.fromEntries(SLOTS.map((slot) => `p${slot}_name`).map((key) => [key, known.get(match[key]) ?? match[key]])),
  }));
}

// Le stesse partite con i soli danni dell'utente: quelli dei teammates, spenti nelle Impostazioni, non si mostrano
export function withoutTeammateDamage(matches, me) {
  return matches.map((match) => ({
    ...match,
    ...Object.fromEntries(SLOTS.filter((slot) => match[`p${slot}_name`] !== me)
      .map((slot) => [`p${slot}_damage`, null])),
  }));
}

// Nel multiplayer non c'è un piazzamento, solo il risultato
export const VICTORY = 'Vittoria';
export const isWin = (match) => match.placement === 1 || match.outcome === VICTORY;
const isTop3 = (match) => match.placement >= 1 && match.placement <= 3;

// Le modalità multiplayer: come MULTIPLAYER_MODES in bfstats/columns.py
export const MULTIPLAYER_MODES = [
  'Breakthrough', 'Conquest', 'Domination', 'Escalation', 'King of the Hill', 'Rush', 'Squad Deathmatch',
  'Team Deathmatch', 'Strikepoint', 'Sabotage', 'Obliteration', 'Operations', 'Carrier Strike',
];
export const isMultiplayer = ({ mode }) => MULTIPLAYER_MODES.includes(mode);

// La data di "days" giorni prima, come AAAA-MM-GG nel fuso orario locale
function daysBefore(today, days) {
  const day = new Date(today);
  day.setDate(day.getDate() - days);
  return day.toLocaleDateString('sv');
}

// Le battle royale con lo screenshot e quanti giocatori hanno: come SQUAD_SIZE in bfstats/columns.py.
// In ordine di arrivo nel gioco: la Trio è venuta molto dopo
export const SQUAD_SIZE = { Quad: 4, Duo: 2, Trio: 3 };
export const SCREENSHOT_MODES = Object.keys(SQUAD_SIZE);

// Le ranked: battle royale Quad con il loro rank e i loro RP (come RANKED in bfstats/columns.py)
export const RANKED = 'Ranked';
export const isRanked = ({ mode }) => mode === RANKED;

// Le amatoriali: battle royale Quad con più bot (come CASUAL in bfstats/columns.py). Alzerebbero le medie: si guardano
// solo da sole
export const CASUAL = 'Casual';

// Con la Quad si sceglie quali contare: 'quad' (solo Quad), 'ranked' (solo ranked), 'both' (Quad e ranked) o 'casual'
const QUAD = 'Quad';
const QUAD_CHOICES = { quad: [QUAD], ranked: [RANKED], both: [QUAD, RANKED], casual: [CASUAL] };
export const RANKED_CHOICES = Object.keys(QUAD_CHOICES);
export const hasRankedChoice = ({ mode, multiplayer }) => mode === QUAD && !multiplayer;
// Le modalità da contare per mode, ranked e multiplayer (tutte quelle multiplayer insieme) dei filtri
export function chosenModes(filters) {
  if (filters.multiplayer) return MULTIPLAYER_MODES;
  return (hasRankedChoice(filters) && QUAD_CHOICES[filters.ranked]) || [filters.mode];
}
export const modeLabel = (filters) => (filters.multiplayer ? 'multiplayer' : chosenModes(filters).join(' + '));
export const onlyRanked = (filters) => hasRankedChoice(filters) && filters.ranked === 'ranked';
// "Conta anche le altre modalità" vale con le Quad, non con le sole ranked o amatoriali: sarebbero partite di altre
// modalità contate come ranked o amatoriali
export const canCountOtherModes = (filters) => !hasRankedChoice(filters) || !['ranked', 'casual'].includes(filters.ranked);
const countsOtherModes = (filters) => Boolean(filters.otherModes) && canCountOtherModes(filters);

// Le stagioni ranked di docs/ranked-seasons.json, in ordine di inizio, ognuna con inizio e fine (end escluso; senza,
// finisce quando inizia la successiva). Le divisioni vanno dalla più bassa: [{ name: 'Gold II', threshold, shields, cost }]
const ROMAN = ['I', 'II', 'III', 'IV', 'V'];
const RANKED_SEASONS = SEASON_FILE.seasons.map((season, i, all) => ({
  name: season.name,
  start: season.start,
  end: season.end ?? all[i + 1]?.start ?? null,
  fullValueUpTo: season.fullValueUpTo,
  placements: season.placements,
  bands: season.ranks.map(({ rank, thresholds }) => ({ name: rank, from: thresholds[0] })),
  divisions: season.ranks.flatMap(({ rank, thresholds, shields, entryCost }) => thresholds.map((threshold, j) => ({
    name: `${rank} ${ROMAN[j]}`, threshold, shields, cost: entryCost,
  }))),
}));

// La stagione di un giorno (AAAA-MM-GG); null se quel giorno non è in nessuna stagione
export const seasonOf = (date) => RANKED_SEASONS.find(({ start, end }) => date >= start && (!end || date < end)) ?? null;
const divisionIndex = (season, points) => Math.max(0, season.divisions.findLastIndex(({ threshold }) => points >= threshold));
const divisionOf = (season, points) => season.divisions[divisionIndex(season, points)];

// Gli RP che una partita dà prima del costo d'ingresso, che dipende dal rank: posizione, poi kill e assist, al
// valore pieno fino a fullValueUpTo e ridotto dopo. null se manca un dato o la stagione non è nel file.
function matchRankedPoints(match, kills, assists) {
  const season = seasonOf(match.date);
  const row = season?.placements.find(({ place }) => place === match.placement);
  if (!row || !isNumber(kills) || !isNumber(assists)) return null;
  const actions = (count, full, reduced) => Math.min(count, season.fullValueUpTo) * full
    + Math.max(count - season.fullValueUpTo, 0) * reduced;
  return row.points + actions(kills, row.kill, row.killAfterCap) + actions(assists, row.assist, row.assistAfterCap);
}

const instant = ({ date, time }) => `${date}T${(time ?? '00:00').padStart(5, '0')}`;
// Gli RP ricevuti in una partita: quelli scritti a mano (costo compreso), altrimenti calcolati togliendo "cost"
const receivedPoints = (match, player, cost) => (isNumber(match.ranked_points) ? match.ranked_points : player.rankedPoints - cost);

// Gli RP dell'utente nella stagione, dalle partite e dai valori letti nel gioco (readings: [{ at: 'AAAA-MM-GGTHH:MM',
// points }]). Ogni valore letto vale da quel momento in poi: così si comincia a stagione già iniziata e si rimettono
// a posto i conti dopo una partita senza screenshot o con RP diversi da quelli calcolati. Prima del primo valore
// letto si torna indietro partita per partita. Il costo d'ingresso è quello del rank prima della partita; scendendo
// sotto la soglia uno scudo evita la retrocessione, finché ce ne sono. Senza valori letti non si sa nulla: [].
// games: [{ match, player }] della stagione. Restituisce, in ordine di tempo,
// [{ match, gained, cost, total, division }] per le partite e [{ reading, total, division }] per i valori letti.
export function rankedProgress(season, games, readings) {
  if (!readings.length) return [];
  const events = [
    ...games.filter(({ match, player }) => isNumber(match.ranked_points) || isNumber(player.rankedPoints))
      .map((game) => ({ at: instant(game.match), game })),
    ...readings.map((reading) => ({ at: reading.at, reading })),
  ].sort((a, b) => a.at.localeCompare(b.at) || (a.game ? -1 : 1));       // alla stessa ora prima la partita

  let total = startingPoints(season, events);
  let current = divisionIndex(season, total);
  let { shields } = season.divisions[current];
  const moveTo = (points) => {
    total = Math.max(0, points);
    const reached = divisionIndex(season, total);
    if (reached > current || (reached < current && !shields)) {
      current = reached;
      ({ shields } = season.divisions[current]);
    } else if (reached < current) {
      shields -= 1;
    }
  };
  return events.map(({ game, reading }) => {
    if (reading) {
      moveTo(reading.points);
      return { reading, total, division: season.divisions[current] };
    }
    const { match, player } = game;
    const cost = isNumber(match.ranked_points) ? null : season.divisions[current].cost;
    const gained = receivedPoints(match, player, cost);
    moveTo(total + gained);
    return { match, gained, cost, total, division: season.divisions[current] };
  });
}

// Gli RP prima della prima partita: dal primo valore letto, all'indietro. Il costo d'ingresso di ogni partita è
// quello del rank prima, che si stima da quello dopo.
function startingPoints(season, events) {
  const first = events.findIndex(({ reading }) => reading);
  let points = events[first].reading.points;
  for (const { game: { match, player } } of events.slice(0, first).reverse()) {
    const guess = points - receivedPoints(match, player, divisionOf(season, points).cost);
    points -= receivedPoints(match, player, divisionOf(season, guess).cost);
  }
  return points;
}

// Senza "mode" restano tutte le modalità; con la Quad "ranked" dice quali Quad contare (RANKED_CHOICES); otherModes
// aggiunge il multiplayer, i cui screenshot hanno preso il posto delle partite registrate
export function filterMatches(matches, filters, today = new Date()) {
  const { mode, days } = filters;
  const from = days ? daysBefore(today, days - 1) : '';
  const modes = mode ? chosenModes(filters) : null;
  const otherModes = countsOtherModes(filters);
  return matches.filter((match) => (!modes || modes.includes(match.mode) || (otherModes && isMultiplayer(match)))
    && (match.date ?? '') >= from);
}

// Le partite senza screenshot da contare: quelle della modalità scelta e, se richieste, le altre.
// Quad, Duo e Trio non si mescolano mai fra loro; le ranked non hanno totali ufficiali a parte.
export function filterOthers(records = [], filters) {
  const modes = chosenModes(filters);
  const otherModes = countsOtherModes(filters);
  return filterMatches(records, { days: filters.days }).filter((record) => modes.includes(record.mode)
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

// I secondi giocati: dalla durata dello screenshot ("12:34"), oppure dai totali ufficiali; NaN se non si sanno
const secondsOf = ({ official, duration }) => {
  if (official) return official.seconds ?? NaN;
  const [, minutes, seconds] = /^(\d+):(\d{2})$/.exec(duration ?? '') ?? [];
  return minutes ? Number(minutes) * 60 + Number(seconds) : NaN;
};

export function summarize(games) {
  const finished = games.filter(({ match }) => match.official || isNumber(match.placement) || match.outcome);
  // La top 3 esiste solo nelle battle royale
  const ranked = finished.filter(({ match }) => (match.official ? isNumber(match.official.top3) : isNumber(match.placement)));
  const of = (field) => games.map(({ player }) => player[field]);
  const mean = (field) => {
    const known = games.filter(({ player }) => isNumber(player[field]));
    return known.length ? sum(known.map(({ player }) => player[field])) / countAll(known) : NaN;
  };
  const wins = sum(finished.map(({ match }) => match.official?.wins ?? Number(isWin(match))));
  const top3 = sum(ranked.map(({ match }) => match.official?.top3 ?? Number(isTop3(match))));
  // Zero morti contano come una: 12 kill e 0 morti sono un K/D di 12
  const perDeath = (total) => (of('deaths').some(isNumber) ? total / Math.max(1, sum(of('deaths'))) : NaN);
  // Solo le partite di cui si conosce il tempo
  const perMinute = (field) => {
    const timed = games.filter(({ match, player }) => secondsOf(match) > 0 && isNumber(player[field]));
    return timed.length ? sum(timed.map(({ player }) => player[field])) / (sum(timed.map(({ match }) => secondsOf(match))) / 60) : NaN;
  };
  return {
    matches: countAll(games),
    wins,
    top3,
    winRate: wins / countAll(finished),
    top3Rate: top3 / countAll(ranked),
    placement: average(games.map(({ match }) => match.placement)),
    kills: mean('kills'),
    totalKills: sum(of('kills')),
    deaths: mean('deaths'),
    assists: mean('assists'),
    score: mean('score'),
    damage: mean('damage'),
    rankedPoints: mean('rankedPoints'),
    damageMatches: games.filter(({ player }) => isNumber(player.damage)).length,
    killDeath: perDeath(sum(of('kills'))),
    kda: perDeath(sum(of('kills')) + sum(of('assists'))),
    killsPerMinute: perMinute('kills'),
    scorePerMinute: perMinute('score'),

    squadKills: average(games.filter(({ match }) => !match.official).map(({ match }) => squadKills(match))),
  };
}

// Le medie a partita di uno o più totali ufficiali: [{ matches, wins, top3, kills, deaths, assists, score, ... }].
// Un dato che manca in tutti i totali resta sconosciuto ("–"), non zero
export function officialSummary(totals) {
  const total = (field) => (totals.some((each) => field in each)
    ? sum(totals.map((each) => each[field])) : NaN);
  const matches = total('matches') || 0;
  const perMatch = (field) => total(field) / matches;
  // Il tempo manca in alcune stagioni: kill e punteggio al minuto contano solo quelle in cui c'è (recorder.mode_totals)
  const minutes = total('seconds') / 60 || NaN;
  return {
    matches, wins: total('wins') || 0, winRate: perMatch('wins'), top3Rate: perMatch('top3'), kills: perMatch('kills'),
    deaths: perMatch('deaths'), assists: perMatch('assists'), score: perMatch('score'),
    killDeath: total('kills') / Math.max(1, total('deaths')),
    killsPerMinute: total('timed_kills') / minutes, scorePerMinute: total('timed_score') / minutes,
  };
}

// Un riepilogo per ogni giorno in cui si è giocato: [{ date, ...summarize }]
function byDay(games) {
  const days = Map.groupBy(games.filter(({ match }) => match.date), ({ match }) => match.date);
  return [...days].map(([date, played]) => ({ date, ...summarize(played) }))
    .sort((a, b) => a.date.localeCompare(b.date));
}

// Come byDay per gli ultimi `last` giorni di gioco, con in `sofar` i numeri di tutte le partite fino a quel giorno compreso
export function byDayRunning(games, last) {
  const dated = games.filter(({ match }) => match.date);
  return byDay(dated).slice(-last)
    .map((day) => ({ ...day, sofar: summarize(dated.filter(({ match }) => match.date <= day.date)) }));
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

// Dalla partita migliore: più kill, poi K/D, poi KDA, poi punteggio. A parità di kill il K/D più alto è di chi
// muore meno, e a parità anche di morti il KDA più alto è di chi ha più assist. Così zero morti valgono più di una,
// anche se il K/D è lo stesso.
const byPerformance = ({ player: a }, { player: b }) => b.kills - a.kills
  || (a.deaths ?? Infinity) - (b.deaths ?? Infinity)
  || (b.assists ?? 0) - (a.assists ?? 0)
  || (b.score ?? 0) - (a.score ?? 0);

// La partita migliore di sempre e della settimana (da lunedì)
export function bestGames(games, today = new Date()) {
  const daysFromMonday = (today.getDay() + 6) % 7;
  const ranking = games.filter((game) => isNumber(game.player.kills) && countOf(game) === 1).sort(byPerformance);
  const bestSince = (from) => ranking.find((game) => (game.match.date ?? '') >= from);
  return {
    ever: bestSince(''),
    week: bestSince(daysBefore(today, daysFromMonday)),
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
const weightedAverage = (value, count, overall) => (Number.isFinite(value)
  ? (value * count + PRIOR_MATCHES * overall) / (count + PRIOR_MATCHES) : overall);

function weightedWinRate(games, overall) {
  const results = games.filter(({ match }) => isNumber(match.placement)).map(({ match }) => Number(isWin(match)));
  return weightedAverage(average(results), results.length, overall);
}

export const byWinRate = (a, b) => b.weightedWinRate - a.weightedWinRate || b.matches - a.matches
  || a.placement - b.placement;

// Come va "name" con ogni compagno (solo quelli in "only"): risultati insieme e medie di entrambi (quelle di "name"
// sono in "mine")
function teammates(name, matches, only) {
  const games = gamesOf(name, matches);
  const together = games.map(({ match }) => match);
  const usualWinRate = summarize(games).winRate;
  return playerNames(together).filter((other) => only.has(other.name)).map((other) => {
    const shared = gamesOf(other.name, together);
    return {
      name: other.name,
      ...summarize(shared),
      weightedWinRate: weightedWinRate(shared, usualWinRate),
      mine: summarize(gamesOf(name, shared.map(({ match }) => match))),
    };
  }).sort(byWinRate);
}

// Con chi si gioca meglio secondo "field" (score, kills...): quanto fa ogni compagno e quanto fa l'utente insieme a lui.
// Devono andare bene entrambe le cose: l'ordine è la somma delle posizioni nelle due classifiche. Sommando i valori
// conterebbe quasi solo il compagno, perché fra un compagno e l'altro cambiano molto più di quelli dell'utente.
// Le classifiche usano le medie pesate, così poche partite fortunate non bastano per arrivare primi.
// usual: le medie dell'utente con chiunque. Ogni riga ha anche le medie generali con cui si confronta:
// usualTheirs quella di tutti i teammates, usualMine quella dell'utente con chiunque.
export function rankTeammates(mates, usual, field) {
  const known = mates.filter((mate) => Number.isFinite(mate[field]));
  const overall = sum(known.map((mate) => mate[field] * mate.matches)) / sum(known.map(({ matches }) => matches));
  const rows = known.map(({ name, matches, winRate, mine, [field]: theirs }) => ({
    name, matches, winRate, theirs, mine: mine[field], usualTheirs: overall, usualMine: usual[field],
    weightedTheirs: weightedAverage(theirs, matches, overall),
    weightedMine: weightedAverage(mine[field], matches, usual[field]),
  }));
  const position = (row, key) => rows.filter((other) => other[key] > row[key]).length;
  const positions = new Map(rows.map((row) => [row, position(row, 'weightedTheirs') + position(row, 'weightedMine')]));
  return rows.sort((a, b) => positions.get(a) - positions.get(b)
    || (b.weightedTheirs + b.weightedMine) - (a.weightedTheirs + a.weightedMine));
}

// I compagni abituali, dal più frequente: esclude chi ha solo riempito la squadra.
// Il minimo si conta su tutte le partite, le statistiche solo su quelle del periodo scelto.
export const FREQUENT_MATCHES = 5;
export function frequentTeammates(name, matches, allMatches = matches) {
  const together = gamesOf(name, allMatches).map(({ match }) => match);
  const frequent = new Set(playerNames(together)
    .filter((other) => other.name !== name && other.matches >= FREQUENT_MATCHES).map((other) => other.name));
  return teammates(name, matches, frequent).sort((a, b) => b.matches - a.matches);
}

// Le partite di "name" in cui c'erano anche tutti gli "others", chiunque fosse al posto rimasto.
// Con kill, morti, K/D e KDA di tutta la squadra, sommati su quelle partite (zero morti contano come una).
export function squad(name, matches, others) {
  const games = gamesOf(name, matches)
    .filter(({ match }) => others.every((other) => players(match).some((player) => player.name === other)));
  const played = games.map(({ match }) => match);
  const total = (field) => sum(played.flatMap(players).map((player) => player[field]));
  const squadKillsTotal = sum(played.map(squadKills));
  const squadDeathsTotal = total('deaths');
  return {
    others,
    games,
    ...summarize(games),
    squadKillsTotal,
    squadDeathsTotal,
    squadKillDeath: squadKillsTotal / Math.max(1, squadDeathsTotal),
    squadKda: (squadKillsTotal + total('assists')) / Math.max(1, squadDeathsTotal),
  };
}

// Le squadre con cui "name" ha giocato, dalla più frequente: ogni gruppo di compagni abituali ("regular", un Set
// di nomi) che si è trovato insieme, con tutte le partite in cui c'era. Chi ha riempito la squadra non conta.
export function teams(name, matches, regular) {
  const groups = new Set(gamesOf(name, matches).map(({ match }) => players(match).map((player) => player.name)
    .filter((other) => regular.has(other)).sort((a, b) => a.localeCompare(b)).join('\n')));
  groups.delete('');
  return [...groups].map((key) => squad(name, matches, key.split('\n'))).sort((a, b) => b.matches - a.matches);
}

// La squadra migliore di "name" fra quelle di compagni abituali ("regular", un Set di nomi) con almeno FREQUENT_MATCHES
// partite. Prima le squadre al completo ("slots" compagni); solo se non ce ne sono, quelle con un compagno in meno.
// Come in rankTeammates devono andare bene tutte e due le cose, kill di squadra e vittorie: si sommano le posizioni nelle
// due classifiche, sulle medie pesate, e a parità contano le kill. usual: le medie di "name" con chiunque. null: nessuna
export function bestSquad(name, matches, regular, slots, usual) {
  const played = new Map();       // { gruppo: partite in cui c'erano tutti }
  gamesOf(name, matches).forEach(({ match }) => {
    const present = players(match).map((player) => player.name).filter((other) => regular.has(other)).sort((a, b) => a.localeCompare(b));
    const groups = present.reduce((all, other) => [...all, ...all.map((group) => [...group, other])], [[]]);
    groups.map((group) => group.join('\n')).forEach((key) => played.set(key, (played.get(key) ?? 0) + 1));
  });
  for (let size = slots; size > 0; size -= 1) {
    const rows = [...played].filter(([key, count]) => key && key.split('\n').length === size && count >= FREQUENT_MATCHES)
      .map(([key]) => squad(name, matches, key.split('\n')))
      .map((row) => ({
        row,
        kills: weightedAverage(row.squadKills, row.matches, usual.squadKills),
        wins: weightedAverage(row.winRate, row.matches, usual.winRate),
      }));
    const position = (row, field) => rows.filter((other) => other[field] > row[field]).length;
    const total = (row) => position(row, 'kills') + position(row, 'wins');
    if (rows.length) return rows.sort((a, b) => total(a) - total(b) || b.kills - a.kills)[0].row;
  }
  return null;
}

// Quanto porta in media a partita ognuno di "names" nelle partite "games"; chi non c'era conta zero.
// In fondo tutti gli altri sommati: insieme fanno il totale della squadra. [{ name, value }, ..., { value }]
export function contributions(games, names, field) {
  const matches = games.map(({ match }) => match);
  const valueOf = (match, name) => {
    const player = players(match).find((candidate) => candidate.name === name);
    return player ? player[field] : 0;
  };
  const rest = matches.map((match) => sum(players(match).filter((player) => !names.includes(player.name))
    .map((player) => player[field])));
  return [
    ...names.map((name) => ({ name, value: average(matches.map((match) => valueOf(match, name))) })),
    { value: average(rest) },
  ];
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
