# BF WinMates: informazioni per Claude

Questo file lo mantiene Claude: aggiornalo quando cambiano struttura, decisioni o stato.
Con l'utente si parla in italiano. Il repository è **pubblico**: non scrivere qui (né in
altri file pubblicati) ID, token, link del foglio o nickname dei compagni. Stanno in
`data/config.json` e `tests/local/`, che restano solo sul PC.

## Cosa vuole l'utente

- Programma **leggero e gratuito**: niente librerie pesanti, niente servizi a pagamento.
- Screenshot REDSEC e multiplayer letti da una cartella a scelta, 21:9 e 16:9. Quad, Duo e Trio sempre separati
  (Trio chiesta il 15/12, con il suo pulsante; sempre **dopo** Quad e Duo, perché è arrivata molto dopo nel gioco);
  il multiplayer ha la sua scheda.
- Uno screenshot in cui non c'è il nickname delle Impostazioni non si usa (chiesto il 15/12, vale per chiunque usi il
  programma): vedi "Partite senza l'utente" sotto.
- Un solo foglio Google, una riga per partita, con i giocatori e le loro statistiche nelle colonne.
- Correzioni soprattutto nell'interfaccia, a volte nel foglio.
- Avvio da un'icona: niente `.bat` da usare ogni volta né terminale aperto.
- "Vittoria" = 1° posto; interessa anche la top 3. Dell'orario basta l'ora.
- Un nickname cambiato conta come un altro giocatore.
- Grafici con la **media giornaliera**, non partita per partita. In evidenza la partita migliore
  di oggi, della settimana in corso (lunedì-domenica) e di sempre. "Migliore" = più kill;
  a parità contano, nell'ordine, K/D, KDA e punteggio (deciso dall'utente, `byPerformance` in `stats.js`).
- Importazione all'avvio e con un pulsante. Pagina condivisibile con gli amici.
- Codice: DRY, YAGNI, KISS, SOLID; moduli con una sola responsabilità.

## Comandi

```
installa.bat                                   una volta sola: installa Python se manca, crea .venv e l'icona
disinstalla.bat                                toglie programma, dati e icona; chiede per screenshot e Python
icona "BF WinMates" sul desktop                avvio normale, senza terminale (pythonw -m bfstats)
.venv\Scripts\python -m bfstats --no-browser   avvio senza aprire il browser (porta 8626)
.venv\Scripts\python -m unittest               test
.venv\Scripts\python -m tools.build_digits     ricrea i modelli delle cifre
.venv\Scripts\python -m tools.build_icon       ricrea docs/icon.png da docs/icon.svg
.venv\Scripts\python -m tools.push_github "messaggio"   pubblica su GitHub (commit sul ramo main)
.venv\Scripts\python -m tools.release 1.2.3 "novità"    crea la release: è ciò che arriva agli utenti
```

Git non è installato e non serve: `push_github` usa `gh` (già autenticato con `GH_TOKEN`)
e pubblica solo i percorsi elencati in `PUBLISHED`.

**Release** (dal 16/12/2026, prima release 1.0.0): **prima di ogni release chiedere all'utente il numero di versione**,
ogni volta, anche se sembra ovvio. Di massima il secondo numero è per i cambiamenti maggiori e il terzo per i minori,
ma decide lui. **Note di rilascio** (chiesto dall'utente): in italiano, scritte in modo professionale a partire dalle
funzioni aggiunte e dai problemi corretti dall'ultima release (guardare i commit pubblicati da allora), divise per
tipo (novità, miglioramenti, correzioni); mai copiate o parafrasate dalle richieste dell'utente in chat. `tools.release` rifiuta numeri non
più alti dell'ultima release e modifiche non ancora pubblicate con `push_github`.

**Due PC**: Claude lavora su una macchina virtuale, l'utente gioca sul suo PC. Il programma sul
suo PC installa a ogni avvio l'ultima **release** (`updates.py`), non l'ultimo commit: un `push_github` non gli arriva
finché non si crea una release. La pagina per gli amici (GitHub Pages) invece segue il ramo main, quindi cambia a ogni
`push_github`. Prima di `push_github` e di una release eseguire i test e provare l'interfaccia. Il file `.dev`
(contiene il nome del PC, non è pubblicato) disattiva gli aggiornamenti sulla macchina virtuale,
dove cancellerebbero il lavoro non pubblicato: non toglierlo. I dati (`data/`) dei due PC sono separati.

## Struttura

| Percorso | Ruolo |
|---|---|
| `bfstats/columns.py` | **Schema unico** dei dati, usato da database, foglio e interfaccia |
| `bfstats/reading/layout.py` | Posizione dei dati nella schermata, relativa all'altezza |
| `bfstats/reading/digits.py` | Numeri: confronto con modelli (`digit_templates.json`) |
| `bfstats/reading/text.py` | Testi: OCR integrato in Windows |
| `bfstats/reading/reader.py` | Immagine → partita |
| `bfstats/names.py` | Nick ambigui e ordine dei giocatori (slot 1 = utente) |
| `bfstats/importer.py` | Cartella → nuove partite |
| `bfstats/capture.py` | Screenshot dal programma: nome e sottocartella, controllo immediato, suono |
| `bfstats/hotkey.py`, `screen.py` | Tasto rapido di Windows; cattura dello schermo del gioco |
| `bfstats/toast.py` | Avviso di qualche secondo sullo schermo del gioco (finestra Win32 che non prende il focus) |
| `bfstats/checks.py` | Dati mancanti, totali errati |
| `bfstats/duplicates.py` | Riconosce la stessa partita dai dati, non dal file |
| `bfstats/storage.py` | SQLite in `data/bfstats.db` |
| `bfstats/sheets.py` | Sincronizzazione delle partite con il foglio (`synchronize`) |
| `bfstats/sheet_backup.py` | Altre tabelle del foglio: nickname controllati, soprannomi, totali ufficiali e partite senza screenshot |
| `bfstats/sheet_client.py` + `google/Code.gs` | Lettura e scrittura delle tabelle del foglio |
| `bfstats/official.py` | Totali ufficiali da gametools.network |
| `bfstats/recorder.py` | Partite senza screenshot, di ogni modalità, dalla crescita di quei totali |
| `bfstats/damage.py` | Danni di ogni giocatore nelle singole partite, dalla crescita dei totali del suo account |
| `bfstats/app.py`, `server.py` | Operazioni disponibili; server HTTP locale |
| `bfstats/__main__.py`, `program.py` | Avvio: prima l'aggiornamento, poi il programma vero e proprio |
| `bfstats/updates.py` | Installa l'ultima release di GitHub. Dipende solo da `config` |
| `bfstats/presence.py` | Chiude il programma 30 secondi dopo che l'ultima pagina è stata chiusa. Una connessione per browser, non per scheda (`keepProgramOpen` in `data.js`, con `navigator.locks`): Chrome ed Edge ne permettono 6 per indirizzo e dalla settima scheda la pagina restava bianca (provato il 15/12) |
| `bfstats/shortcut.py` | Icona e collegamento sul desktop |
| `docs/` | Interfaccia (JS senza librerie). È in `docs` per poterla pubblicare con GitHub Pages |

Interfaccia: `js/main.js` navigazione e filtri, `js/views/` una scheda per file (`multiplayer.js` la scheda Multiplayer; `ranking.js` e `team.js` sono
parti di Teammates: la classifica e la squadra), `js/dom.js` tabelle ordinabili, `js/charts.js` grafici, `js/tiles.js` riquadri, `js/hero.js` immagini.

Le statistiche si calcolano solo in `docs/js/stats.js`, così valgono sia in locale sia
nella pagina per gli amici (`?sheet=ID`, legge il CSV del foglio).

Tema chiaro/scuro: colori in `docs/style.css` con `light-dark()`, pulsante in `docs/js/preferences.js`, applicato prima
del disegno da `theme.js` (segue il sistema finché l'utente non preme il pulsante, poi resta salvato nel browser).

**Lingue** (chieste dall'utente il 15/12): italiano, inglese e spagnolo, scelte con la bandiera accanto al tema, che apre un
menu con le altre (`preferences.js`; senza scelta vale la lingua del browser, altrimenti l'inglese). Il codice resta scritto in italiano:
`t('testo italiano', { valori })` in `docs/js/i18n.js` cerca la traduzione in `docs/js/locales/en.js` ed `es.js`, che hanno
per chiave il testo italiano esatto. Le chiavi sono un solo testo fra apici (niente `${}` né `+`) e il test
`tests/test_i18n.py` controlla che ognuna abbia entrambe le traduzioni: **ogni testo nuovo dell'interfaccia va aggiunto ai
due file**. Il Python resta in italiano (anche il foglio): i suoi messaggi, errori e nomi delle colonne si mostrano con
`translated()`, che usa le chiavi con le graffe come modelli. Un testo senza traduzione resta in italiano. Le scritte del
gioco (modalità, specialità) restano in inglese, e in spagnolo anche kills, deaths e assists, come K/D e KDA (chiesto
dall'utente).

## Decisioni e fatti verificati

- **Scheda Teammates** (nome scelto dall'utente, non "Compagni"): solo chi ha almeno 5 partite insieme in totale,
  anche nelle squadre. I dati sono sempre quelli dell'utente (niente scelta del giocatore) e la sua riga resta fissa in
  alto mentre scorre solo la tabella.
  - **Deve rispondere a una domanda sola**: quale teammate gioca meglio e con chi gioca meglio anche l'utente. Prima c'erano
    troppi numeri, che distraevano (detto dall'utente il 14/12). In alto (`views/ranking.js`) una voce per volta, a scelta fra
    kill, K/D, KDA e punteggio (in quest'ordine, chiesto il 15/12), con due soli numeri per teammate. Il miglior teammate dice
    "Insieme avete vinto il x% delle partite, la sua media di kill è y e la tua è z" (testo dell'utente). Sotto, sempre
    visibile, la squadra (vedi sotto). Il resto è in "Altre informazioni", nascosto finché non lo si sceglie: non riportarlo in alto.
  - Ordine (`rankTeammates`, scelta di Claude): somma delle posizioni nelle due classifiche, così servono entrambe le cose.
    Sommando i valori vinceva chi fa molte kill anche se l'utente con lui rende meno. I numeri mostrati sono quelli reali, le
    posizioni usano quelli pesati: media bayesiana `(media × partite + 10 × media generale) / (partite + 10)`. Media
    generale = quella dell'utente con chiunque, oppure quella di tutti i compagni. Il peso 10 (`PRIOR_MATCHES`) è di Claude.
  - "Vittorie insieme" mostra le percentuali **reali**; "Kill e morti" ha cinque voci a scelta (chiesto dall'utente).
    Il grafico "Migliore della squadra" è stato tolto: non interessava.
  - **Squadre** (`views/team.js`, rifatte il 15/12: prima erano "troppo confusionarie" e scomode da scegliere, "Less is
    More"). Si scelgono le **persone**, non le combinazioni, che crescono troppo: "Tu +" i teammates abituali, al massimo 3
    in Quad e 1 in Duo (in Duo un nome nuovo sostituisce il precedente). Una squadra = tutte le partite in cui c'erano tutti
    quelli scelti, chiunque fosse negli altri posti (`squad` in `stats.js`). Per la squadra scelta: in alto a destra partite,
    kill e morti totali di tutta la squadra; vittorie e top 3 con il numero fra parentesi, "Media kill di squadra" (nomi e
    numeri chiesti dall'utente), rispetto alla media dell'utente con chiunque; le torte di kill e assist (`contributions`),
    ordinate dal valore più alto ma con il colore fisso per giocatore; chiusi, tutti i numeri. Le torte stanno **solo** qui: su tutte le partite mescolavano quanto uno gioca con l'utente e quanto è forte, e
    avevano più fette dei 4 giocatori di una partita (discusso con l'utente). Sotto, "Le squadre più giocate": i gruppi di
    abituali che si sono trovati insieme, con almeno 5 partite, al massimo 8; cliccando una riga la si sceglie. Tolti riquadri,
    schede dei giocatori e otto grafici: non rimetterli.
- **Confronti ▲/▼** (`comparison` in `tiles.js`): si fanno sui valori come appaiono (`round` dei formati in `format.js`),
  così 8% e 8% danno "=" e la differenza scritta torna con i numeri mostrati.
- **Niente barrette nelle celle delle tabelle** (tolte il 15/12 su richiesta dell'utente): distraevano e, con le
  percentuali, la lunghezza non corrispondeva al valore. Non rimetterle; per confrontare bastano ★ e ▲/▼.
- **K/D e KDA** = kill, oppure kill + assist, diviso le morti. Zero morti contano come una (12 kill e 0 morti = 12), ma a
  parità la partita con zero morti vale di più (deciso dall'utente).
- **Soprannomi** (chiesti dall'utente, si scrivono in Controlli): tabella `aliases`, separata da `renames` perché cambiano
  solo ciò che si vede. `withAliases` in `stats.js` sostituisce i nomi una volta sola, in `main.js`, e solo per le sezioni
  con i filtri (`filtered`): Controlli, Impostazioni e finestra di correzione usano i nickname veri. Due giocatori non possono
  avere lo stesso nome. La pagina per gli amici li legge dalla scheda Soprannomi con `gviz`, che se la scheda manca
  risponde con la prima del foglio e salta la riga nascosta delle chiavi.
- **Spiegazioni delle schede**: in un tooltip sul titolo, con la "i" accanto, non in un testo sotto (chiesto dall'utente).
  Lo fa `heading` in `dom.js`. Sotto il titolo restano solo i dati, come date e numero di partite.
  **Stile dei testi** (chiesto dall'utente il 15/12): descrivere cosa fa la funzione, in modo conciso e professionale,
  non come è nata ("Funzione in più", "Facoltativo: …" sono da evitare).
- **Crescita del livello** (Panoramica): `levels` in `stats.js`, prima partita del periodo e ultima di ogni giorno. Conta Quad
  e Duo insieme, unica eccezione alla separazione: il livello è del giocatore, non della modalità.
- **Controlli**: l'icona della cartella apre Esplora file con lo screenshot selezionato (`App.show_file`, solo file già
  noti). Un file non riconosciuto che viene cancellato sparisce dall'elenco.
- **Barra in alto** (15/12, chiesto dall'utente): Panoramica e Teammates sono il cuore del programma e sono più grandi
  (`group: 'main'` in `main.js`); Controlli, Dati ufficiali e Impostazioni sono di servizio, piccole e a destra
  (`group: 'tools'`). Lingua e tema sono solo simboli (bandiera con la V, ☾/☀), così tutto sta su una riga a 1280 px.
  **Icona** (16/12, da un'immagine dell'utente: mirino arancione, tre colonne
  blu/arancione/bianca, stretta di mano; le coordinate dell'SVG sono quelle della sua immagine, 445×445, perché le mani
  disegnate a occhio non gli piacevano. L'icona sul desktop cambia solo rieseguendo `installa.bat`):
  il disegno è solo in `docs/icon.svg`, che è anche l'icona della scheda del browser. `tools/build_icon.py` lo trasforma
  in `docs/icon.png` con Edge senza finestra (Pillow non legge gli SVG) e `shortcut.py` ne fa `data/icon.ico` per il
  desktop. È il primo file binario pubblicato: `push_github` carica i binari come blob in base64. Nei riquadri confronto e andamento
  stanno in fondo (`.foot` in `tiles.js`), alla stessa altezza in tutta la riga. La scelta del giocatore (Panoramica,
  Specialità) mostra solo chi ha almeno 5 partite nella modalità, più l'utente.
- **Aspetto** (l'utente trovava la pagina "base e noiosa" e i numeri poco leggibili): tabelle ordinabili con
  ★ (il terzo clic su un'intestazione riporta l'ordine iniziale), numero di partite dentro le barre dei grafici giornalieri, grafici da mostrare o nascondere.
  Arancione = comandi, blu = dati. In Panoramica c'è la copertina del gioco (`library_hero.jpg`, chiesta dall'utente:
  "qualcosa di più iconico"), nelle altre schede gli screenshot. Le immagini di BF6 arrivano dai server di Steam e **non** vanno copiate
  nel repository: EA ammette i siti amatoriali non commerciali con la dicitura che è in fondo alla pagina, senza loghi.
- L'OCR di Windows legge bene i testi ma sbaglia i numeri (virgola letta come 1): per questo
  esiste `digits.py`. La durata resta all'OCR (i modelli delle cifre non riconoscono l'1 di quel font): su uno sfondo
  chiaro perdeva cifre ("20: 9"), quindi se non trova un tempo valido riprova sul solo bianco del testo (`white_above`).
  Il valore della specialità può avere 4 o più cifre (danni 1340): nel riquadro c'è posto fino a 8 cifre (provato con
  valori finti da 5 a 7 cifre composti dalle cifre di uno screenshot vero).
  Su uno sfondo chiaro anche testata e VICTORY/DEFEAT si leggono male: `WHITE_LEVELS` in `reader.py` sono le letture da
  provare; per la testata si tiene quella il cui titolo somiglia di più a una modalità.
  La schermata YOUR SQUAD con le armi ("F VIEW STATS" sotto le schede) non ha i numeri. Si usa lo stesso (chiesto
  dall'utente): modalità, mappa, durata, risultato, nomi e livelli; in Controlli un solo avviso (`checks.WEAPONS_VIEW`,
  riconosciuta da almeno due giocatori presenti senza numeri) finché l'utente non conferma. I numeri dell'utente
  arrivano dalla partita registrata nello stesso periodo, se è una sola (`recorder.complete_screenshots`): così non
  si conta due volte. **Lingua**: inglese e italiano. L'italiano è stato visto il 15/12 in un solo screenshot battle royale
  Quad (16:9, 2048×1152, .webp salvato dal gioco, preso durante l'animazione quindi senza totali di squadra): "TU" al
  posto di YOU, "2° POSTO" (l'OCR legge il ° come 0), "BATTLE ROYALE QUAD", quattro specialità, che si salvano con il
  nome inglese (`_ITALIAN_HIGHLIGHTS` in `reader.py`). Ancora da vedere in italiano: multiplayer (VITTORIA/SCONFITTA e i
  nomi delle modalità sono ipotesi), schermata con le armi, altre specialità. Se l'OCR non legge YOU/TU, la scheda di chi
  ha fatto lo screenshot si riconosce dal riquadro chiaro della scritta (`_brightest_badge`). "Vehicles destroyed" è
  il nome inglese supposto di "Veicoli distrutti". Nel font del gioco `I`, `l` e `1` sono uguali, quindi i nick nuovi
  possono richiedere una correzione, che poi vale anche per le partite future.
- **Trio** (15/12): lo screenshot visto è "RAPID ROYALE TRIO", 16:9 2560×1440, gioco in italiano, 3 schede centrate:
  il lettore lo leggeva già, mancava solo la modalità. Le battle royale stanno in `SQUAD_SIZE` (`columns.py`) e
  `SQUAD_SIZE` in `stats.js` (un test controlla che coincidano anche con `official.MODES`, `GraniteRapidTrio0` = Trio);
  pulsanti, Dati ufficiali, finestra di correzione e squadre li ricavano da lì, nello stesso ordine (anche questo
  controllato dal test). Il titolo si riconosce a parole intere, anche al plurale (`_battle_royale`: in inglese è
  "BATTLE ROYALE QUADS", e "SQUAD DEATHMATCH" contiene QUAD). Nei nick la Q vale O (`names._LOOKALIKES`: l'OCR perde
  la coda della Q). "Grenades thrown" è il nome inglese supposto di "Granate lanciate".
- **Partite senza l'utente** (quella Trio era di un compagno, giocata senza l'utente): l'importazione la scarta
  (`importer._import_file`) se nessun nick somiglia a quello delle Impostazioni (`names.includes`, stessa soglia di
  `NameBook`), e il file compare in Controlli → "File non usati" con il motivo. Un nick solo un po' storpiato entra e
  resta l'avviso "Il primo giocatore è …" (`checks._not_me`), da correggere. Il nickname fa parte dello stamp dei file
  scartati: cambiandolo nelle Impostazioni vengono riletti. Le partite senza l'utente importate prima del 15/12 non si
  tolgono da sole: restano con l'avviso di `_not_me`.
- La somma delle kill dei giocatori è sempre uguale alle kill di squadra: è il controllo principale.
  Serve anche per le squadre incomplete (un compagno crashato, visto il 15/12: 3 schede in una Quad): se i presenti
  fanno già il totale, i posti vuoti non sono un errore (`checks._squad_complete`).
- I nomi su uno stemma chiaro l'OCR li spezzava ("ius" "29" per un nick con il trattino basso): se la lettura non è
  una riga sola si riprova con `WHITE_LEVELS` (`reader._read_name`).
- Uno screenshot fatto troppo presto non contiene kill e danni di squadra, o contiene un totale ancora in
  crescita (animazione in corso). Per le medie `stats.js` usa il più alto fra totale letto e somma dei giocatori.
- **Doppioni**: mai fidarsi del nome del file. Prima si confronta il contenuto del file (`id` = hash),
  poi i dati letti: stessa partita se almeno 4 valori coincidono e al massimo 1 è diverso. La copia
  (anche lo screenshot di un compagno) riempie solo i dati mancanti, abbinando per nickname.
  Nel foglio una partita già scritta da un altro PC con un altro id viene riconosciuta: si adotta
  quell'id e le correzioni del foglio.
  Le doppie sfuggite all'importazione (es. riconoscibili solo dopo una correzione) si **uniscono da sole** a ogni
  aggiornamento, sul PC (`merge_duplicates`) e nel foglio (`_absorb_copies`), su richiesta dell'utente: resta la
  prima, completata con i dati della copia. Vale anche per quelle confermate a mano.
- **Nickname corretti a mano** (Controlli): restano nella tabella `renames` e valgono anche per le letture
  future. Anche qui solo i compagni con almeno 5 partite (`frequentTeammates`), su richiesta
  dell'utente: chi ha solo riempito la squadra non interessa. Due liste: da controllare e confermati (verde).
  In `renames`, `new` uguale a `old` = confermato, vuoto = da ricontrollare. Fra PC e foglio vale la modifica più recente.
- **Specialità**: scheda a parte, per il giocatore e i compagni con almeno 5 partite insieme. I valori
  esistono solo per le partite in cui il gioco ha assegnato quella specialità. Due modalità, chieste dall'utente:
  "Per giocatore" e "Confronta una specialità" (una specialità a scelta, tutti i giocatori a confronto).
- Foglio: riga 1 nascosta con le chiavi, riga 2 intestazioni. Unione a tre vie in `sheets.merge`.
  Schede: Partite (sempre la prima, la legge la pagina per gli amici), Nickname, Soprannomi, Totali ufficiali (ultima lettura
  di ogni giorno), Altre partite (quelle senza screenshot). `Code.gs` è generico: una tabella nuova si aggiunge solo in Python. Con lo script precedente
  continuano a sincronizzarsi le sole partite.
- Intestazioni in italiano corretto: "Le mie kill", "I miei assist", non "Io kill" (chiesto dall'utente).
- **Il foglio è il backup online** (chiesto dall'utente, avviso nelle Impostazioni). La sincronizzazione
  normale non scarica le partite che sono solo nel foglio: lo fa il pulsante "Ripristina le partite dal
  foglio" (`synchronize(restore=True)`), che aggiunge e non cancella.
  Nel foglio non ci sono screenshot e impostazioni: è leggibile da chi ha il link, quindi niente numeri
  dell'account. Un PC nuovo ha un altro token, quindi lo script va ricopiato nel foglio.
- **Pagina per gli amici**: online dal 14/12/2026 con GitHub Pages (ramo main, cartella /docs), attivata dall'utente perché
  il token di `gh` non ha quel permesso. Provata con il foglio vero. Ogni pubblicazione aggiorna anche lei.
  Al foglio basta la condivisione "Visualizzatore": lo script scrive con i permessi del proprietario.
- Il pulsante "Aggiorna" in alto importa gli screenshot, **non** installa le versioni nuove. Quelle arrivano all'avvio o
  con "Aggiorna all'ultima versione" nelle Impostazioni (chiesto dall'utente): installa, il programma riparte con
  `--resumed` e la pagina si ricarica quando `version.started` cambia. Anche l'icona, se trova il programma ancora attivo,
  gli chiede di aggiornarsi (`_update_running_program`): prima apriva solo la pagina e restava la versione vecchia
  (segnalato dall'utente il 14/12, causa non verificata sul suo PC).
- **Nome: BF WinMates**, sottotitolo "Good teammates, great times." (16/12, scelti dall'utente; prima "Battlefield
  Stats"). Il nome sta in `config.NAME`; la repository è `Erthie-Erthie/BF-WinMates` (rinominata dall'utente, pagina per
  gli amici `erthie-erthie.github.io/BF-WinMates/`). L'utente ha disinstallato la versione vecchia e reinstalla da zero:
  **niente codice per far funzionare le installazioni con il nome vecchio** (chiesto dall'utente). Restano `bfstats`,
  `data/bfstats.db`, schede del foglio, chiavi del browser e porta: sono nomi interni. Sottotitolo (cercato online: sotto il nome, più piccolo)
  sotto il nome in alto a sinistra, sotto il titolo del README e nell'anteprima del link (`og:description`); in
  inglese in tutte le lingue. Nome in maiuscole e minuscole, non in maiuscolo: "WinMates" = win + teammates.
- **Installazione e disinstallazione con i .bat** (16/12): l'utente ha scartato un installer vero (Inno Setup) e la firma
  con SignPath Foundation (servono licenza OSI, compilazione su GitHub Actions, reputazione, approvazione di ogni versione).
  `disinstalla.bat` è un file solo: in cima poche righe ASCII per cmd, dopo `:powershell` il resto, che PowerShell legge
  dal file stesso in UTF-8 (così può cancellare la cartella in cui si trova; `(goto) 2>nul` chiude il .bat senza
  rileggerlo). Ferma i processi avviati da `.venv` della cartella, toglie le icone del desktop che puntano lì, chiede se
  tenere screenshot (cancellati nel Cestino; mai se sono una cartella di Windows o contengono il programma; se stanno
  dentro la cartella del programma restano solo loro) e Python (quello di `pyvenv.cfg`, tolto con il `QuietUninstallString`
  del suo programma di installazione; il Python Launcher solo se non resta nessun Python). Rifiuta di partire con `.dev`.
  I .bat vanno salvati con CRLF (`tests/test_batch.py`). Provato su copie nel scratchpad, senza togliere davvero Python.
- **Le partite non si eliminano** (deciso dall'utente: sono statistiche), né dal programma né dal foglio: una
  riga tolta dal foglio viene riscritta. `deleteRows` in `Code.gs` serve solo per le copie della stessa partita.
- **Versione dello script** (chiesta dall'utente): lo script nel foglio non si può aggiornare da qui. La sua
  versione è l'hash di `Code.gs` (`sheet_client.script_version`), inclusa in ogni risposta; se è diversa compare un
  avviso in tutte le schermate (`scriptNotice` in `views/sheet.js`). Quindi **ogni** modifica a `Code.gs`, anche
  un commento, obbliga l'utente a ricopiarlo a mano: modificarlo solo se serve davvero.
- **Link del foglio**: in `sheet_id` si salva solo l'ID, ma nelle Impostazioni si vede sempre il link completo, con "Apri il
  foglio" accanto (chiesto dall'utente). Anche guida e avviso sullo script aprono il foglio (`sheetName` in `views/sheet.js`).
- tracker.gg blocca i programmi (403) e non ha un'API pubblica per BF6: c'è solo il link al profilo.
- gametools.network: la ricerca per nome non funziona. Serve solo `nucleus_id`, il numero utente EA:
  `official.find_user_id` lo ricava dall'EA ID (`userId` nei dati della pagina
  ea.com/games/battlefield/battlefield-6/player-stats/EA_ID). `persona_id` (tracker.gg) è ignorato
  dall'API e serve solo per il link. `GraniteSquad0` = Quad, `GraniteDuo0` = Duo. Stagioni 1 e 2 inaffidabili.
  Verificato il 14/12/2026: oltre ai campi usati ci sono, per stagione e modalità, danni propri, rianimazioni, avvistamenti e kill di
  squadra (`Human_Kills_Squad_total`). Non trovati: danni di squadra, livello, compagni, singole partite. La guida nelle
  Impostazioni (`screenshotGuide`, chiesta dall'utente) si basa su questo: se cambia la lettura, aggiornarla.
- **Steam**: BF6 richiede comunque un account EA, quindi la procedura è la stessa. `platform` "pc" e
  "steam" danno gli stessi dati, ma è stato provato solo con l'account dell'utente, non con uno Steam.
- **Partite senza screenshot** (chieste dall'utente per tutte le modalità): `recorder.record` confronta ogni lettura dei
  totali con la precedente (`baseline`) e salva la differenza in `other_matches`. Letture ogni 5 minuti (`Updater.watch`)
  finché il programma è aperto; quelle finite fra due letture restano sommate in una riga, che quindi può contenere più
  partite (`matches`). Si registrano **tutte**; `without_screenshot` toglie al momento dell'uso quelle con lo screenshot
  (stesso punteggio e almeno 2 fra kill/morti/assist, altrimenti modalità e orario), così vale anche per quelli importati dopo.
  Nel foglio vanno già sottratte: la colonna `screenshots` dice quante, per non toglierle due volte su un altro PC.
  Se dopo questi abbinamenti restano una sola partita registrata e un solo screenshot fatto fra le sue due letture
  (`_played_during`), sono la stessa partita anche con numeri diversi: si tiene lo screenshot (prima si contavano tutte e
  due) e in Controlli compare l'avviso con le differenze (`recorder.disagreements`, chiesto dall'utente il 15/12), finché
  l'utente non corregge i numeri o conferma la partita.
  Una crescita impossibile (più di una partita ogni 3 minuti) è una correzione della fonte e si ignora.
  - Statistiche: Quad e Duo senza screenshot contano **sempre** nella loro modalità, le altre solo con la spunta "Conta anche
    le altre modalità" (chiesta dall'utente; scelta salvata nel browser). Solo in Panoramica e Partite e solo per l'utente:
    Teammates, Specialità, posizione media e Piazzamenti usano gli screenshot. Top 3 solo nelle battle royale.
  - Non si conoscono compagni, mappa e posizione esatta (solo vittoria e top 2/3/5/10). Portal (`ModBuilderCustom0`) non
    ha il numero di partite, quindi non si può registrare. Verificato con una risposta vera il 14/12/2026, ma con la lettura
    precedente simulata: non ancora visto durante una serata di gioco.

- **Danni dei singoli giocatori** (chiesti dall'utente il 15/12, per lui e per i teammates): gli screenshot hanno solo i
  danni di squadra e l'API solo totali per account (`Dmg_Dealt_Total`), nessuna partita singola (verificato su tutti i 23
  indirizzi BF6 di gametools). `damage.py` legge nella stessa richiesta dei totali (`/bf6/multiple` accetta più `user_id`,
  le risposte si dividono per `nucleusId`, che è una stringa) l'utente e i compagni con almeno 5 partite; se fra due letture
  un giocatore ha fatto **una sola** partita Quad o Duo, la crescita è il danno di quella partita (`damage_events`). Poi
  `fill` lo scrive in `p{slot}_damage` dello screenshot con stesso nome e modalità, orario nella finestra di `recorder`
  e almeno 2 fra kill/morti/assist uguali. Solo partite future, giocate con il programma aperto.
  - Il numero EA dei compagni si cerca dal nickname (`find_user_id`, tabella `accounts`, si riprova dopo 7 giorni se non
    c'è). Il 15/12 sui dati della macchina virtuale si trovava 1 compagno su 3: uno non esiste su EA, l'altro è un account
    senza statistiche BF6 (`MISSING_STATS`, probabilmente un'altra persona). Per questo in Controlli, nella tabella "I tuoi
    teammates" (una riga per teammate con nickname, partite, soprannome e account EA, unite su richiesta dell'utente; una
    "i" su ogni colonna spiega a cosa serve, il tooltip generale è di una riga), si scrive il nome EA giusto. Verificato il 15/12 che non ci sono altre strade: la ricerca
    per nome di gametools (`/bf6/player/?name=`) non trova nessuno, nemmeno gli account trovati, e il numero di tracker.gg
    (`persona_id`) non funziona né con gametools né con ea.com. Il nome nel gioco può non essere l'account EA:
    un teammate che gioca da Steam aveva l'account con un altro nome, e quello con il nome del gioco era di un altro.
    MISSING_STATS = account esistente senza statistiche visibili: la pagina EA dà comunque lo `userId`, ma gametools
    per quel numero non ha nessun valore (né "pc" né "steam"), quindi o è un'altra persona o le statistiche sono private.
    Il nome EA giusto va chiesto al teammate (lo dice il tooltip di "Non trovato"). Gli account restano solo sul PC (non nel foglio).
  - Colonne `p{slot}_damage` in **fondo** a `COLUMNS` (`OFFICIAL_PLAYER_FIELDS`): il foglio scrive per posizione. Non sono
    fra i dati richiesti da `checks`. Nell'interfaccia: riquadro "Danni a partita" in Panoramica (solo se ce ne sono),
    colonna Danni con il numero di partite note in "Tutti i numeri dei giocatori" e "Tutte le statistiche". Non sono fra le
    voci della classifica: con pochi dati sarebbe inaffidabile.

- **Multiplayer** (scheda chiesta dall'utente il 15/12, "divisa tra le varie modalità"): la schermata "Your squad" del
  multiplayer ha le stesse schede 79 px più in basso (`MULTIPLAYER_CARD_DROP`: con 75 il nome prende il bordo dello sfondo e
  su un cielo chiaro non si legge), nessun piazzamento né totale di squadra, e in alto a destra VICTORY/DEFEAT con la durata
  (colonna `outcome`, "Vittoria"/"Sconfitta", in fondo a `COLUMNS`). Le modalità sono in `MULTIPLAYER_MODES` (Python e
  `stats.js`, un test controlla che coincidano), scritte come `recorder.mode_label`, così screenshot e partite registrate si
  uniscono. Verificati il 15/12 un King of the Hill e un Breakthrough, letti tutti tranne un nome scritto con simboli.
- **Record personali**: il gioco evidenzia con una cornice arancione un valore che è il migliore di sempre del giocatore.
  La cornice si attaccava alle cifre e il numero veniva scartato; ora `digits._whiteness` usa il canale più scuro, così
  l'arancione diventa scuro e restano solo le cifre bianche. Le cornici bianche erano già separate dalle cifre.
  - La scheda: scelta della modalità in un elenco accanto al Periodo (`filterBar` nel contesto di `main.js`; prima
    erano pulsanti nella pagina, poco intuitivi per l'utente) (Tutte o una, quelle con almeno 5 partite o con partite nel periodo), riquadri con i
    dati dell'utente nel periodo (screenshot + partite registrate) confrontati con la sua media di sempre, tabella "Le tue
    modalità" dai totali ufficiali di tutte le stagioni (`recorder.mode_totals`, dalla `baseline`; solo nel programma, non
    nella pagina per gli amici), "Le tue specialità" della modalità scelta, elenco delle partite. Niente teammates: in
    multiplayer la squadra è quasi sempre casuale.
  - In "Le tue modalità" l'utente può **nascondere** le modalità che non gli interessano (chiesto il 15/12): pulsanti
    come quelli dei grafici, scelta salvata nel browser (`hidden-modes`). Spariscono anche dalla scelta in alto; la riga
    "Tutte" e i numeri di "Tutte" le contano comunque.
  - **Kill/min e Punti/min** al posto della KDA (chiesto il 15/12, "su tracker.gg si vedono"): il tempo giocato è
    `tp_level` (secondi, c'è in ogni stagione; `tp_gm_all` solo dalla terza), salvato come `seconds` nella baseline e nelle
    partite registrate (colonna "Secondi giocati" in fondo ad Altre partite). A volte manca in una stagione: `mode_totals`
    dà anche `timed_kills`/`timed_score`, delle sole stagioni con il tempo. Le letture salvate prima non l'avevano: la prima
    partita registrata dopo l'aggiornamento ha `seconds` None. Per gli screenshot si usa la durata letta in alto a destra
    (è quella della partita, non del giocatore: chi entra a metà risulta più lento).
  - **Specialità separate** (chiesto dall'utente): la scheda Specialità conta solo le battle royale (Quad o Duo, come nel
    filtro) e lo dice; quelle del multiplayer stanno solo nella scheda Multiplayer.
  - Uno screenshot multiplayer ora sostituisce la sua partita registrata (`_subtract_screenshots` vale per ogni modalità),
    quindi con "Conta anche le altre modalità" Panoramica e Partite aggiungono anche gli screenshot multiplayer (`main.js`).
  - `importer.READER_VERSION`: quando il lettore impara schermate nuove va aumentato, così i file scartati prima vengono
    riletti una volta (lo stamp dei file scartati contiene la versione; quelli scartati prima del 15/12 non l'hanno e
    vengono riletti anche loro: la prima versione di questo controllo li saltava, segnalato dall'utente).
  - Anche i danni (`damage.py`) valgono per le modalità multiplayer.

- **Screenshot dal programma** (chiesti dall'utente il 15/12, facoltativi: spenti finché non si attivano nelle Impostazioni,
  sezione in `views/capture.js`). Tasto rapido con `RegisterHotKey` come ShareX (`hotkey.py`): Windows avvisa solo per quella
  combinazione. Un tasto da solo è permesso ma con un avviso. La combinazione si **sceglie** con i pulsanti dei
  modificatori e un elenco di tasti, non premendola: registrandola, Firefox apriva il menu con Alt e il browser
  intercetta Win e le sue scorciatoie (segnalato dall'utente con Alt + il + del tastierino). Un test controlla che i
  tasti dell'elenco siano fra quelli di `hotkey.KEYS`. Sotto la cartella le Impostazioni mostrano quanti screenshot
  contiene e quanto pesa (`importer.folder_usage`, chiesto dall'utente). Cattura dello schermo della finestra in primo piano
  (`screen.py`): prima `ImageGrab` (GDI, come ShareX, che all'utente funziona), se l'immagine è nera Windows Graphics
  Capture con i pacchetti `winrt-...Capture.Interop` e `Direct3D11.Interop` (niente COM a mano). Entrambi provati sulla
  macchina virtuale, non con il gioco a schermo intero. Lo screenshot si legge subito (`capture.judge`): due note acute =
  a posto, una bassa = da controllare (si tiene), due basse = non è la schermata di fine partita (si cancella). Se mancano
  i totali di squadra (animazione) riprova fino a 3 volte. Poi parte l'importazione normale. Insieme al suono compare
  per 3,5 secondi un avviso in alto (`toast.py`, chiesto dall'utente): finestra sempre in primo piano, trasparente ai
  clic e che non diventa mai attiva (provato sopra una finestra a schermo intero: il focus resta lì), disegnata con
  Pillow. Testi in `capture.MESSAGES`, nella lingua della pagina, che la pagina comunica al programma (`config.language`,
  `/api/language`). Prima di ogni cattura l'avviso precedente si chiude, per non finire nello screenshot. I font di
  Windows non hanno ✓ in grassetto: niente simboli nei titoli. Il tasto funziona solo finché la pagina è aperta
  (anche in secondo piano): prima il programma restava attivo senza pagina, ma l'utente non vuole programmi attivi
  a sua insaputa. Nomi con `{year} {month} {day} {week} {hour}
  {minute} {second} {number}` (`{week}` = settimana ISO con il suo anno, `{number}` = screenshot già nella cartella + 1);
  predefiniti: sottocartella settimanale, nome come quello di ShareX dell'utente, che `importer.played_at` sa leggere.
  L'esempio nella pagina rifà gli stessi calcoli in JS. Cartella predefinita: Documenti\BF WinMates
  (`config.default_screenshots_dir`, creata alla prima importazione).

## Stato (14/12/2026)

Funzionano lettura, controlli, interfaccia, correzioni e confronto ufficiale.
Verificati 9 screenshot reali: 8 in 21:9 e 1 in 16:9, tutti Quad.

Da fare:
- [ ] Il foglio contiene le partite dell'utente. Il 16/12 ha disinstallato il programma per reinstallarlo da zero
      (BF WinMates): deve rifare la procedura guidata del foglio, ricopiare lo script (token nuovo) e premere
      "Ripristina le partite dal foglio". Chiedergli se è andato tutto bene.
      Il nuovo `Code.gs` è stato eseguito solo con servizi Google simulati.
- [ ] Verificare uno screenshot **Duo** reale: finora solo simulato con due schede centrate. La Trio con un
      giocatore crashato è simulata allo stesso modo (due schede centrate), non ancora vista.
- [ ] La Quad delle 22:52 del 13/12 ha 21 kill di squadra, ma i giocatori ne sommano 46 (confermata a mano con
      il totale letto durante l'animazione): detto all'utente, può correggerla dalla scheda Partite.
- [ ] Chiedere all'utente com'è andata la prima serata con la registrazione delle partite senza screenshot.
- [ ] Screenshot dal programma: chiedere all'utente se tasto, cattura e suoni funzionano durante il gioco, anche a
      schermo intero e con l'HDR (con l'HDR le immagini potrebbero uscire sbiadite).
- [ ] Danni dei giocatori: provati solo con letture simulate. Dopo una serata di gioco controllare che arrivino e che
      corrispondano ai danni di squadra dello screenshot.
