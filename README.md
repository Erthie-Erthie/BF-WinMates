# BF WinMates

*Good teammates, great times.*

Legge gli screenshot di fine partita di Battlefield 6 (REDSEC e multiplayer), salva i
dati in un foglio Google e mostra le statistiche in una pagina web locale.

**Gratuito e open source** (licenza [MIT](LICENSE)). Installazione e configurazione sono guidate e richiedono circa 3 minuti.

- Legge gli screenshot 21:9 e 16:9 sul tuo PC, senza servizi a pagamento
- Separa Quad, Duo e Trio, le ranked e il multiplayer
- Confronta i compagni: chi gioca meglio e con chi giochi meglio anche tu. A richiesta, vittorie insieme e team
- Segnala dati mancanti e totali che non tornano
- Non conta mai due volte la stessa partita: le copie vengono riconosciute e unite
- Confronta i risultati con i totali ufficiali del giocatore
- Può offrire agli amici una pagina in sola lettura

## Requisiti

Windows 10 o 11. Serve anche Python 3.10 o successivo: se manca, lo installa `installa.bat`.

## Installazione e avvio

Tre passaggi, circa 3 minuti in tutto:

1. Scarica l'ultima versione, [BF-WinMates.zip](https://github.com/Erthie-Erthie/BF-WinMates/releases/latest/download/BF-WinMates.zip),
   ed estraila. Si trova anche nella pagina [Releases](https://github.com/Erthie-Erthie/BF-WinMates/releases/latest).
2. Fai doppio clic su `installa.bat`, una volta sola. Dopo circa un minuto crea l'icona
   **BF WinMates** sul desktop e apre il programma.
3. Nella pagina che si apre vai in **Impostazioni**, scegli la cartella degli screenshot e scrivi il tuo nickname.

Da lì in poi basta l'icona. Il programma si chiude da solo 30 secondi dopo aver chiuso la pagina.
Se sposti la cartella, esegui di nuovo `installa.bat`.

Gli screenshot nuovi vengono importati a ogni avvio e con il pulsante **Aggiorna**.
La schermata giusta è **Your squad**, dopo che sono comparsi tutti i numeri.

Data e ora si ricavano da nomi come `3 - 2026-12-13 - 16h.png`. Per gli altri
file si usa la data di modifica.

## Disinstallazione

Fai doppio clic su `disinstalla.bat`, nella cartella del programma. Chiude il programma e cancella
l'icona sul desktop, la cartella del programma e i dati salvati sul PC. Prima chiede:

- se tenere la cartella degli screenshot (se la cancelli finisce nel Cestino);
- se tenere Python, che può servire anche ad altri programmi.

Le partite restano nel foglio Google, se è collegato.

## Aggiornamenti

A ogni avvio il programma controlla se c'è una versione nuova fra le
[Releases](https://github.com/Erthie-Erthie/BF-WinMates/releases) e la installa da solo.
Impostazioni, partite e screenshot non vengono toccati. Senza connessione parte con la
versione che ha già. In **Impostazioni > Versione del programma** si vede quella installata, e il pulsante
**Aggiorna all'ultima versione** la installa subito, senza chiudere il programma.

## Foglio Google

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

## Partite senza screenshot

Con il numero utente EA compilato in **Impostazioni > Statistiche ufficiali**, il programma legge i totali
ufficiali ogni 5 minuti e registra da solo le tue partite di ogni modalità: risultato, kill, morti, assist e
punteggio. Compagni, mappa e posizione esatta si conoscono solo dagli screenshot.

- Lascia aperta la pagina mentre giochi, anche in secondo piano. Le partite finite fra due letture restano
  sommate in una riga sola.
- Le Quad, le Duo e le Trio contano sempre nelle tue statistiche. La spunta **Conta anche le altre modalità**, in
  Personal Stats e Partite, aggiunge Conquest, Breakthrough, Solo e tutte le altre.
- Se importi lo screenshot di una partita già registrata, vale lo screenshot.
- Le partite Portal non si possono registrare: il servizio non dice quante ne sono state giocate.

## Soprannomi

In **Controlli > I tuoi teammates** puoi dare a ogni teammate un nome più comodo. Compare al posto
del nickname in tutte le statistiche, anche nella pagina per gli amici. Le partite tengono il nickname del gioco.

## Pagina per gli amici

La cartella `docs` può essere pubblicata con GitHub Pages. Aperta con
`?sheet=ID_DEL_FOGLIO` mostra i dati del foglio in sola lettura, anche a PC
spento. Il foglio deve essere visibile a chiunque abbia il link. Quando tutto è pronto, il link
da condividere compare in **Impostazioni > Pagina per gli amici**.

## Dati personali

Impostazioni, partite e screenshot restano nella cartella `data` e nella
cartella scelta: non fanno parte di questo repository. Le statistiche ufficiali
arrivano da [gametools.network](https://gametools.network), un servizio non
ufficiale a cui viene inviato solo il numero utente EA. Il pulsante **Trova il numero** lo cerca
sul sito EA a partire dal nome dell'account. Vale anche per chi gioca da Steam.

Progetto amatoriale, non affiliato a Electronic Arts né approvato da EA. Le immagini di Battlefield 6
sono © Electronic Arts: vengono caricate dalla pagina Steam del gioco e non sono incluse nel progetto.
