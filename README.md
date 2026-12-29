# BF WinMates

*Good teammates, great times.*

**English** · [Italiano](#italiano)

Reads your Battlefield 6 end-of-match screenshots (REDSEC and multiplayer), saves the data to a Google Sheet
if you want, and shows the stats on a local web page.

**Free and open source** ([MIT](LICENSE) licence). Installation and setup are guided and take about 3 minutes.

- Reads 21:9 and 16:9 screenshots on your PC, with no paid services
- Keeps Quads, Duos, Trios, Ranked, Casual and multiplayer separate
- Compares your teammates' stats: who plays best, and who you play best with
- Can show a recap of the match you just finished on top of the game, next to the previous two
- Compares your results with the player's official totals
- Can give your friends a read-only page

The program is in English and Italian: you choose the language with the flag in the top right corner.

## Requirements

Windows 10 or 11, with the game in English or Italian. Python 3.10 or later is also needed: if it's missing, `install.bat` installs it.

## Installation

Four steps, about 3 minutes in all:

1. Download the latest version, [BF-WinMates.zip](https://github.com/Erthie-Erthie/BF-WinMates/releases/latest/download/BF-WinMates.zip),
   also on the [Releases](https://github.com/Erthie-Erthie/BF-WinMates/releases/latest) page.
2. **Extract the zip before installing**: right-click it, choose **Extract All...** and pick a folder you want to keep.
   Windows also opens zip files as if they were folders, but the program can't be installed from in there.
3. In the extracted folder, double-click `install.bat`, which creates the **BF WinMates** icon on your desktop and opens the program.
4. On the page that opens, go to **Settings**, choose your screenshots folder and enter your nickname.

From then on, just use the icon. The program closes by itself 30 seconds after you close the page.
If you move the folder, run `install.bat` again.

The screen to capture at the end of a match is **Your squad**, once all the numbers have appeared. New screenshots are
imported every time the program starts and with the **Refresh** button.

Date and time come from file names such as `3 - 2026-12-13 - 16h.png`. For other files, the modification date is used.

## Uninstalling

Double-click `uninstall.bat` in the program folder. It closes the program and deletes the desktop icon, the program folder and the data saved on the PC. First it asks:

- whether to keep the screenshots folder (if you delete it, it goes to the Recycle Bin);
- whether to keep Python, which other programs may need too.

Your matches stay in the Google Sheet, if you connected one.

## Updates

Every time it starts, the program checks the [Releases](https://github.com/Erthie-Erthie/BF-WinMates/releases)
for a new version and installs it by itself. Settings, matches and screenshots are left untouched. Without a connection
it starts with the version it already has. **Settings > Program version** shows the installed version, and the
**Update to the latest version** button installs a new one straight away, without closing the program.

## Google Sheet

The guided setup is in **Settings > Google Sheet** and only needs doing once. You can make corrections either in the
program or in the sheet. If the same value was changed in both, the program's value wins.

Matches can be corrected but not deleted: a row removed from the sheet is written again at the next update.

The program updates itself, the script in the sheet doesn't: when it needs replacing, a notice with the steps to
follow appears on every screen.

The sheet is also the online backup of your matches. If you change PC or lose your data:

1. Install the program on the new PC.
2. Repeat the guided setup with the same sheet, replacing the script it contains, and save.
3. Press **Restore matches from the sheet**.

Only the matches missing from the PC are added.

The sheet's tabs have Italian names:

| Tab | Contents |
|---|---|
| Partite | One row per match |
| Nickname | Confirmed or corrected nicknames, so you don't have to check them again |
| Soprannomi | The names you chose for your teammates |
| Totali ufficiali | The last value of each day, by season and mode |
| Altre partite | Your matches without a screenshot, in any mode |
| RP ranked | The Ranked RP you read in the game |

Images and settings are not stored in the sheet.

## Matches without a screenshot

With your EA user number filled in under **Settings > Official stats**, the program reads the official totals every
5 minutes and records your matches in every mode by itself: result, kills, deaths, assists and score.
Teammates, map and exact placement are only known from screenshots.

- Keep the page open while you play, even in the background. Matches finished between two readings stay
  added together in a single row.
- Quads, Duos and Trios always count in your stats. Ticking **Include other modes** in Personal Stats adds
  Conquest, Breakthrough, Solo and all the others.
- If you import the screenshot of a match that was already recorded, the screenshot is used.
- Portal matches can't be recorded: the service doesn't say how many were played.

## Aliases

In **Review > Your teammates** you can give each teammate a handier name. It replaces their nickname in all the
stats, including the friends' page. Matches keep the in-game nickname.

## Friends' page

Your stats can be published with GitHub Pages, which reads the Google Sheet in read-only mode. The sheet must be
visible to anyone with the link. The link to share appears in **Settings > Friends' page**.

## Personal data

Settings, matches and screenshots stay in the `data` folder and in the folder you chose; if you connect a Google
Sheet, your matches are copied there too. Official stats come from [gametools.network](https://gametools.network), an
unofficial service that only receives EA user numbers: yours and, if you turn on teammates' damage, theirs.
The **Find the number** button looks it up on the EA website from the account name.

Feedback sent with the button in the top right corner is anonymous: only the program version goes with the text, to a
Google form.

Fan project, not affiliated with or endorsed by Electronic Arts. Battlefield 6 images are © Electronic Arts: they are
loaded from the game's Steam page and are not included in the project.

---

## Italiano

Legge gli screenshot di fine partita di Battlefield 6 (REDSEC e multiplayer), salva i
dati in un foglio Google e mostra le statistiche in una pagina web locale.

**Gratuito e open source** (licenza [MIT](LICENSE)). Installazione e configurazione sono guidate e richiedono circa 3 minuti.

- Legge gli screenshot 21:9 e 16:9 sul tuo PC, senza servizi a pagamento
- Separa Quad, Duo e Trio, le ranked, le amatoriali e il multiplayer
- Confronta le statistiche dei compagni: chi gioca meglio e con chi giochi meglio anche tu
- Mostra sopra il gioco, se vuoi, il riepilogo della partita appena finita, a confronto con le due precedenti
- Confronta i risultati con i totali ufficiali del giocatore
- Può offrire agli amici una pagina in sola lettura

### Requisiti

Windows 10 o 11. Serve anche Python 3.10 o successivo: se manca, lo installa `install.bat`.

### Installazione e avvio

Quattro passaggi, circa 3 minuti in tutto:

1. Scarica l'ultima versione, [BF-WinMates.zip](https://github.com/Erthie-Erthie/BF-WinMates/releases/latest/download/BF-WinMates.zip),
   che si trova anche nella pagina [Releases](https://github.com/Erthie-Erthie/BF-WinMates/releases/latest).
2. **Estrai lo zip prima di installare**: clic destro sul file, **Estrai tutto...** e scegli una cartella da conservare.
   Windows apre gli zip come se fossero cartelle, ma da lì dentro il programma non si può installare.
3. Nella cartella estratta fai doppio clic su `install.bat`, che crea l'icona di **BF WinMates** sul desktop e apre il programma.
4. Nella pagina che si apre vai in **Impostazioni**, scegli la cartella degli screenshot e scrivi il tuo nickname.

Da lì in poi basta l'icona. Il programma si chiude da solo 30 secondi dopo aver chiuso la pagina.
Se sposti la cartella, esegui di nuovo `install.bat`.

La schermata di fine partita da catturare è **Your squad**, dopo che sono comparsi tutti i numeri. Gli screenshot nuovi vengono importati a ogni avvio e con il pulsante **Aggiorna**.

Data e ora si ricavano da nomi come `3 - 2026-12-13 - 16h.png`. Per gli altri file si usa la data di modifica.

### Disinstallazione

Fai doppio clic su `uninstall.bat`, nella cartella del programma (i messaggi sono in inglese: `y` sì, `n` no). Chiude il programma e cancella
l'icona sul desktop, la cartella del programma e i dati salvati sul PC. Prima chiede:

- se tenere la cartella degli screenshot (se la cancelli finisce nel Cestino);
- se tenere Python, che può servire anche ad altri programmi.

Le partite restano nel foglio Google, se è collegato.

### Aggiornamenti

A ogni avvio il programma controlla se c'è una versione nuova fra le
[Releases](https://github.com/Erthie-Erthie/BF-WinMates/releases) e la installa da solo.
Impostazioni, partite e screenshot non vengono toccati. Senza connessione parte con la
versione che ha già. In **Impostazioni > Versione del programma** si vede quella installata, e il pulsante
**Aggiorna all'ultima versione** la installa subito, senza chiudere il programma.

### Foglio Google

In **Impostazioni > Foglio Google** c'è la procedura guidata, da fare una volta sola.
Le correzioni si possono fare sia nel programma sia nel foglio. Se lo stesso
valore è stato cambiato in entrambi, vale quello del programma.

Le partite si correggono ma non si eliminano: una riga cancellata dal foglio viene
riscritta all'aggiornamento successivo.

Il programma si aggiorna da solo, lo script nel foglio no: quando va sostituito, in tutte
le schermate compare un avviso con i passaggi da seguire.

Il foglio è anche la copia di backup online delle partite. Se cambi PC o perdi i dati:

1. Installa il programma sul PC nuovo.
2. Ripeti la procedura guidata con lo stesso foglio, sostituendo lo script che contiene, e salva.
3. Premi **Ripristina le partite dal foglio**.

Vengono aggiunte solo le partite che mancano sul PC.

| Scheda del foglio | Contenuto |
|---|---|
| Partite | Una riga per partita |
| Nickname | I nickname confermati o corretti, per non doverli ricontrollare |
| Soprannomi | I nomi scelti da te per i teammates |
| Totali ufficiali | L'ultimo valore di ogni giorno, per stagione e modalità |
| Altre partite | Le tue partite senza screenshot, di ogni modalità |
| RP ranked | Gli RP delle ranked che hai letto nel gioco |

Nel foglio non ci sono le immagini e le impostazioni.

### Partite senza screenshot

Con il numero utente EA compilato in **Impostazioni > Statistiche ufficiali**, il programma legge i totali
ufficiali ogni 5 minuti e registra da solo le tue partite di ogni modalità: risultato, kill, morti, assist e
punteggio. Compagni, mappa e posizione esatta si conoscono solo dagli screenshot.

- Lascia aperta la pagina mentre giochi, anche in secondo piano. Le partite finite fra due letture restano
  sommate in una riga sola.
- Le Quad, le Duo e le Trio contano sempre nelle tue statistiche. La spunta **Conta anche le altre modalità**, in
  Personal Stats e Partite, aggiunge Conquest, Breakthrough, Solo e tutte le altre.
- Se importi lo screenshot di una partita già registrata, vale lo screenshot.
- Le partite Portal non si possono registrare: il servizio non dice quante ne sono state giocate.

### Soprannomi

In **Controlli > I tuoi teammates** puoi dare a ogni teammate un nome più comodo. Compare al posto
del nickname in tutte le statistiche, anche nella pagina per gli amici. Le partite tengono il nickname del gioco.

### Pagina per gli amici

Le statistiche possono essere pubblicate con GitHub Pages, prendendo i dati del foglio Google in sola lettura.
Il foglio deve essere visibile a chiunque abbia il link. Il link da condividere compare in **Impostazioni > Pagina per gli amici**.

### Dati personali

Impostazioni, partite e screenshot restano nella cartella `data` e nella
cartella scelta. Le statistiche ufficiali arrivano da [gametools.network](https://gametools.network), un servizio non
ufficiale a cui viene inviato solo il numero utente EA. Il pulsante **Trova il numero** lo cerca
sul sito EA a partire dal nome dell'account.

I feedback inviati dal pulsante in alto a destra sono anonimi: con il testo parte solo la versione del programma,
verso un modulo Google.

Progetto amatoriale, non affiliato a Electronic Arts né approvato da EA. Le immagini di Battlefield 6
sono © Electronic Arts: caricate dalla pagina Steam del gioco e non sono incluse nel progetto.
