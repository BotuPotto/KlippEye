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

Per stampare, la configurazione di Klipper deve avere `[virtual_sdcard]`, `[pause_resume]` e `[display_status]`. Le
immagini già pronte li hanno.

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

KlippEye funziona su Raspberry Pi OS e sulle immagini per stampanti basate su di esso (Debian 11, 12 e 13), con Python 3.9 o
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
   Raspberry?). Scrivi `y` o `n`. Se non sei sicuro, rispondi `n`: KlippEye ha un indirizzo suo (porta 8085) e niente di
   quello che usi oggi si sposta. Premendo solo Invio si sceglie la lettera maiuscola: sì alla prima installazione, poi la
   risposta che hai dato l'ultima volta. Senza nginx la domanda non c'è e KlippEye è sulla porta 8085.

4. Aspetta la fine. La prima volta ci vuole qualche minuto, per via di OpenCV. Ogni passo scrive `OK`. Se qualcosa non
   va compare `WARNING` o `ERROR`, con scritto cosa fare. Alla fine leggi l'indirizzo della dashboard e
   `Moonraker sees KlippEye`.

5. Apri la dashboard: scrivi nel browser `http://<indirizzo del Raspberry>`, per esempio `http://192.168.1.20`.

   Come pagina principale, KlippEye prende l'indirizzo principale del Raspberry (porta 80) e la pagina che c'era si sposta
   sulla porta **81** (o sulla prima libera dopo; l'installatore ti dice quale), per esempio `http://192.168.1.20:81`. Come
   seconda pagina, KlippEye è sulla porta **8085** (`http://192.168.1.20:8085`), che funziona sempre. Per cambiare idea
   dopo, scrivi `klippeye web main` (pagina principale) o `klippeye web restore` (seconda pagina), oppure rilancia
   l'installatore con `--web` o `--no-web`.

   Le pagine che i plugin di Klipper aggiungono al server web, come un pannello su `http://192.168.1.20/server/...`,
   restano all'indirizzo principale. Un pannello che installi più tardi funziona senza rilanciare `klippeye web main`.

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
| `--moonraker http://HOST:PORTA` | per un Moonraker su un altro computer, o su una porta diversa da 7125. Anche la telecamera si legge da quel computer. L'editor della configurazione, i log, i file dell'input shaper e le macro delle funzioni della stampante usano comunque i file di questo Raspberry, quindi funzionano solo se i file della stampante sono qui |
| `--uninstall` | toglie KlippEye, cartelle comprese (vedi [15](#15-togliere-klippeye)) |

Una seconda stampante collegata allo stesso Raspberry ha un KlippEye tutto suo. Dagli un nome corto, la cartella dei dati
della stampante, una porta libera e l'indirizzo del suo Moonraker:

```
bash ~/klippeye/scripts/install.sh --instance b --data ~/printer_2_data --port 8086 --moonraker http://127.0.0.1:7126
```

La sua dashboard è poi a `http://<raspberry>:8086` e le sue impostazioni sono in `~/printer_2_data/klippeye`. I suoi
servizi sono `klippeye-b` e `klippeye-notifier-b`. I comandi del terminale vogliono prima `--instance b`, per esempio
`klippeye --instance b status` o `klippeye --instance b uninstall`. L'installatore non riavvia il Moonraker di quella
stampante: riavvialo una volta dalla dashboard della stampante. La porta 80 resta al KlippEye della prima stampante.

I due condividono la cartella del programma, e la aggiorna solo la dashboard della prima stampante. Il secondo KlippEye
vede la nuova versione entro un minuto e si riavvia da solo, ma solo quando sulla sua stampante non c'è nessuna stampa in
corso. Fino ad allora la sua dashboard può dire che la pagina è più nuova del servizio.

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

1. **Benvenuto**: la lingua e il tema (scuro, chiaro o come il dispositivo).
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

- **Nessuna stampa in corso**: la telecamera, poi una card con il prossimo lavoro della coda e i tre file più recenti, ognuno con
  un pulsante **Stampa**. Chiede conferma prima di partire. Moonraker avvia da solo il lavoro successivo della coda soltanto con
  `automatic_transition: True` sotto `[job_queue]` in `moonraker.conf`; senza, lo avvii tu ogni volta.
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
stampa. Mentre guarda, una piccola barra mostra l'ultimo punteggio di chi sorveglia: il modello locale, tra i suoi segni
«dubbio» e «sicuro», oppure l'IA online, con l'ora del suo sguardo. Accanto compare l'ultimo allarme dell'IA online. Un tocco
apre il monitor IA.

<p align="center">
  <img src="images/home-idle-it.jpg" alt="La Home senza stampa: la telecamera, la striscia dell'IA e le prossime stampe" width="260">
  &nbsp;
  <img src="images/home-done-it.jpg" alt="La Home dopo una stampa: la card di fine stampa con Com'è andata, Stampa di
  nuovo, Raffredda e Fatto" width="260">
  &nbsp;
  <img src="images/ai-strip-it.jpg" alt="La telecamera con la striscia dell'IA sotto, durante una stampa" width="260">
</p>

Sul computer le card che una stampa mette da parte vanno in fondo alla colonna laterale, sotto **Messe da parte per ora**. Si
possono usare lo stesso.

### Caricare i file

In **File** premi **Nuovo** e poi **Carica file**. Puoi anche trascinare i file di stampa dal computer sulla pagina. I file vanno nella
cartella sullo schermo, e mentre trascini la card dice quale. **Nuova cartella**, nello stesso menu, ne crea una; il menu di un file ha
**Rinomina** e **Sposta in…**. Ogni file ha la sua riga con una barra, la percentuale, il tempo che resta e la velocità. Si
caricano due file alla volta. Un file che fallisce resta nella sua riga con il motivo (per esempio, spazio esaurito) e un
pulsante **Riprova** che rimanda solo quel file. Lo stesso vale per i file di configurazione in **Config**.

<p align="center"><img src="images/files-it.jpg" alt="La pagina File sul computer, con il menu Nuovo" width="640"></p>

### Input shaper

**Controllo** (sul computer, **Calibrazione**) ha una card Input shaper per le stampanti con un accelerometro. **Misura X** e
**Misura Y** lanciano il test delle risonanze di Klipper e disegnano le vibrazioni a ogni frequenza. Scegli uno shaper nella
tabella e **Salva** lo scrive in `printer.cfg`, lo applica subito e chiede di riavviare Klipper. Riavvialo: fino ad allora
Klipper tiene i valori di prima, e il suo prossimo `SAVE_CONFIG` li riscrive. Una misura viene rifiutata durante una
stampa o una pausa. Un ospite può guardare ma non misurare né salvare.

Se Shake&Tune o Wobblescope sono installati, un selettore in cima alla card ti fa scegliere lo strumento che misura. La
freccia accanto a **Misura X** apre le impostazioni di quello strumento; quello che lasci vuoto resta al valore predefinito
dello strumento. Il grafico e i consigli di Shake&Tune restano nella card anche dopo il riavvio di Klipper.

Wobblescope fa vibrare la stampante, quindi fai prima l'homing. Mentre una prova gira la card ha un **Arresto di
emergenza**, che ferma Klipper come il pulsante di arresto di emergenza (dopo serve riavviare il firmware). KlippEye non sa
analizzare una prova di Wobblescope: quando finisce, **Analizza in Wobblescope** apre la sua pagina, dove analizzi la prova e
salvi il risultato. Il risultato compare poi nell'elenco **Risultato salvato**, pronto da salvare con **Salva** come gli
altri. Se Wobblescope non risponde, la card lo dice e gli altri strumenti continuano a funzionare.

### Correzione di fase

Se la tua stampante usa il plugin klipper-phase-correction, **Controllo** (sul computer, **Calibrazione**) ha una card
Correzione di fase. Dice se la correzione è attiva e su quanti motori; un motore spento mostra il motivo dato dal plugin.
**Attiva** e **Spegni** chiedono conferma e sono bloccati durante una stampa o una misura. Se la pagina del pannello del
plugin viene trovata, un pulsante la apre. Un ospite può guardare ma non cambiare la correzione.

**Calibra** e **Verifica** aprono una finestra con le impostazioni già riempite con i valori della stampante; viene inviato
solo ciò che cambi, e la finestra mostra il tempo stimato. Se lasci vuoti i campi delle velocità, il plugin usa le sue
velocità predefinite. **Avvia** chiede conferma, perché tutto il piatto deve essere libero, e fa l'homing se la stampante non
lo ha fatto. Mentre va, la card mostra il punto, la velocità e il tempo rimasto, e **Ferma dopo questo punto** la interrompe.
Durante una stampa non parte nulla.

Sotto i pulsanti la card mostra cosa ha trovato l'ultima verifica per ogni motore, per esempio «Vibrazione del motore −84 %
(da −88 a −80)», con un grafico della vibrazione a ogni velocità con la correzione spenta e accesa. **Apri l'immagine**
mostra il grafico del plugin. «Tabelle precedenti» vuol dire che la correzione è stata calibrata di nuovo dopo quel
rapporto. Una calibrazione più recente di ogni verifica dice «stima, non verificata»: esegui Verifica per misurarla.

## 4. La telecamera

Se la stampante mostra già una telecamera in un'altra interfaccia, KlippEye la usa: **Impostazioni → Telecamera → Importa
dalla stampante** prende le telecamere che Moonraker conosce.

Il monitor IA non usa il video: scatta una foto alla volta (lo *snapshot*). Per controllare che la riceva, apri
**Impostazioni → Telecamera → Snapshot (foto singola) → Prova: scatta una foto**. Vedi la foto esattamente come la riceve il
Raspberry. Con crowsnest, il programma della telecamera più usato sulle stampanti Klipper, l'indirizzo si trova da solo. Con
un'altra telecamera, scrivi lì l'indirizzo della sua foto singola.

Con più telecamere, la card della telecamera ha un menu per scegliere quale guardare. Il monitor IA guarda sempre quella di
**Impostazioni → Telecamera**.

Con due o più telecamere, **Tutte le telecamere** nel menu della card (i tre puntini, oppure il nome della telecamera
sul computer) le mostra tutte insieme: una sotto l'altra su un telefono, due affiancate su un computer. Ognuna è
un'immagine che si aggiorna al massimo cinque volte al secondo, per non affaticare il Raspberry. Tocca una telecamera
per guardare solo quella. La scelta resta su questo dispositivo.

Se la telecamera resta nera, controlla metodo e indirizzo in **Impostazioni → Telecamera**, oppure premi di nuovo *Importa
dalla stampante*. Se apri KlippEye da fuori casa, vedi il capitolo [8](#8-usarla-fuori-casa).

## 5. Il monitor IA

Il monitor funziona appena KlippEye è installato, senza chiavi e senza internet: la stampa la sorveglia il Raspberry. Con una
chiave, anche gratuita, al suo posto può sorvegliarla un'IA online; nella nostra prova ha riconosciuto più guasti. Quando
qualcosa non va ricevi una notifica. La pausa e l'annullamento automatici restano spenti finché non li accendi tu.

### Chi sorveglia la stampa

Lo scegli in **Impostazioni → Monitor IA → Chi sorveglia la stampa**:

- **Il Raspberry** (all'inizio): ogni pochi secondi confronta la foto con quelle di prima e la valuta con il suo modello
  locale. Con **Chiedi all'IA online in caso di dubbio** acceso, la foto in cui vede qualcosa di strano va all'IA online, se
  le hai dato una chiave, e decide l'IA online. Con quell'interruttore spento nessuna foto va a un'IA online e decide da solo
  il modello locale: segnala un problema dopo tre sguardi sicuri di fila.
- **L'IA online**: una foto della telecamera va al servizio che scegli ogni minuto, oppure ogni 30 secondi, 2 minuti o 5
  minuti. Il servizio risponde quanto è probabile che la stampa stia fallendo, da 0 a 100%. Servono una chiave e internet, e
  la pagina dice quanto dura il piano gratuito del servizio a quel ritmo. Finché nessun servizio può rispondere, sorveglia
  il Raspberry.

<p align="center"><img src="images/ai-watch-it.jpg" alt="Impostazioni, Monitor IA: chi sorveglia la stampa, con l'IA online scelta" width="340"></p>

Li abbiamo confrontati sulle registrazioni di una stampante. Gemini Decision 2, il modello che KlippEye usa con una chiave
di Google Gemini, ha guardato 24 stampe una volta al minuto: ha segnalato 10 delle 11 fallite, una tre minuti prima che il
guasto si vedesse, e non ha dato falsi allarmi sulle 13 riuscite. Di sei guasti su cui il modello locale non era mai stato
addestrato, Gemini ne ha segnalati cinque e il modello locale da solo uno. Su un'altra stampante, o con un altro servizio, i
numeri saranno diversi.

L'indicatore **IA** in alto nella dashboard ti dice come va: grigio senza stampa, verde se è tutto a posto, arancione o rosso
con un allarme. Toccalo per vedere l'ultima foto e cosa ha detto l'IA.

#### Aspetta la stampa vera

Chiunque sorvegli comincia solo quando l'ugello è alla sua temperatura, la stampa è avanzata almeno del 2% e sono passati 90
secondi dall'inizio. Il riscaldamento, la mesh e una linea di spurgo nel tuo start G-code vengono prima, quindi non vengono
giudicati. Se il tuo start G-code è lungo, alza **Attesa dopo l'inizio della stampa** e **Avanzamento minimo** (**Soglie del
monitor → Regolazioni fini → Quando comincia a controllare**).

### Come guarda il Raspberry

Ogni foto la guardano in due:

- OpenCV, che confronta ogni foto con le precedenti e si accorge quando qualcosa sul piatto cambia e resta cambiato (senza
  badare alla luce e alla testina che passa);
- un modello locale, una piccola IA per immagini addestrata su foto di stampe fallite, che arriva con KlippEye e funziona
  senza internet. Ogni 15 secondi valuta quanto è probabile che la foto mostri una stampa fallita. Guarda la foto intera;
  con la telecamera calibrata guarda invece il piatto, e più da vicino il pezzo.

I due si aiutano. Quando OpenCV vede un cambiamento, il modello locale guarda subito, più da vicino quel punto, e continua
a guardarlo per cinque minuti. Quando il modello locale ha un dubbio, OpenCV dà l'allarme prima per un minuto.

Nel pannello del monitoraggio IA (tocca il badge **AI**) ognuno ha il suo riquadro, con l'ultimo punteggio e il massimo
della stampa. Il punteggio di OpenCV torna a 0% quando un cambiamento smette di cambiare: un pezzo staccato che resta fermo
diventa parte del suo sfondo. È normale, ed è per questo che il modello locale continua a tenerlo d'occhio. **Prova adesso
il modello locale** valuta la foto della telecamera in quel momento: metti qualcosa davanti alla telecamera e guarda se lo
riconosce.

#### Impara dai falsi allarmi

Segna un allarme come *Falso allarme* (sulla card della stampa o nell'elenco degli allarmi) e il modello locale si ricorda
quella scena: una foto simile non conta più come dubbio, quindi niente allarme, niente pausa e niente domanda all'IA
online. Quando l'IA online non trova niente dove il modello locale aveva un dubbio, la scena viene ricordata per dieci
minuti. Quello che ha imparato è salvato a parte dalle registrazioni (cancellarle non fa dimenticare niente) e resta anche
con un modello locale nuovo. *Problema reale* sullo stesso allarme dimentica la scena; **Impostazioni → Monitor IA → Modello
locale → Dimentica i falsi allarmi imparati** li dimentica tutti. Un'IA online che sorveglia la stampa non impara niente dalle
tue risposte: giudica ogni foto da sola.

#### Lo spurgo viene nascosto

Con la telecamera calibrata, KlippEye confronta il piatto quando parte la stampa con il piatto quando comincia la stampa
vera. Quello che è comparso fuori dai pezzi (una linea di spurgo, anche quella adattiva
accanto all'area di stampa, un blob) viene coperto con il piatto vuoto prima che il modello locale guardi, e OpenCV lo
ignora.

### Una chiave gratuita per l'IA online

L'IA online vuole una chiave, sia per sorvegliare la stampa sia per rispondere ai dubbi del Raspberry. Google Gemini, Groq e
OpenRouter hanno un piano gratuito. A dicembre 2026 Google permetteva 10.000 domande al giorno a Gemini Decision 2, e uno
sguardo al minuto per tutto il giorno ne fa 1.440. Groq ne permetteva 100: bastano per i dubbi, ma per meno di due ore di
sorveglianza. Guarda la pagina del servizio per i limiti di adesso, perché cambiano. Con il piano gratuito Google può usare
le foto che riceve per migliorare i suoi prodotti, tranne nello Spazio economico europeo, in Svizzera e nel Regno Unito.

1. Apri **Impostazioni → Monitor IA → Il servizio IA**.
2. In *Chiavi dei servizi IA* tocca **Ottieni una chiave** accanto al servizio (Google Gemini va bene per cominciare).
   Per prime compaiono Groq, Gemini, OpenAI, Anthropic, Mistral e OpenRouter, con i servizi che usi già. **Altri servizi**
   elenca Meta, Together, Fireworks e uno *personalizzato* per qualsiasi servizio che parla il formato OpenAI.
3. Accedi al sito del servizio, crea una chiave e copiala.
4. Incollala in KlippEye e salva. La pagina mostra solo gli ultimi 4 caratteri.
5. Scegli il modello: *Predefinito* è uno che KlippEye sa che funziona. Al monitor serve un modello che *vede le immagini*
   (sono in cima all'elenco).
6. Per fargli sorvegliare tutta la stampa, scegli **L'IA online** in *Chi sorveglia la stampa*.

La chiave resta sul Raspberry, in un file che può leggere solo il servizio KlippEye. Quando il limite di un servizio è
finito, KlippEye chiede al successivo dei **Servizi di riserva** (fino a tre, nella stessa pagina). Se non ne resta nessuno
sorveglia il Raspberry, finché il primo non può rispondere di nuovo.

#### Un modello su un tuo computer

Va bene anche un programma che fa girare modelli di IA su un computer della tua rete, come Ollama o LM Studio, e allora
nessuna foto esce dalla tua rete. In *Altri servizi* cerca *Other (OpenAI-compatible)*, tocca **Imposta l'indirizzo** e
scrivilo (per Ollama qualcosa come `http://192.168.1.20:11434/v1`). Poi scegli quello come servizio, con un modello che vede
le immagini.

Qwen3.5 4B (`qwen3.5:4b` in Ollama, circa 3 GB) è stato provato e funziona. Senza scheda grafica gli serve circa mezzo minuto
per foto. Ollama risponde solo al computer su cui gira, finché non lo avvii con `OLLAMA_HOST=0.0.0.0`.

### Cosa fa quando vede un problema

In **Quando vede un problema** (stessa pagina) scegli cosa fa KlippEye:

- **Solo una notifica** (all'inizio): ti avvisa e la stampa continua.
- **Pausa automatica**: la stampa si ferma dov'è e ti aspetta.
- **Pausa e annullamento automatici**: quando tutti e due gli sguardi dicono 90% o più e l'IA riconosce il tipo di guasto, la
  stampa viene annullata. Altrimenti va in pausa. Una stampa annullata non si riprende.

L'IA può sbagliare. Comincia con le sole notifiche e accendi la pausa quando ti fidi. Nella stessa pagina:

- **Fiducia minima dell'IA**: da quanti per cento in su la risposta dell'IA online è un problema. *Automatico* è il valore che
  abbiamo misurato per ogni tipo di servizio: 90% per Gemini Decision, 70% per gli altri. Un numero più alto dà meno falsi
  allarmi e può lasciar correre un guasto vero;
- **Difetti da considerare**: *Spaghetti* (filamento sciolto che si ammassa, anche attorno all'ugello) e *Pezzo staccato dal
  piatto* (si è staccato, spostato o rovesciato). Di uno spento non ricevi notifiche e non viene fatto nulla: lo vedi solo
  sulla dashboard. Il modello locale non distingue i difetti, e quello che trova conta come *Spaghetti*;
- **Controlli di fila**, quando sorveglia il Raspberry: quante volte di fila deve trovare il problema prima di avvisarti.

Quando sorveglia l'IA online, ti avvisa al primo sguardo che vede un problema. Poi non senti più niente finché cinque sguardi
di fila non sono andati bene, anche dopo che hai risposto *Falso allarme*: su una stampa che l'IA continua a sbagliare, dai
un'occhiata tu ogni tanto. Quando è il Raspberry a chiedere, ti avvisa dopo il secondo sguardo.

Prima di una pausa o di un annullamento l'IA guarda sempre due volte. Le si chiede di nuovo su una foto nuova, 20 secondi dopo
quando sorveglia lei e 40 secondi dopo quando ha chiesto il Raspberry, e la stampa si ferma solo se vede di nuovo il
problema. Un riflesso o la testina che passa sono spariti nel frattempo; un guasto vero è ancora lì.

- Con un servizio di riserva, la seconda occhiata va all'altro servizio, come secondo parere. Se la sua risposta non si
  legge, si chiede al successivo.
- Se ha chiesto il Raspberry e il secondo parere non vede niente, ma il modello locale è sicuro del guasto su quella stessa
  foto nuova, lo stop resta.
- Se la stampa finisce durante l'attesa, non si ferma niente.
- *Pezzo staccato dal piatto* è il giudizio più facile da sbagliare, perché un pezzo che si è staccato e uno che la
  telecamera non riesce a vedere sembrano uguali. Conta solo dall'85%, su una stampa alta almeno 2 mm e su un pezzo largo
  almeno 20 mm, con la testina che non lo copre. Un piatto vuoto conta solo quando la stampa ha superato i 5 mm: prima
  potrebbe essere appena cominciata.
- Finché la testina sta davanti al pezzo l'IA non viene interpellata: si aspetta che si sposti, al massimo 90 secondi quando
  chiede il Raspberry, e metà del tempo tra due sguardi quando sorveglia l'IA online.

#### Il modello locale da solo

Finché l'IA online risponde, il giudizio del solo modello locale non mette mai in pausa né annulla: ricevi la notifica e la
stampa continua. Il modello locale giudica da solo in due casi: hai scelto *Il Raspberry* e spento *Chiedi all'IA online in
caso di dubbio*, oppure nessun servizio della tua catena può rispondere (niente chiave, limite del giorno finito, niente
connessione, un modello che non esiste più, due domande fallite di fila). Allora tre sguardi «sicuro» di fila valgono come un
giudizio: la stampa va in pausa se hai scelto la pausa automatica, con o senza annullamento, altrimenti ricevi solo la
notifica. Il modello locale da solo non annulla mai una stampa.

#### Quando il monitor non vede

Se la telecamera o Moonraker restano mute per 3 minuti durante una stampa, la striscia dell'IA lo dice e il telefono riceve
una notifica. Ne riceve un'altra quando il monitor torna a vedere. Per questo la stampa non va in pausa.

Quando l'IA dà un allarme, la card della stampa ti chiede: **Problema reale**, **Falso allarme** o **Ignora**. La tua
risposta chiude l'allarme e aiuta a misurare il monitor.

<p align="center"><img src="images/ai-alarm-it.jpg" alt="La card della stampa chiede se l'allarme dell'IA è un problema reale" width="340"></p>

### Quanto è attento

**Impostazioni → Monitor IA → Soglie del monitor** riguarda gli sguardi del Raspberry. Comincia con una scelta che regola
insieme OpenCV e il modello locale:

- **Pochi falsi allarmi**: solo problemi chiari, un piccolo difetto può essere notato tardi;
- **Equilibrato** (consigliato): un buon equilibrio tra notare presto i problemi ed evitare i falsi allarmi;
- **Nota di più**: i problemi vengono notati prima, con più falsi allarmi (l'IA online, se la usi, ne filtra molti).

Ogni numero è in **Regolazioni fini**, raggruppato per quello che fa. Se ne cambi uno a mano la scelta diventa
*Personalizzato*; scegli di nuovo un livello per rimetterli in accordo. I numeri del modello locale compaiono solo quando
un modello locale è in uso, e *In dubbio da* resta sempre sotto *Sicuro da*.

### Calibrare la telecamera (consigliato)

Senza calibrazione OpenCV guarda solo la fascia esterna di un rettangolo dell'immagine, lontano dal pezzo. Con la
calibrazione sa dove appare nell'immagine ogni punto della stampante: guarda **tutto il piatto**, tranne i layer in stampa in
quel momento, e lascia fuori testina e gantry, che sono la causa principale dei falsi allarmi. Il modello locale guarda
allora il piatto e, più da vicino, il pezzo, invece della foto intera. Ci vuole circa un quarto d'ora, una volta sola; si
rifà solo se sposti la telecamera.

Prima di cominciare: piatto pulito, la luce come durante le stampe, stampante ferma. Durante la calibrazione la stampante si
muove da sola: tieni le mani lontane.

1. Apri **Impostazioni → Monitor IA → Calibrazione della telecamera**.
2. **Come si muove l'asse Z?** Il piatto (la maggior parte delle CoreXY) o la testina. KlippEye propone la risposta leggendo
   la tua configurazione. Le stampanti con il piatto che va avanti e indietro (bed slinger) non sono ancora supportate.
3. Fai l'**homing** della stampante. Mentre calibri, KlippEye allunga l'idle timeout di Klipper, così i motori restano
   accesi. Il tuo valore torna quando lasci la pagina, o dopo 20 minuti senza un tocco.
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
Modello locale), il modello locale usa le tue risposte per imparare com'è la tua stampante. Impara sul Raspberry e per questo non
manda niente da nessuna parte. Se rispondi *C'era un problema* senza indicare il momento, non impara niente da quella
stampa. Comincia a contare quando ha almeno 5 foto di stampe fallite e 20 di stampe riuscite. Una piccola
copia di ogni foto da cui impara viene salvata a parte, anche con l'interruttore spento, quindi cancellare le registrazioni,
o le risposte più vecchie che escono dall'elenco (si tengono le ultime 60 stampe), non gli fa dimenticare niente.

### Misurarlo

Per sapere se un cambio delle impostazioni aiuta davvero, **Impostazioni → Monitor IA → Registrazioni → Registra le stampe**
tiene le foto che il monitor ha guardato (circa 150 MB per una stampa di quattro ore; le più vecchie si cancellano quando lo
spazio è pieno). Col monitor spento non viene registrato nulla. Dopo una stampa, digli se è andata bene o se è fallita, e da quale foto. Una stampa segnata come fallita senza una
foto non entra in *Guasti rilevati*. **Misura adesso** fa girare di nuovo il
monitor su quelle stampe e ti dice quanti allarmi all'ora avresti, quanti erano falsi e se ogni guasto è stato preso.
**Scegli più registrazioni da eliminare**, sotto *Stampe registrate*, ne elimina tante insieme.

### Se non si comporta bene

| Cosa succede | Cosa provare |
|---|---|
| allarmi quando passa la testina | calibra la telecamera; controlla il contorno di testina e gantry; in *Soglie del monitor* scegli *Pochi falsi allarmi* |
| il modello locale dà voti alti a una stampa riuscita (spaghetti) | segna i suoi allarmi *Falso allarme*: impara la scena; calibra la telecamera così lo spurgo viene nascosto |
| OpenCV segna 0% con un guasto evidente | normale quando il guasto smette di muoversi: guarda il *massimo* e il riquadro del modello locale, oppure premi *Prova adesso il modello locale* |
| allarmi quando cambia la luce | sistema l'esposizione della telecamera; attenua un LED troppo forte; lascia il cambio di luce a 30 |
| l'IA online segnala problemi dubbi | alza un poco *Fiducia minima dell'IA* rispetto al valore automatico |
| un guasto vero passa inosservato | fai sorvegliare l'IA online (*Chi sorveglia la stampa*); oppure calibra la telecamera; in *Soglie del monitor* scegli *Nota di più*; in *Registrazioni* guarda gli allarmi: uno arancione vuol dire che la fiducia era troppo alta |
| la striscia dice «nessuna immagine dalla telecamera» | l'indirizzo dello snapshot non risponde: **Impostazioni → Telecamera → Snapshot → Prova: scatta una foto** |
| «AI error 429» su un allarme | il servizio online rifiuta altre richieste (il suo limite al minuto o al giorno). Aggiungi un servizio di riserva, oppure fallo guardare meno spesso: *Ogni quanto guarda l'IA online* quando sorveglia lei, *Pausa tra due analisi dell'IA* quando sorveglia il Raspberry |
| il monitor non chiama mai l'IA | controlla la chiave e il modello; controlla che OpenCV sia installato (`sudo apt install python3-opencv`) e che *Monitor attivo* sia acceso |

## 6. Le notifiche sul telefono

KlippEye avvisa il telefono quando una stampa finisce, si ferma per un errore, va in pausa o resta senza filamento,
quando l'IA vede un problema, quando finisce una prova della correzione di fase o il plugin spegne un motore, e quando il
monitor IA non riesce a vedere la stampa per 3 minuti (la telecamera o Moonraker non rispondono). Le notifiche viaggiano
con [ntfy](https://ntfy.sh), un servizio gratuito senza account e senza chiavi: KlippEye crea un indirizzo privato che
conoscono solo i tuoi telefoni. Possono arrivare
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
Telegram, Discord, Pushover e l'e-mail ricevono anche una foto dalla telecamera. Cosa chiede ognuno:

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
riga nella console* (parole che le tue macro scrivono con `{action_respond_info("…")}`), *Temperatura raggiunta*. Ognuna si può segnare
come *Importante*, per farla arrivare come un allarme. Klipper prepara tutta la macro prima di eseguirla, quindi `{action_respond_info("…")}` scrive la riga quando
la macro parte, ovunque si trovi; per scriverla a metà servono `RESPOND` e una sezione `[respond]` in `printer.cfg`.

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
- Anche la pagina di un plugin su un'altra porta dello stesso Raspberry si apre nel browser del telefono, non nell'app.

Se Android rifiuta di installare un aggiornamento, permetti *Installa app sconosciute* per KlippEye. Sui telefoni Samsung
l'*Auto Blocker* deve essere spento (Impostazioni → Sicurezza e privacy → Auto Blocker).

### Aggiungere alla schermata Home (iPhone, o Android senza l'app)

La dashboard può stare nella schermata Home con la sua icona e aprirsi a schermo intero, senza le barre del browser.

- iPhone: apri la dashboard in Safari, tocca **Condividi**, poi **Aggiungi alla schermata Home**.
- Android: aprila in Chrome, tocca il menu **⋮**, poi **Aggiungi a schermata Home** (oppure **Installa app**).

Resta la pagina web: serve che il Raspberry sia raggiungibile, quindi fuori casa serve la VPN come nel browser. Su iPhone
non invia notifiche: per quelle usa l'app ntfy (sezione 6).

## 8. Usarla fuori casa

KlippEye è pensata per la rete di casa. **Non aprire mai le sue porte (80, 443, 8085, 8443) su internet dal router.** Per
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
stampe che hai giudicato e tutto quello che ha imparato il modello locale restano in `~/printer_data/klippeye`. Ecco cosa
esce:

| Cosa | Dove va | Quando |
|---|---|---|
| una foto della telecamera con una domanda fissa, uguale per tutti, e l'altezza della stampa quando supera i 5 mm (niente nome del file, nient'altro sulla stampante) | il servizio di IA online che hai scelto | quando sorveglia *L'IA online*: a ogni sguardo, per tutta la stampa. Quando sorveglia *Il Raspberry*: solo quando ha un dubbio, e per il secondo sguardo. Mai con *Chiedi all'IA online in caso di dubbio* spento |
| la fine di un log, o di tutti | il servizio di IA scelto per i log | solo quando premi **Analisi errori e suggerimenti** in Sistema |
| il testo di ogni notifica, con una foto della telecamera | Telegram, Discord, Pushover, o il server della tua e-mail | con ogni notifica, anche quella di prova, se hai impostato il servizio, chiunque sorvegli la stampa |
| il testo di una notifica (nome del file, avanzamento, messaggio di errore di Klipper) e l'indirizzo della dashboard, se ne hai scritto uno per il tocco | ntfy.sh, o il server ntfy che imposti | con ogni notifica, se ntfy è acceso. Chi conosce il tuo indirizzo privato può leggerle |
| il testo di una notifica, senza foto | il tuo server Gotify | con ogni notifica, se l'hai impostato |
| il testo di una notifica, senza foto | Firebase (Google) | solo se Firebase è impostato per l'app (vedi [Una tua versione dell'app Android](#una-tua-versione-dellapp-android)) |
| lo stato della stampante: stato della stampa, nome del file, avanzamento, tempi, layer, temperature, luci, l'allarme dell'IA e il suo breve riassunto. Con la scoperta di Home Assistant attiva, anche il nome della stampante, l'indirizzo del Raspberry e la versione di KlippEye. Nessuna foto | il tuo broker MQTT | finché *Home Assistant / MQTT* è acceso |
| la richiesta di versioni nuove, gli aggiornamenti e l'app Android | GitHub | una volta al giorno (mai durante una stampa), quando aggiorni, e una volta quando un telefono chiede per la prima volta un'app nuova |

Ogni domanda a un servizio di IA porta con sé la tua chiave per quel servizio, e lo stesso fa l'elenco dei suoi modelli
nelle impostazioni. La pagina Aggiornamenti, aperta sul telefono o sul computer, chiede a GitHub anche il numero della
nuova release.

KlippEye tiene le foto della telecamera solo sul Raspberry. Cosa fa un servizio con la foto che gli mandi dipende da quel
servizio. Le registrazioni restano spente finché non le accendi.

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
| «KlippEye risponde solo se lo chiami con l'indirizzo IP del Raspberry…» | aprila con l'indirizzo IP, oppure permetti il nome: `klippeye access host-add NOME` |
| «Moonraker non lascia entrare KlippEye» | in `moonraker.conf`, `[authorization]`, aggiungi a `trusted_clients` l'indirizzo della macchina su cui gira KlippEye (`127.0.0.1` se Moonraker è sulla stessa) e non mettere `force_logins`, poi riavvia Moonraker |
| Moonraker non conosce KlippEye | rilancia `bash ~/klippeye/scripts/install.sh`, poi riavvia Moonraker |
| la telecamera resta nera | vedi il capitolo [4](#4-la-telecamera) |
| nessuna notifica | `klippeye notify check` e `klippeye notify test` |
| il monitor IA si comporta male | vedi [Se non si comporta bene](#se-non-si-comporta-bene) |
| l'app non installa un aggiornamento | vedi il capitolo [7](#7-lapp-android) |
| il Raspberry sembra lento | `klippeye benchmark`, meglio durante una stampa: misura per 30 secondi e dice in parole semplici se c'è margine |

### Dopo un calo di corrente

Un calo di corrente mentre il Raspberry scrive può lasciare un file rovinato. KlippEye si ripara da sola, senza internet:
prima di ogni avvio confronta i suoi file con la copia originale e rimette a posto quelli danneggiati. Le tue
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

**Manda da qualche parte le foto delle mie stampe?** A un'IA online, solo se dai a KlippEye una chiave per usarla: una foto
quando il Raspberry ha un dubbio, oppure una al minuto se fai sorvegliare la stampa all'IA online. Con *Il Raspberry* scelto e
*Chiedi all'IA online in caso di dubbio* spento, nessuna. Se imposti le notifiche Telegram, Discord, Pushover o e-mail, ognuna porta una foto della
telecamera. L'elenco completo è in [10](#cosa-esce-dal-raspberry).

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
| il database di Moonraker | le impostazioni della dashboard condivise da tutti i tuoi dispositivi |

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
comandi sono in inglese.

| Comando | Cosa fa |
|---|---|
| `klippeye status` | se i servizi girano e la dashboard risponde |
| `klippeye version` | la versione installata |
| `klippeye log` · `klippeye log notifier` | le ultime righe del log della dashboard o delle notifiche |
| `klippeye restart` · `restart notifier` · `restart all` | riavvia i servizi |
| `klippeye update` · `update --force` | aggiorna a mano; `--force` butta via le modifiche fatte a mano e riscarica i dati di git se un'interruzione di corrente li ha rovinati |
| `klippeye repair` · `repair log` | controlla subito i file del programma · dice cosa è stato ripristinato |
| `klippeye notify test` · `notify check` | manda una notifica di prova · elenca cosa manca |
| `klippeye password` · `password remove` | imposta · toglie la password della dashboard (anche `status`, `logout-all`, `guest-set`, `guest-remove`) |
| `klippeye access host-add NOME` | permette un altro nome per la dashboard (anche `host-remove`, `network-checks on/off`, `status`) |
| `klippeye diagnose` · `diagnose --save` | il rapporto da allegare quando chiedi aiuto |
| `klippeye benchmark` | quanto processore e memoria usano i programmi della stampante |
| `klippeye replay` | fa rigirare il monitor IA sulle stampe registrate (vedi [Misurarlo](#misurarlo)) |
| `klippeye web main` · `web restore` · `web status` | KlippEye all'indirizzo principale del Raspberry, o di nuovo sulla porta 8085 |
| `klippeye uninstall` · `uninstall --keep-data` | toglie KlippEye e le sue cartelle · tiene la cartella dei dati |
| `klippeye --instance b status` | qualsiasi comando, per il KlippEye della seconda stampante (vedi [2](#2-installazione)) |
| `klippeye help` | l'elenco dei comandi |
