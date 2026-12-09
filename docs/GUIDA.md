# Guida di KlippEye

Questa guida ti porta da una stampante con Klipper a una che puoi guardare e comandare dal telefono, con un'IA che
controlla le stampe. Non serve conoscere Linux. Ogni comando è già scritto, pronto da copiare.

I capitoli da 1 a 3 bastano per partire. Il resto serve quando ti capita il caso. Cosa fa ogni card e ogni impostazione è
in [Il pannello, pagina per pagina](FUNZIONI.md).

Le immagini mostrano la dashboard con dati di prova. *This guide is also available in English: [GUIDE.md](GUIDE.md).*

**Indice**

1. [Prima di cominciare](#1-prima-di-cominciare)
2. [Installazione](#2-installazione)
3. [Il primo avvio](#3-il-primo-avvio)
4. [La telecamera](#4-la-telecamera)
5. [Il monitor IA](#5-il-monitor-ia)
6. [Le notifiche sul telefono](#6-le-notifiche-sul-telefono)
7. [L'app Android](#7-lapp-android)
8. [Usarla fuori casa](#8-usarla-fuori-casa)
9. [Aggiornamenti](#9-aggiornamenti)
10. [Password, sicurezza e privacy](#10-password-sicurezza-e-privacy)
11. [Home Assistant e MQTT](#11-home-assistant-e-mqtt)
12. [Più di una stampante](#12-più-di-una-stampante)
13. [Quando qualcosa non va](#13-quando-qualcosa-non-va)
14. [FAQ](#14-faq)
15. [Togliere KlippEye](#15-togliere-klippeye)

Appendici: [A. Dove KlippEye tiene i suoi file](#a-dove-klippeye-tiene-i-suoi-file) · [B. Comandi del terminale](#b-comandi-del-terminale)

## 1. Prima di cominciare

Ti serve:

- una stampante con Klipper e Moonraker su un Raspberry Pi o un altro computer Linux accanto alla stampante. Non importa
  come li hai installati (un'immagine già pronta, KIAUH o a mano). Se usi già un'interfaccia web per Klipper, lasciala dov'è:
  KlippEye le sta accanto e non la cambia;
- l'accesso SSH al Raspberry, solo per l'installazione. SSH è il modo di scrivere comandi sul Raspberry dal tuo computer:
  su Windows, macOS e Linux apri un terminale e scrivi `ssh <utente>@<indirizzo del Raspberry>`;
- internet sul Raspberry, per installare e aggiornare.

Utili ma non obbligatori:

- una telecamera sulla stampante, per guardare la stampa e per il monitor IA. Se la vedi già nella tua interfaccia
  attuale, KlippEye la trova;
- un telefono per le notifiche: Android con l'app KlippEye, oppure qualsiasi telefono (anche iPhone) con l'app gratuita
  ntfy.

Cosa aggiunge da solo l'installatore, solo se manca (ti chiede la password una volta):

| Pacchetto | A cosa serve |
|---|---|
| `git` | gli aggiornamenti, e la riparazione dopo un calo di corrente |
| `python3-flask`, `python3-waitress`, `python3-requests` | il servizio KlippEye che fa funzionare la dashboard |
| `python3-numpy` | la calibrazione della telecamera e il monitor IA |
| `python3-opencv` | il monitor IA, per guardare le foto della telecamera (non viene installato con `--no-ai`) |

KlippEye funziona su Raspberry Pi OS e sulle immagini per stampanti basate su di esso (Debian 11, 12 e 13), con Python 3.7 o
più recente. Sul telefono e sul computer non si installa niente: basta il browser.

## 2. Installazione

1. Collegati al Raspberry da un terminale del tuo computer:

   ```bash
   ssh pi@192.168.1.20
   ```

   Usa il tuo utente e il tuo indirizzo. Sulle immagini già pronte per stampanti l'utente di solito è `pi`. L'indirizzo è
   quello che scrivi oggi nel browser per aprire la stampante.

2. Incolla queste righe, una alla volta, premendo Invio dopo ognuna:

   ```bash
   sudo apt update && sudo apt install -y git
   git clone https://github.com/BotuPotto/KlippEye.git ~/klippeye
   bash ~/klippeye/scripts/install.sh
   ```

   La prima riga installa `git` se manca (se c'è già, non fa danni). La seconda scarica KlippEye nella cartella `klippeye`
   del tuo utente. La terza lo installa.

3. Se il Raspberry ha nginx (il server web della maggior parte delle immagini per Klipper), l'installatore fa una domanda:
   «Make KlippEye the Raspberry's main page (http://IP, without :8085)?» (KlippEye diventa la pagina principale del
   Raspberry?). Scrivi `y` o `n`. Se non sei sicuro, rispondi `n`: KlippEye
   ha un indirizzo suo (porta 8085) e niente di quello che usi oggi si sposta. Invio sceglie la risposta in maiuscolo: sì
   alla prima installazione, poi la scelta dell'ultima volta. Senza nginx la domanda non c'è e KlippEye è sulla porta 8085.

4. Aspetta la fine. La prima volta ci vuole qualche minuto, per via di OpenCV. Ogni passo scrive `OK`. Se qualcosa non
   va compare `WARNING` o `ERROR`, con la spiegazione di cosa fare. Alla fine leggi l'indirizzo della dashboard e
   `Moonraker sees KlippEye`.

5. Apri la dashboard: scrivi nel browser `http://<indirizzo del Raspberry>`, per esempio `http://192.168.1.20`.

   Come pagina principale, KlippEye prende l'indirizzo principale del Raspberry (porta 80) e la pagina che c'era si sposta
   sulla porta **81** (o sulla prima libera dopo; l'installatore ti dice quale), per esempio `http://192.168.1.20:81`. Come
   seconda pagina, KlippEye è sulla porta **8085** (`http://192.168.1.20:8085`), che funziona sempre. Per cambiare idea
   dopo, scrivi `klippeye web main` (pagina principale) o `klippeye web restore` (seconda pagina), oppure rilancia
   l'installatore con `--web` o `--no-web`.

   Alcuni plugin di Klipper aggiungono una loro pagina al server web, per esempio un pannello su
   `http://192.168.1.20/server/...`. KlippEye tiene quelle pagine all'indirizzo principale e serve da sé il pannello di un
   plugin: se lo installi più tardi non serve rilanciare `klippeye web main`, il suo pulsante nella dashboard punta subito
   all'indirizzo principale.

L'installatore installa quello che manca e crea la cartella dei tuoi dati (`~/printer_data/klippeye`), che gli
aggiornamenti non toccano mai. Prepara due servizi che partono insieme al Raspberry, `klippeye` (la dashboard) e
`klippeye-notifier` (le notifiche), e aggiunge il comando `klippeye` al terminale. Aggiunge anche una sezione
`[update_manager klippeye]` a `moonraker.conf` (dopo averne fatto una copia) e riavvia Moonraker, a meno che non ci sia una
stampa in corso.

Puoi rilanciare l'installatore quando vuoi: ripara quello che è rotto e lascia stare il resto.

Gli aggiornamenti seguono il canale **stabile**: solo le versioni che hanno passato tutti i test automatici.
`--channel=dev` prende ogni modifica appena pubblicata (vedi [9](#9-aggiornamenti)).

Le opzioni si scrivono dopo `install.sh`:

| Opzione | Cosa fa |
|---|---|
| `--no-ai` | non installa OpenCV. Il monitor IA resta spento; rilancia l'installatore senza l'opzione per aggiungerlo dopo |
| `--no-packages` | non installa nessun pacchetto, ti dice solo cosa manca |
| `--no-moonraker` | non tocca la configurazione di Moonraker |
| `--web` | fa di KlippEye la pagina principale del Raspberry (porta 80) senza chiedere |
| `--no-web` | fa di KlippEye una seconda pagina (porta 8085) senza chiedere; se KlippEye aveva la porta 80, la pagina che c'era la riavrà |
| `--channel=dev` | installa ogni modifica appena pubblicata, invece delle versioni collaudate (vedi [9](#9-aggiornamenti)) |
| `--moonraker http://HOST:PORTA` | per un Moonraker su un altro computer, o su una porta diversa da 7125. Anche la telecamera viene letta da quel computer. L'editor della configurazione, i log, i file dell'input shaper e le macro delle funzioni della stampante leggono comunque i file di questo Raspberry, quindi funzionano solo se i file della stampante sono qui |
| `--uninstall` | toglie KlippEye, cartelle comprese (vedi [15](#15-togliere-klippeye)) |

Una seconda stampante sullo stesso Raspberry ha un KlippEye tutto suo. Dagli un nome corto, la cartella dei dati della
stampante, una porta libera e l'indirizzo del suo Moonraker:

```
bash ~/klippeye/scripts/install.sh --instance b --data ~/printer_2_data --port 8086 --moonraker http://127.0.0.1:7126
```

La sua dashboard è poi a `http://<raspberry>:8086`, le sue impostazioni in `~/printer_2_data/klippeye`, i suoi servizi
sono `klippeye-b` e `klippeye-notifier-b`, e il suo ingresso HTTPS usa di base la porta 8444. I comandi del terminale
vogliono prima `--instance b`, per esempio `klippeye --instance b status` o `klippeye --instance b uninstall`.
L'installatore permette al Moonraker di quella stampante di riavviare i due servizi ma non lo riavvia: riavvialo una volta
dalla dashboard della stampante. La porta 80 resta al KlippEye della prima stampante. La cartella del programma è in
comune e la aggiorna solo la dashboard della prima stampante. Il KlippEye della seconda vede la nuova versione entro un
minuto e si riavvia da solo, ma solo quando il suo Klipper dice che non c'è nessuna stampa in corso; durante una stampa, o
finché Moonraker non risponde, aspetta. Fino ad allora la sua dashboard può dire che la pagina è più nuova del servizio.

### Altri sistemi

L'installatore funziona anche sui sistemi basati su Arch e Fedora. Dove non c'è `apt`, installa i pacchetti che mancano con
`pacman` (Arch) o `dnf` (Fedora), con i loro nomi. Al punto 2, installa `git` con `sudo pacman -S --needed git` o
`sudo dnf install -y git` al posto della prima riga.

Il sistema deve usare systemd, perché KlippEye gira come servizio di systemd e il gestore degli aggiornamenti di Moonraker
lo riavvia così. Senza systemd l'installatore si ferma prima di cambiare qualcosa. Con un altro gestore di pacchetti si
ferma e scrive i pacchetti che servono (nomi di Debian: su molti sistemi cominciano con `python-` invece di `python3-`).
Installali a mano, poi rilancia `bash ~/klippeye/scripts/install.sh`.

## 3. Il primo avvio

La prima volta che apri la dashboard parte la **configurazione guidata**. Passa in rassegna le impostazioni importanti una
alla volta, con un paio di righe di spiegazione ciascuna:

1. **Benvenuto**: la lingua e il tema (scuro o chiaro).
2. **Nome e logo** della stampante.
3. **Telecamera**: KlippEye la prende dalle impostazioni della stampante; tu controlli di vederla.
4. **Funzioni della stampante**: cosa fanno i pulsanti che usano le tue macro (parcheggio, pulizia dell'ugello, carico del
   filamento, la luce). KlippEye le cerca da solo: controllale e premi **Va tutto bene**.
5. **Notifiche**: su questo telefono con l'app, o su qualsiasi telefono con ntfy (vedi [6](#6-le-notifiche-sul-telefono)).
6. **Monitor IA**: la chiave gratuita di un'IA online, se la vuoi, e l'apprendimento dalle tue stampe (vedi
   [5](#5-il-monitor-ia)).
7. **Indirizzi**, **Home Assistant** e **Password**: solo se ti servono. Altrimenti salta.
8. **Pronta**: cosa è fatto e cosa resta.

Ogni passo si può saltare. La rifai quando vuoi da **Impostazioni → Configurazione guidata**.

<p align="center">
  <img src="images/setup-it.jpg" alt="Il primo passo della configurazione guidata" width="300">
  &nbsp;
  <img src="images/settings-it.jpg" alt="Il menu delle impostazioni su un telefono" width="300">
</p>

### Orientarsi

- Sul telefono le pagine sono in basso: **Home** (telecamera, stampa, temperature), **Controllo** (movimenti, ventole, macro,
  console), **File**, **Config** (i file di configurazione) e **Sistema** (log, servizi, aggiornamenti). Per cambiare pagina puoi anche trascinare
  di lato.
- Sul computer le stesse cose stanno su pagine più larghe, con le schede in alto (**Dispositivo**, **Calibrazione**,
  **File**, **Config**, **Sistema**).
- **☰** in alto a sinistra apre le impostazioni. La ricerca in cima trova qualsiasi impostazione: prova a scrivere
  «password» o «scuro».
- **?** nel titolo di ogni pagina spiega quella pagina.
- Le impostazioni si salvano sul Raspberry, quindi sono uguali su ogni telefono e computer. Le poche che riguardano un solo
  dispositivo (lingua, colore, disposizione delle card) lo dicono: *su questo dispositivo*.

### La Home segue la stampante

Sul telefono la Home mostra quello che serve in quel momento. Le card si nascondono e si riordinano in **Impostazioni →
Aspetto → Card**.

- **Niente in stampa**: la telecamera, poi una card con il prossimo lavoro della coda e i tre file più recenti, ognuno con
  un pulsante **Stampa**. Chiede conferma prima di partire.
- **In stampa**: per prima la card della stampa, con l'ora di fine e il tempo che resta in cifre grandi. Le temperature dei
  riscaldatori si piegano in una riga (toccala per aprirli). Compare una card con i fattori di velocità e flusso.
- **Una stampa è appena finita**: per 30 minuti una card mostra il file e il tempo di stampa. **Com'è andata?** apre la
  domanda sulla stampa, **Stampa di nuovo** e **Raffredda** chiedono conferma, **Fatto** chiude la card. Sparisce anche
  quando parte una nuova stampa o alzi la temperatura di un riscaldatore. Una stampa annullata o fallita ha solo **Stampa di
  nuovo** e **Fatto**.
- **In pausa**: una card con **Carica**, **Scarica** e **Parcheggia**, solo se la tua stampante ha quelle funzioni. Ognuna
  chiede conferma.
- **Il monitor IA propone una pausa o un annullamento**: la telecamera va in cima e le altre card si attenuano, tranne quella
  della stampa.

Sotto la telecamera una striscia dice cosa fa il monitor IA: guarda, in pausa, non vede la stampa, spento, in attesa di una
stampa. Mentre guarda, una piccola barra mostra l'ultimo punteggio del modello locale tra i suoi segni «dubbio» e «sicuro»,
con accanto l'ultimo giudizio dell'IA online. Un tocco apre il monitor IA.

<p align="center">
  <img src="images/home-idle-it.jpg" alt="La Home senza stampa: la telecamera, la striscia dell'IA e le prossime stampe" width="260">
  &nbsp;
  <img src="images/home-done-it.jpg" alt="La Home dopo una stampa: la card di fine stampa con Com'è andata, Stampa di nuovo, Raffredda e Fatto" width="260">
  &nbsp;
  <img src="images/ai-strip-it.jpg" alt="La telecamera con la striscia dell'IA sotto, durante una stampa" width="260">
</p>

Sul computer le card che una stampa mette da parte vanno in fondo alla colonna laterale, sotto **Messe da parte per ora**. Si
possono usare lo stesso.

### Caricare i file

**File** ha un pulsante **Carica**, e puoi anche trascinare i file di stampa dal computer sulla pagina. Mentre trascini, la
card dice dove andranno i file. Ogni file ha la sua riga con una barra, la percentuale, il tempo che resta e la velocità. Si
caricano due file alla volta. Un file che fallisce resta nella sua riga con il motivo (per esempio, spazio esaurito) e un
pulsante **Riprova** che rimanda solo quel file. Lo stesso vale per i file di configurazione in **Config**.

<p align="center"><img src="images/files-it.jpg" alt="La pagina File sul computer, con il pulsante Carica" width="640"></p>

### Input shaper

**Controllo** (sul computer, **Calibrazione**) ha una card Input shaper per le stampanti con un accelerometro. **Misura X** e
**Misura Y** lanciano il test delle risonanze di Klipper e disegnano le vibrazioni a ogni frequenza. Scegli uno shaper nella
tabella e **Salva** lo scrive in `printer.cfg` e lo applica subito: il tipo, la frequenza e il rapporto di smorzamento, tutti
nella stessa sezione `[input_shaper]`. Lo smorzamento salvato è quello con cui gli shaper sono stati calcolati: 0,1 per il
risultato di Klipper, oppure quello misurato sulla curva.

Se Shake&Tune è installato, un selettore in cima alla card ti fa scegliere lo strumento che misura: **Klipper** o
**Shake&Tune**. La scelta resta su questo dispositivo. La freccia accanto a **Misura X** apre le impostazioni dello
strumento (per Shake&Tune: frequenza iniziale e finale, velocità di scansione, accelerazione per Hz, velocità negli angoli,
smussatura massima e altezza di misura); quello che lasci vuoto è il valore predefinito dello strumento. Dopo una prova con
Shake&Tune la card mostra il suo grafico per l'asse e i suoi consigli come scelte (per poche vibrazioni, per le prestazioni).
Shake&Tune dice i suoi numeri solo nella console di Klipper, quindi KlippEye li conserva: un risultato resta qui anche dopo
il riavvio di Klipper. Una misura viene rifiutata durante una stampa o una pausa e mentre ne gira un'altra. Un ospite può
guardare ma non misurare né salvare.

Se Wobblescope è installato e la sua pagina viene trovata, il selettore ha un terzo strumento, **Wobblescope**. Registra la
prova con uno o più accelerometri insieme. Sotto il selettore spunti i chip che registrano (tutti, di base), scegli
**Scansione** o **Impulso**, e la freccia accanto a **Misura X** apre frequenza iniziale e finale, velocità di scansione e
accelerazione per Hz. La finestra dice che la testa si muove e la stampante vibra; la stampante deve avere già fatto
l'homing. Mentre la prova gira la card la mostra con un **Arresto di emergenza** (ferma Klipper come il pulsante di arresto
di emergenza, quindi dopo serve riavviare il firmware). KlippEye non sa analizzare una prova: l'analisi si fa nella pagina di
Wobblescope. Quando la prova finisce, **Analizza in Wobblescope** apre quella pagina; analizza la prova e salva lì il
risultato. Il risultato compare poi nell'elenco **Risultato salvato**, disegnato con lo stesso grafico, con i suoi consigli
come scelte (per poche vibrazioni, per le prestazioni) e **Salva**, che scrive tipo, frequenza e smorzamento come gli altri
strumenti. Se Wobblescope non risponde, la card lo dice in una riga e gli altri strumenti continuano a funzionare.

### Correzione di fase

Se la tua stampante usa il plugin klipper-phase-correction, **Controllo** (sul computer, **Calibrazione**) ha una card Correzione
di fase. Dice se la correzione è attiva e su quanti motori. Un motore spento mostra accanto a sé il motivo dato dal plugin.
**Attiva** e **Spegni** chiedono conferma e sono bloccati durante una stampa o una misura. Finché non c'è una calibrazione
salvata la card lo dice e non ha interruttore. Se la pagina del pannello viene trovata, un pulsante la apre: lì si calibra. La
card legge il plugin quando si apre e dopo il riavvio di Klipper. Un ospite può guardare ma non cambiare.

**Calibra** e **Verifica** aprono una finestra con le impostazioni, già riempite con i valori della stampante: viene inviato
solo ciò che cambi. *Motore* è tutti o uno. *Numero di punti* va da 2 a 15. *Velocità minima del
motore* serve se non stampi mai piano: alzala e la prova dura meno. *Velocità massima di prova* non può superare ciò che il
limite della testa permette: il suggerimento sotto il campo dice quanto. Se lasci vuoti i tre campi il plugin usa le sue
velocità predefinite, elencate sotto i campi. Sono velocità del motore, in accelerazione e nei
movimenti in diagonale un motore va più piano della testa, e sotto il punto più basso la correzione mantiene i valori più
bassi misurati. *Limite di velocità della testa* limita la velocità massima. Calibra ha anche l'altezza Z, l'accelerazione,
l'accelerometro (se sono due o più) e il modello; **Verifica alla fine** esegue la verifica dopo una buona calibrazione.
Verifica ha le ripetizioni e la scansione fine, che ha un intervallo suo. La finestra mostra il tempo stimato. **Avvia**
chiede conferma, perché tutto il piatto deve essere libero, e fa l'homing se la stampante non lo ha fatto. Mentre va, la card
mostra il punto, la velocità e il tempo rimasto, entro circa un secondo anche se la prova è partita dalla console o dal
pannello del plugin, e **Ferma dopo questo punto** la interrompe. Durante una stampa non parte
nulla.

**Rapporti.** Sotto i pulsanti la card mostra cosa ha trovato l'ultima verifica del plugin per ogni motore: la variazione
della vibrazione del motore con il suo intervallo, per esempio «Vibrazione del motore −84 % (da −88 a −80)», la variazione di
tutte le vibrazioni e la velocità a cui la correzione ha aiutato meno. Un grafico disegna la vibrazione a ogni velocità con la
correzione spenta e accesa; la fascia colorata è l'intervallo del risultato. **Apri l'immagine** mostra il grafico del plugin.
«Tabelle precedenti» vuol dire che la correzione è stata calibrata di nuovo dopo quel rapporto, che descrive quindi tabelle non
più caricate. Una calibrazione più recente di ogni verifica dice «stima, non verificata»: esegui Verifica per misurarla. I
rapporti si leggono quando la card si apre e quando una misura finisce.

## 4. La telecamera

Se la stampante mostra già una telecamera in un'altra interfaccia, KlippEye la usa: **Impostazioni → Telecamera → Importa
dalla stampante** prende le telecamere che Moonraker conosce.

Il monitor IA non usa il video: scatta una foto alla volta (lo *snapshot*). Per controllare che la riceva, apri
**Impostazioni → Telecamera → Snapshot (foto singola) → Prova: scatta una foto**. Vedi la foto esattamente come la riceve il
Raspberry. Con crowsnest, il programma della telecamera più usato sulle stampanti Klipper, l'indirizzo si trova da solo. Con
un'altra telecamera, scrivi lì l'indirizzo della sua foto singola.

Con più telecamere, la card della telecamera ha un menu per scegliere quale guardare. Il monitor IA guarda sempre quella di
**Impostazioni → Telecamera**.

Con due o più telecamere, **Tutte le telecamere** nel menu della card (i tre puntini, oppure il nome della telecamera sul computer) le mostra tutte insieme: una sotto l'altra su un telefono, due affiancate su un computer. Ognuna è un'immagine che si aggiorna al massimo cinque volte al secondo, per non affaticare il Raspberry. Tocca una telecamera per guardare solo quella. La scelta resta su questo dispositivo.

Se la telecamera resta nera, controlla metodo e indirizzo in **Impostazioni → Telecamera**, oppure premi di nuovo *Importa
dalla stampante*. Se apri KlippEye da fuori casa, vedi il capitolo [8](#8-usarla-fuori-casa).

## 5. Il monitor IA

Il monitor funziona appena KlippEye è installato: il modello locale non vuole né chiavi né internet. Una chiave gratuita
per un'IA online è facoltativa e rende più precisi i giudizi. La pausa e l'annullamento automatici restano spenti finché non
li accendi tu.

### Come funziona

Durante una stampa KlippEye guarda la telecamera ogni pochi secondi, sul Raspberry stesso. Ogni foto la guardano in due:

- un rilevamento del movimento (OpenCV), che si accorge quando qualcosa sul piatto cambia e resta cambiato (senza badare
  alla luce e alla testina che passa);
- un modello locale, una piccola IA per immagini addestrata su foto di stampe fallite, che arriva con KlippEye e funziona
  senza internet. Ogni 15 secondi valuta quanto è probabile che la foto mostri una stampa fallita. Guarda la foto intera
  e, con la telecamera calibrata, più da vicino il pezzo.

I due si aiutano. Quando OpenCV vede un cambiamento, il modello locale guarda subito, più da vicino quel punto, e continua
a guardarlo per cinque minuti. Quando il modello locale ha un dubbio, OpenCV dà l'allarme prima per un minuto.

Nel pannello del monitoraggio IA (tocca il badge **AI**) ognuno ha il suo riquadro, con l'ultimo punteggio e il massimo
della stampa. Il punteggio di OpenCV torna a 0% quando un cambiamento smette di cambiare: un pezzo staccato che resta fermo
diventa parte del suo sfondo. È normale, ed è per questo che il modello locale continua a tenerlo d'occhio. **Prova adesso
il modello locale** valuta la foto della telecamera in quel momento: metti qualcosa davanti alla telecamera e guarda se lo
riconosce.

#### Impara dai falsi allarmi

Segna un allarme come *Falso allarme* (sulla scheda della stampa o nell'elenco degli
allarmi) e il modello locale si ricorda quella scena: una foto simile, con un voto non molto più alto, non conta più come
dubbio o come certezza, quindi niente allarme, niente pausa e niente domanda all'IA online. Quando l'IA online non trova
niente dove il modello locale aveva un dubbio, la scena viene ricordata per qualche ora. Quello che ha imparato è salvato a
parte dalle registrazioni (cancellarle non fa dimenticare niente) e resta anche con un modello locale nuovo. *Problema
reale* sullo stesso allarme dimentica la scena; **Impostazioni → Monitor IA → Modello locale → Dimentica i falsi allarmi
imparati** li dimentica tutti.

#### Lo spurgo viene nascosto

Con la telecamera calibrata, KlippEye confronta il piatto quando parte la stampa con il
piatto quando comincia la stampa vera. Quello che è comparso fuori dai pezzi (una linea di spurgo, anche quella adattiva
accanto all'area di stampa, un blob) viene coperto con il piatto vuoto prima che il modello locale guardi, e OpenCV lo
ignora.

#### Aspetta la stampa vera

Il monitor comincia a controllare solo quando l'ugello è alla sua temperatura, la stampa è
avanzata almeno del 2% e sono passati 90 secondi dall'inizio. Il riscaldamento, la mesh e una linea di spurgo nello start
gcode vengono prima, quindi non vengono giudicati. Se il tuo start gcode è lungo, alza **Attesa dopo l'inizio della
stampa** e **Avanzamento minimo** (**Regolazioni fini → Quando comincia a controllare**).

Cosa succede dopo dipende dalla tua scelta in **Impostazioni → Monitor IA → Il servizio IA → Chi giudica le foto**:

- **IA online e modello locale** (consigliato): quando il modello locale ha un dubbio, o è sicuro che ci sia un
  problema, la foto va a un'IA online (Google Gemini, Groq, OpenAI e altre) che dà l'ultima parola. È più precisa, e con
  una chiave gratuita non costa niente. Partono solo le foto di un allarme, mai tutta la stampa.
- **Solo il modello locale**: nessuna foto esce dal Raspberry. Decide da solo il modello locale: quando è sicuro per tre
  sguardi di fila, propone una pausa.

<p align="center"><img src="images/ai-service-it.jpg" alt="Impostazioni, Monitor IA, Il servizio IA: chi giudica le foto" width="340"></p>

L'indicatore **IA** in alto nella dashboard ti dice come va: grigio senza stampa, verde se è tutto a posto, arancione o rosso
con un allarme. Toccalo per vedere l'ultima foto e il giudizio dell'IA.

### Una chiave gratuita per l'IA online

Serve solo con *IA online e modello locale*. Google Gemini e Groq hanno un piano gratuito; guarda la pagina di ogni servizio
per i limiti di adesso, perché cambiano.

1. Apri **Impostazioni → Monitor IA → Il servizio IA**.
2. In *Chiavi dei servizi IA* tocca **Ottieni una chiave** accanto al servizio (Google Gemini va bene per cominciare).
   Per prime compaiono Groq, Gemini, OpenAI e Anthropic, con i servizi che usi già. **Altri servizi** elenca Mistral,
   OpenRouter, Meta, Together, Fireworks e uno *personalizzato* per qualsiasi servizio che parla il formato OpenAI.
3. Accedi al sito del servizio, crea una chiave e copiala.
4. Incollala in KlippEye e salva. La pagina mostra solo gli ultimi 4 caratteri.
5. Scegli il modello: *Predefinito* è uno che KlippEye sa che funziona. Al monitor serve un modello che *vede le immagini*
   (sono in cima all'elenco).

La chiave resta sul Raspberry, in un file che può leggere solo il servizio KlippEye. I piani gratuiti hanno un limite al
giorno: quando è finito, KlippEye aspetta che il servizio lo permetta di nuovo. Per non lasciare scoperto il monitor nel
frattempo, aggiungi fino a tre **Servizi di riserva** nella stessa pagina.

### Cosa fa quando vede un problema

In **Quando vede un problema** (stessa pagina) scegli:

- **Fiducia minima dell'IA**: quanto deve essere sicura l'IA online. 70% è un buon inizio. Se ti disturba con problemi
  dubbi, alzala all'80%. Sopra l'85% può lasciar correre un guasto vero;
- quali difetti contano: spaghetti, piatto vuoto (il pezzo si è staccato), layer spostati, warping;
- **Controlli di fila**: quanti giudizi di fila devono essere d'accordo prima di avvisarti;
- **Metti in pausa da solo** e **Annulla da solo**: all'inizio sono spenti tutti e due. L'IA può sbagliare e una stampa
  annullata non si riprende, quindi comincia con le sole notifiche e accendi la pausa quando ti fidi. Agiscono sul giudizio
  dell'IA online.

Prima di mettere in pausa o annullare, l'IA guarda due volte. 40 secondi dopo le si chiede di nuovo su una foto nuova, e
la stampa si ferma solo se vede di nuovo il problema. Un riflesso o la testina che passa sono spariti nel frattempo; un
guasto vero è ancora lì.

- Con un servizio di riserva, la seconda occhiata va all'altro servizio, come secondo parere. Se la sua risposta non si
  legge, si chiede al successivo.
- Se il secondo parere non vede niente ma il modello locale è sicuro del guasto su quella stessa foto nuova, lo stop resta.
- Se la stampa finisce durante l'attesa, non si ferma niente.
- Il giudizio «piatto vuoto» (il pezzo si è staccato) è il più facile da sbagliare. Conta solo se l'IA ha visto il pezzo
  nella foto di prima e lo vede sparito in quella nuova, ne è sicura almeno all'85%, la stampa è già alta 2 mm e il pezzo
  misura almeno 2 cm.
- All'IA viene detto quanto è grande il pezzo e, con la telecamera calibrata, dove dovrebbe trovarsi nell'immagine. Finché
  la testina sta davanti al pezzo l'IA non viene interpellata: si aspetta che si sposti.

#### Il modello locale da solo

Finché l'IA online risponde, il giudizio del solo modello locale non mette mai in pausa né
annulla: ricevi la notifica e la stampa continua. Il modello locale giudica da solo in due casi: l'IA online è spenta (*Solo
il modello locale*), oppure nessun servizio della tua catena può rispondere (niente chiave, limite del giorno finito). Allora
tre sguardi «sicuro» di fila valgono come un giudizio, e la pausa e l'annullamento automatici lo trattano come quello
dell'IA online: agiscono se li hai accesi, altrimenti ti avvisano e basta.

#### Quando il monitor non vede

Se la telecamera o Moonraker restano mute per 3 minuti durante una stampa, la striscia
dell'IA lo dice e il telefono riceve una notifica. Ne riceve un'altra quando il monitor torna a vedere. Per questo non si
mette in pausa niente.

Quando l'IA dà un allarme, la card della stampa ti chiede: **Problema reale**, **Falso allarme** o **Ignora**. La tua
risposta chiude l'allarme e aiuta a misurare il monitor.

<p align="center"><img src="images/ai-alarm-it.jpg" alt="La card della stampa chiede se l'allarme dell'IA è un problema reale" width="340"></p>

### Quanto è attento

**Impostazioni → Monitor IA → Soglie del monitor** comincia con una scelta che regola insieme OpenCV e il modello locale:

- **Pochi falsi allarmi**: solo problemi chiari, un piccolo difetto può essere notato tardi;
- **Equilibrato** (consigliato): un buon equilibrio tra notare presto i problemi ed evitare i falsi allarmi;
- **Nota di più**: i problemi vengono notati prima, con più falsi allarmi (l'IA online, se la usi, ne filtra molti).

Ogni numero è in **Regolazioni fini**, raggruppato per quello che fa. Se ne cambi uno a mano la scelta diventa
*Personalizzato*; scegli di nuovo un livello per rimetterli in accordo. I numeri del modello locale compaiono solo quando
un modello locale è in uso, e *In dubbio da* resta sempre sotto *Sicuro da*.

### Calibrare la telecamera (consigliato)

Senza calibrazione il monitor guarda solo la fascia esterna di un rettangolo dell'immagine, lontano dal pezzo. Con la
calibrazione sa dove appare nell'immagine ogni punto della stampante: guarda **tutto il piatto tranne dove ci sono i pezzi**,
e lascia fuori testina e gantry, che sono la causa principale dei falsi allarmi. Ci vuole circa un quarto d'ora, una volta
sola; si rifà solo se sposti la telecamera.

Prima di cominciare: piatto pulito, la luce come durante le stampe, stampante ferma. Durante la calibrazione la stampante si
muove da sola: tieni le mani lontane.

1. Apri **Impostazioni → Monitor IA → Calibrazione della telecamera**.
2. **Come si muove l'asse Z?** Il piatto (la maggior parte delle CoreXY) o la testina. KlippEye propone la risposta leggendo
   la tua configurazione. Le stampanti con il piatto che va avanti e indietro (bed slinger) non sono ancora supportate.
3. Fai l'**homing** della stampante.
4. **I segni** (solo quando Z muove il piatto). Con il piatto che si muove, la punta dell'ugello è sempre alla stessa
   altezza, quindi a KlippEye servono punti a una seconda altezza: sei segni sul piatto. Il modo veloce è **Crea le 6
   gocce**: la stampante deposita sei gocce di filamento (le temperature le scegli tu). L'altro modo è **Scarica i segni
   (STL)**, sei piccole piramidi già messe al posto giusto per il tuo piatto: stampale con le tue impostazioni di sempre e
   lasciale sul piatto, poi scegli il G-code che hai stampato e **Leggi i segni da questo file**. Lascia i segni dove sono
   finché la calibrazione non è salvata.
5. I 12 punti. Per ognuno premi **Vai al punto**, tocca l'immagine dove sta il punto, toccalo di nuovo con precisione
   nella vista ingrandita e premi **Tieni questo punto**. La pagina mostra un piccolo disegno di cosa toccare: la punta
   dell'ugello, oppure la cima di un segno (per una goccia, il suo centro).
   **Trovare i punti da solo:** tocca a mano l'ugello in un punto, poi premi **Trova l'ugello da solo negli altri punti**.
   La stampante va a ogni punto e sposta per un attimo la testina di lato. Un punto che non trova resta da toccare a te. I
   numeri blu sono trovati ma non ancora controllati.
6. **Calcola la calibrazione.** Un buon risultato ha un errore di pochi pixel; i punti in rosso sono stati toccati nel posto
   sbagliato: rifai solo quelli. Poi **Salva la calibrazione** (e togli i segni dal piatto, se li hai usati).
7. Testina e gantry: l'immagine dal vivo li mostra contornati in viola e arancione. Trascina i pallini (o usa − e +) in
   modo che i contorni li coprano con un po' di margine.
8. **Area del piatto**: il contorno tratteggiato è il piatto che il monitor sorveglia. KlippEye lo ricava dalla mesh del
   piatto (un po' più largo), oppure usa la corsa della testina se la mesh non c'è. Se comprende qualcosa che non è il
   piatto (cestino dello spurgo, spazzolino, telaio), sposta i bordi con − e +: i cambiamenti lì non sono problemi.
   Puoi anche trascinare i pallini ai suoi angoli sull'immagine dal vivo.

Ogni dieci minuti KlippEye controlla che la telecamera non si sia spostata, guardando solo ciò che resta fermo
nell'immagine (telaio, bordi del piatto) e mai l'ugello. Uno spostamento piccolo (fino a circa il 5% dell'immagine) viene
ricontrollato un minuto dopo e, quando tre controlli di fila sono d'accordo, corretto da solo: la pagina dice di quanto, e
**Non fidarti** annulla la correzione. La calibrazione in sé non viene mai cambiata. Dopo uno spostamento più grande la pagina
chiede di ricalibrare, e fino ad allora il monitor non usa la calibrazione.

### Insegnargli com'è la tua stampante

A fine stampa una card chiede **Com'è andata la stampa?**. Rispondi *Andata bene* oppure *C'era un problema* (con il momento
in cui è comparso): ci vuole un secondo. Con **Impara dalle stampe di questa stampante** acceso (Impostazioni → Monitor IA →
Modello locale), il modello locale usa le tue risposte per imparare com'è la tua stampante. Impara sul Raspberry, e le foto
non escono mai da lì. Comincia a contare quando ha almeno 5 foto di stampe fallite e 20 di stampe riuscite. Una piccola
copia di ogni foto che diventa un esempio viene salvata a parte, anche con l'interruttore spento: cancellare le
registrazioni, o le risposte più vecchie che se ne vanno (si tengono le ultime 60 stampe), non toglie niente a quello che
impara.

### Misurarlo

Per sapere se un cambio delle impostazioni aiuta davvero, **Impostazioni → Monitor IA → Registrazioni → Registra le stampe**
tiene le foto che il monitor ha guardato (circa 150 MB per una stampa di quattro ore; le più vecchie si cancellano quando lo
spazio è pieno). Dopo una stampa, digli se è andata bene o da quale foto è fallita. **Misura adesso** fa girare di nuovo il
monitor su quelle stampe e ti dice quanti allarmi all'ora avresti, quanti erano falsi e se ogni guasto è stato preso.
**Scegli più registrazioni da eliminare**, sotto *Stampe registrate*, ne elimina tante insieme.

### Se non si comporta bene

| Cosa succede | Cosa provare |
|---|---|
| allarmi quando passa la testina | calibra la telecamera; controlla il contorno di testina e gantry; in *Soglie del monitor* scegli *Pochi falsi allarmi* |
| il modello locale dà voti alti a una stampa riuscita (spaghetti) | segna i suoi allarmi *Falso allarme*: impara la scena; calibra la telecamera così lo spurgo viene nascosto |
| OpenCV segna 0% con un guasto evidente | normale quando il guasto smette di muoversi: guarda il *massimo* e il riquadro del modello locale, oppure premi *Prova adesso il modello locale* |
| allarmi quando cambia la luce | sistema l'esposizione della telecamera; attenua un LED troppo forte; lascia il cambio di luce a 30 |
| l'IA segnala problemi dubbi | alza *Fiducia minima dell'IA* dal 70% all'80% |
| un guasto vero passa inosservato | calibra la telecamera; in *Soglie del monitor* scegli *Nota di più*; in *Registrazioni* guarda gli allarmi: uno arancione vuol dire che la fiducia era troppo alta |
| la striscia dice «nessuna immagine dalla telecamera» | l'indirizzo dello snapshot non risponde: **Impostazioni → Telecamera → Snapshot → Prova: scatta una foto** |
| "AI error 429" su un allarme | il servizio online rifiuta altre richieste (il suo limite al minuto o al giorno). Alza *Pausa tra due analisi dell'IA*, spegni *Manda all'IA anche la foto di prima*, aggiungi un servizio di riserva, oppure usa *Solo il modello locale* |
| il monitor non chiama mai l'IA | controlla la chiave e il modello; controlla che OpenCV sia installato (`sudo apt install python3-opencv`) e che *Monitor attivo* sia acceso |

## 6. Le notifiche sul telefono

KlippEye avvisa il telefono quando una stampa finisce, si ferma per un errore, va in pausa, resta senza
filamento, quando l'IA vede un problema, quando finisce una prova della correzione di fase o il plugin spegne un motore, o quando il monitor IA non riesce a vedere la stampa per 3 minuti (la camera o
Moonraker non risponde). Le notifiche viaggiano con [ntfy](https://ntfy.sh), un servizio gratuito
senza account e senza chiavi: KlippEye crea un indirizzo privato che conoscono solo i tuoi telefoni. Possono arrivare
anche su Telegram, Discord, e-mail, Pushover o Gotify.

### Con l'app KlippEye (Android)

La prima volta che apri l'app, ti chiede se ricevere le notifiche su questo telefono. Tocca **Imposta** e segui i cinque
passi (li trovi anche in **Impostazioni → Notifiche → Questo telefono**):

1. **Consenti le notifiche** nella finestra di Android.
2. **Crea l'indirizzo privato sul Raspberry** (un tocco).
3. **Ricevi su questo telefono**. L'app resta in ascolto anche quando è chiusa e dopo il riavvio del telefono. Una piccola
   notifica fissa mostra che è in ascolto: tienila premuta per nasconderla.
4. **Lascia KlippEye sveglia**: permetti all'app di funzionare senza limiti di batteria. Altrimenti Android la addormenta e
   le notifiche arrivano in ritardo.
5. **Controlla che arrivi**: KlippEye manda una prova e la pagina conferma quando arriva sul telefono.

### Con l'app ntfy (iPhone e altri telefoni)

1. Installa l'app gratuita **ntfy** (App Store, Google Play o F-Droid).
2. In KlippEye apri **Impostazioni → Notifiche** e, in *Altri telefoni*, inquadra il codice QR con la fotocamera del
   telefono. Dal telefono stesso basta toccare *Apri nell'app ntfy*.
3. Manda una notifica di prova.

Più telefoni possono inquadrare lo stesso codice. Chi ha l'indirizzo può leggere le tue notifiche, quindi non condividere il
codice. Se dovesse sfuggire, **Nuovo indirizzo** ne crea un altro (i telefoni con ntfy devono inquadrarlo di nuovo).

### Telegram, Discord, e-mail, Pushover, Gotify

Se usi già uno di questi, KlippEye può scrivere anche lì, insieme a ntfy o al suo posto. Apri **Impostazioni →
Notifiche**, tocca **Altri servizi**, apri il servizio, compila i suoi campi e tocca **Salva**, poi **Invia una prova**.
Telegram, Discord, Pushover e l'e-mail ricevono anche una foto dalla camera. Cosa chiede ognuno:

- **Telegram**: in Telegram scrivi a @BotFather, manda `/newbot` e copia il token che ti dà. Manda un messaggio al tuo
  nuovo bot, poi chiedi il tuo chat ID a @userinfobot.
- **Discord**: nel tuo server, modifica un canale → *Integrazioni* → *Webhook* → *Nuovo webhook* → *Copia URL webhook*.
- **E-mail**: il server della posta in uscita (SMTP) del tuo account, la sua porta (di solito 587 con STARTTLS o 465 con
  SSL/TLS), nome utente e password, e l'indirizzo a cui scrivere. Gmail e Outlook vogliono una password per le app, che
  si crea nelle impostazioni di sicurezza dell'account.
- **Pushover**: la tua user key è nella pagina iniziale di Pushover dopo l'accesso; in *Create an Application* ottieni il
  token dell'applicazione.
- **Gotify**: sul tuo server Gotify, *Apps* → *Create Application*, poi copia il suo token. L'indirizzo del server è
  quello che apri nel browser.

I token e la password restano sul Raspberry: la pagina mostra solo che ce n'è uno salvato. **Rimuovi** cancella un servizio.

<p align="center"><img src="images/notifications-it.jpg" alt="Impostazioni, Notifiche su un computer" width="720"></p>

### Scegliere cosa arriva

In **Impostazioni → Notifiche** scegli quali notifiche arrivano e in che lingua. Sotto ognuna, *Cambia il testo* ti fa
scrivere il tuo, con le parole tra graffe riempite al momento dell'invio: `{file}`, `{progress}`, `{remaining}`, `{layer}`,
`{message}` (il motivo di un errore secondo Klipper) e altre.

**Le tue notifiche** ne aggiunge altre: *Stampa avviata*, *Avanzamento raggiunto*, *Manca poco*, *Layer raggiunto*, *Una
riga nella console* (parole che le tue macro scrivono con `M118` o `RESPOND`), *Temperatura raggiunta*. Ognuna si può segnare
come *Importante*, per farla arrivare come un allarme.

Se non arriva niente, sul Raspberry `klippeye notify check` elenca cosa manca e `klippeye notify test` manda una prova.

## 7. L'app Android

L'app mostra la dashboard a schermo intero, riceve le notifiche, scarica i file e si aggiorna da sola.

- Per installarla, dal telefono apri la dashboard nel browser → **Impostazioni → Aggiornamenti → App Android → Scarica
  l'app**. Apri il file scaricato e permetti l'installazione di app da questa fonte.
- Al primo avvio chiede l'indirizzo del Raspberry (quello che scrivi nel browser, per esempio `192.168.1.20`) e, se usi una
  VPN, l'indirizzo da usare fuori casa. Li cambi poi in **Impostazioni → Indirizzi**.
- Quando c'è un'app nuova, **Impostazioni → Aggiornamenti → App Android → Aggiorna l'app**. Android chiede sempre di
  confermare.
- Il tasto **indietro** del telefono chiude la finestra aperta o torna alla pagina precedente. I link ad altri siti si aprono
  nel browser.
- La pagina di un plugin su un'altra porta dello stesso Raspberry (per esempio Wobblescope su `:7140`) si apre nella
  finestra dell'app, non nel browser; il tasto indietro riporta alla dashboard.

Se Android rifiuta di installare un aggiornamento, permetti *Installa app sconosciute* per KlippEye. Sui telefoni Samsung
l'*Auto Blocker* deve essere spento (Impostazioni → Sicurezza e privacy → Auto Blocker).

### Aggiungere alla schermata Home (iPhone, o Android senza l'app)

La dashboard può stare nella schermata Home con la sua icona e aprirsi a schermo intero, senza le barre del browser.

- iPhone: apri la dashboard in Safari, tocca **Condividi**, poi **Aggiungi alla schermata Home**.
- Android: aprila in Chrome, tocca il menu **⋮**, poi **Aggiungi a schermata Home** (oppure **Installa app**).

Resta la pagina web: serve che il Raspberry sia raggiungibile, quindi fuori casa serve la VPN come nel browser. Su iPhone
non invia notifiche: per quelle usa l'app ntfy (sezione 6).

## 8. Usarla fuori casa

KlippEye è pensata per la rete di casa. **Non aprire mai le sue porte (80, 443, 8085) su internet dal router.** Per
raggiungere la stampante da fuori usa una VPN, una rete privata tra i tuoi dispositivi: ZeroTier e Tailscale sono gratuiti
per l'uso in casa e si configurano in pochi minuti.

**Impostazioni → Indirizzi → Da fuori casa con ZeroTier: la guida** ti accompagna con ZeroTier in sei passi, con i comandi da
copiare. Poi scrivi in **Impostazioni → Indirizzi** l'indirizzo del Raspberry nella rete di casa e quello nella VPN. L'app li
prova a turno, e la telecamera usa quello giusto.

## 9. Aggiornamenti

**Impostazioni → Aggiornamenti → Controlla se c'è una versione nuova → Aggiorna KlippEye.** Il servizio si riavvia per
qualche secondo e la pagina si ricarica da sola. Impostazioni, chiavi e notifiche restano come sono. Durante una stampa il
pulsante è disattivato.

<p align="center"><img src="images/updates-it.jpg" alt="Impostazioni, Aggiornamenti" width="300"></p>

Una volta al giorno (mai durante una stampa) la dashboard chiede a Moonraker se KlippEye, Klipper, Moonraker o gli altri
programmi hanno versioni nuove. Se sì, compare un numero sulla scheda **Sistema**. Non si installa niente senza di te.

Il canale degli aggiornamenti (stessa pagina):

- **Versioni stabili** (la scelta di partenza): solo le versioni che hanno passato tutti i test automatici;
- **Ogni modifica**: ogni modifica appena pubblicata, per chi vuole provare prima le novità.

| Se… | allora… |
|---|---|
| la versione nuova non va come speravi | **Torna alla versione precedente**, nella stessa pagina |
| la pagina dice che i file del programma sono stati cambiati a mano | **Ripristina i file del programma** (le tue impostazioni non si toccano) |
| la dashboard non si apre proprio | sul Raspberry: `klippeye update --force` rimette il programma com'è su GitHub |

## 10. Password, sicurezza e privacy

**Password** (facoltativa): **Impostazioni → Accesso**, scrivila due volte, **Attiva la password**. Il dispositivo che stai
usando resta collegato; gli altri, anche l'app, la chiedono una volta e la ricordano per sei mesi. Dalla stessa pagina la
cambi, la togli e scolleghi gli altri dispositivi. Se l'hai dimenticata, sul Raspberry `klippeye password remove` la toglie
e `klippeye password` ne imposta una nuova.

**Password ospiti**: chi entra con questa guarda la stampante, la telecamera, i file e la cronologia, ma non manda comandi,
non avvia né ferma stampe e non apre configurazione e impostazioni.

I controlli di rete sono sempre attivi: KlippEye risponde solo se chiamata con un indirizzo IP, il nome del Raspberry o un
nome della rete di casa (`.local`, `.lan`…), e rifiuta i comandi che arrivano da pagine di altri siti. Per usare un nome tuo,
per esempio con un tuo dominio: `klippeye access host-add stampante.esempio.it`.

Con la password attiva uno slicer non può mandare file a KlippEye: anche la prova di connessione fallisce, così te ne
accorgi subito. Carica i file dalla dashboard, oppure lascia la password spenta in una rete di cui ti fidi.

La password protegge solo KlippEye. Moonraker (porta 7125) e le altre interfacce della stampante hanno le loro impostazioni,
e il traffico nella rete di casa non è cifrato: un motivo in più per usare una VPN da fuori.

### Cosa esce dal Raspberry

KlippEye non ha account e non manda statistiche. Impostazioni, chiavi API, l'impronta della password, le registrazioni, le
stampe che hai giudicato e tutto quello che ha imparato il modello locale restano in `~/printer_data/klippeye`. Esce solo
questo:

| Cosa | Dove va | Quando |
|---|---|---|
| la foto di un allarme (e quella di un minuto prima, se *Manda all'IA anche la foto di prima* è acceso), con il nome del file, l'avanzamento e la temperatura dell'ugello | il servizio di IA online che hai scelto | solo con *IA online e modello locale*, solo per un allarme. Con *Solo il modello locale*, mai |
| la fine di un log | il servizio di IA scelto per i log | solo quando premi **Analisi errori e suggerimenti** in Sistema |
| il testo di una notifica (nome del file, avanzamento, messaggio di errore di Klipper) | ntfy.sh, o il server ntfy che imposti | quando parte una notifica. Chi conosce il tuo indirizzo privato può leggerle |
| la richiesta di versioni nuove | GitHub, tramite il gestore degli aggiornamenti di Moonraker | una volta al giorno, mai durante una stampa, e quando aggiorni |

Le foto della telecamera non vengono salvate da nessuna parte se non sul Raspberry. Le registrazioni restano spente finché
non le accendi.

## 11. Home Assistant e MQTT

**Impostazioni → Home Assistant / MQTT** collega la stampante a un broker MQTT. Con Home Assistant:

1. Installa il componente aggiuntivo **Mosquitto broker** (Home Assistant → Impostazioni → Componenti aggiuntivi).
2. Crea un utente apposta (Impostazioni → Persone → Utenti).
3. In KlippEye scrivi l'indirizzo di Home Assistant, la porta **1883**, quell'utente e la sua password.
4. **Prova il collegamento**, poi **Salva**.

La stampante compare da sola in Home Assistant (Impostazioni → Dispositivi e servizi → MQTT) con lo stato, l'avanzamento, il
tempo che manca, le temperature, il monitor IA, i pulsanti **Pausa** e **Riprendi** e le luci. **Annulla stampa** compare
solo se accendi *Permetti di annullare la stampa*.

Node-RED, openHAB, ioBroker e simili leggono gli stessi valori su topic MQTT semplici, elencati nella pagina. Per i tuoi
script c'è anche un'API HTTP: [API.md](API.md) (in inglese).

## 12. Più di una stampante

Ogni stampante ha il suo KlippEye. In **Impostazioni → Le tue stampanti** aggiungi le altre con il loro indirizzo (*Prova*
controlla che rispondano). Poi un tocco sul nome della stampante in alto passa dall'una all'altra, e la **Panoramica** le
mostra tutte insieme, con stato e temperature.

## 13. Quando qualcosa non va

Se chiedi aiuto, allega il rapporto di diagnostica: **Impostazioni → Aggiornamenti → Diagnostica → Scarica il rapporto di
diagnostica**, oppure `klippeye diagnose --save` sul Raspberry. Non contiene password, chiavi o token.

| Cosa vedi | Cosa fare |
|---|---|
| la dashboard non si apre | sul Raspberry: `klippeye status`, poi `klippeye restart`. `klippeye log` mostra le ultime righe del log |
| «Riconnessione…» in alto | niente da fare: la dashboard riprende la connessione da sola, e se serve ricarica la pagina (mai con modifiche non salvate nell'editor) |
| «La stampante non risponde: riprovo…» | il Raspberry non è raggiungibile: controlla che sia acceso e in rete; la dashboard torna da sola |
| «questo nome non è permesso» | aprila con l'indirizzo IP, oppure permetti il nome: `klippeye access host-add NOME` |
| Moonraker non conosce KlippEye | rilancia `bash ~/klippeye/scripts/install.sh`, poi riavvia Moonraker |
| la telecamera resta nera | vedi il capitolo [4](#4-la-telecamera) |
| nessuna notifica | `klippeye notify check` e `klippeye notify test` |
| il monitor IA si comporta male | vedi [Se non si comporta bene](#se-non-si-comporta-bene) |
| l'app non installa un aggiornamento | vedi il capitolo [7](#7-lapp-android) |
| il Raspberry sembra lento | `klippeye benchmark`, meglio durante una stampa: misura per 30 secondi e dice in parole semplici se c'è margine |

### Dopo un calo di corrente

Un calo di corrente mentre il Raspberry scrive può lasciare un file rovinato. KlippEye si ripara da sola, senza internet:
prima di ogni avvio confronta i suoi file con la copia che tiene git e rimette a posto quelli danneggiati. Le tue
impostazioni e la configurazione della stampante non vengono mai toccate. `klippeye repair log` ti dice cosa è stato
ripristinato.

Se cambi a mano i file del programma di proposito, crea prima il file `~/printer_data/klippeye/no-repair`, altrimenti la
riparazione li rimette com'erano.

## 14. FAQ

**Sostituisce la mia interfaccia di Klipper?** No, a meno che tu non voglia. KlippEye le lavora accanto: stesso Klipper,
stesso Moonraker, stessi file. Puoi tenerle aperte tutte e due insieme.

**Cambia la configurazione della stampante?** Solo quando glielo chiedi. Se lasci che KlippEye crei una macro (in *Funzioni
della stampante*), la scrive nel suo file `klippeye_macros.cfg` e aggiunge una riga `[include]` a `printer.cfg`, con una
copia di sicurezza.

**Serve internet?** Per installare e aggiornare sì. La dashboard, la telecamera e l'IA locale funzionano anche senza. Le
notifiche e l'IA online ne hanno bisogno.

**Manda da qualche parte le foto delle mie stampe?** Solo all'IA online che scegli, e solo le foto di un allarme. Con *Solo
il modello locale* non esce nessuna foto dal Raspberry. L'elenco completo è in [10](#cosa-esce-dal-raspberry).

**È gratis?** Sì, KlippEye è software libero. I servizi di IA online hanno piani gratuiti con un limite al giorno; quelli a
pagamento li scegli tu.

**Rallenta le stampe?** Il monitor gira a bassa priorità e Klipper ha la precedenza; usa al massimo 2 core alla volta e ne
lascia sempre uno libero. Sui Raspberry Pi più vecchi (3 o Zero 2), `klippeye benchmark` ti dice se c'è margine.

**E l'iPhone?** La dashboard funziona in Safari e le notifiche arrivano con l'app ntfy. L'app KlippEye esiste solo per
Android.

## 15. Togliere KlippEye

Sul Raspberry:

```bash
klippeye uninstall
```

Toglie i servizi, il comando `klippeye` e la voce nel gestore degli aggiornamenti di Moonraker. Se KlippEye aveva preso
l'indirizzo principale del Raspberry, la pagina che c'era prima lo riavrà. Se hai usato le funzioni della stampante, toglie
`klippeye_macros.cfg` e la sua riga `[include klippeye_macros.cfg]` in `printer.cfg`; non riavvia Klipper, quindi
riavvialo tu quando puoi. Poi chiede prima di cancellare la cartella del programma (`~/klippeye`) e quella dei tuoi dati
(`~/printer_data/klippeye`: impostazioni, registrazioni, le stampe che hai giudicato): scrivi `yes` per cancellarle. Le
copie dei file che aveva cambiato vanno prima in `~/printer_data/klippeye-backup-<data>`.

Per tenere la cartella dei dati, per esempio per reinstallare KlippEye più avanti, scrivi `klippeye uninstall --keep-data`.
I pacchetti di sistema usati da KlippEye (Flask di Python, OpenCV) restano, perché possono servire ad altri programmi.

Durante una stampa Moonraker non viene riavviato e le macro restano: il comando ti dice cosa fare quando la stampa finisce.
Una cartella dei dati che è un collegamento (a una chiavetta USB, per esempio) resta, e resta anche la cartella del
programma se i tuoi dati sono lì dentro e hai chiesto di tenerli.

## A. Dove KlippEye tiene i suoi file

| Dove | Cosa |
|---|---|
| `~/klippeye` | il programma, una copia di questo repository. Non cambiarlo a mano: Moonraker si rifiuterebbe di aggiornarlo |
| `~/printer_data/klippeye` | i tuoi dati: impostazioni del monitor, chiavi, password (solo l'impronta), notifiche, allarmi, registrazioni, copie di sicurezza. Copia questa cartella per avere un backup |
| i servizi `klippeye` e `klippeye-notifier` | partono all'avvio. Non rinominare `klippeye`: Moonraker lo riavvia dopo un aggiornamento |
| il database di Moonraker, namespace `klippeye` | le impostazioni della dashboard condivise da tutti i tuoi dispositivi |

L'installatore aggiunge questa sezione a `moonraker.conf`:

```ini
[update_manager klippeye]
type: git_repo
path: ~/klippeye
origin: https://github.com/BotuPotto/KlippEye.git
primary_branch: main
channel: stable
managed_services: klippeye
```

### Una tua versione dell'app Android

L'app che scarichi dalla dashboard la costruisce il progetto. Per costruirne una per il tuo progetto Firebase o con la tua
chiave di firma, segui [android/README.md](../android/README.md).

## B. Comandi del terminale

Si scrivono sul Raspberry. Ti serviranno di rado: le cose di tutti i giorni si fanno dalla dashboard. Per abitudine i
comandi sono in inglese, ma i vecchi nomi italiani (`stato`, `riavvia`, `aggiorna`…) funzionano ancora.

| Comando | Cosa fa |
|---|---|
| `klippeye status` | se i servizi girano e la dashboard risponde |
| `klippeye version` | la versione installata |
| `klippeye log` · `klippeye log notifier` | le ultime righe del log della dashboard o delle notifiche |
| `klippeye restart` · `restart notifier` · `restart all` | riavvia i servizi |
| `klippeye update` · `update --force` | aggiorna a mano; `--force` butta via le modifiche fatte a mano |
| `klippeye repair` · `repair log` | controlla subito i file del programma · dice cosa è stato ripristinato |
| `klippeye notify test` · `notify check` | manda una notifica di prova · elenca cosa manca |
| `klippeye password` · `password remove` | imposta · toglie la password della dashboard (anche `status`, `logout-all`, `guest-set`, `guest-remove`) |
| `klippeye access host-add NOME` | permette un altro nome per la dashboard (anche `host-remove`, `network-checks on/off`, `status`) |
| `klippeye diagnose` · `diagnose --save` | il rapporto da allegare quando chiedi aiuto |
| `klippeye benchmark` | quanto processore e memoria usano i programmi della stampante |
| `klippeye replay` | fa rigirare il monitor IA sulle stampe registrate (opzioni in cima a `scripts/replay.py`) |
| `klippeye web main` · `web restore` · `web status` | KlippEye all'indirizzo principale del Raspberry, o di nuovo sulla porta 8085 |
| `klippeye uninstall` · `uninstall --keep-data` | toglie KlippEye e le sue cartelle · tiene la cartella dei dati |
| `klippeye --instance b status` | qualsiasi comando, per il KlippEye della seconda stampante (vedi [2](#2-installazione)) |
| `klippeye help` | l'elenco dei comandi |
