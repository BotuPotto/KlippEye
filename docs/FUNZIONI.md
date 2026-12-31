# Il pannello, pagina per pagina

Questo è il riferimento di quello che vedi nella dashboard: ogni card, cosa fanno i suoi pulsanti e le impostazioni che ci
stanno dietro. Per installare KlippEye e configurarla, parti dalla [guida](GUIDA.md). *In English: [FEATURES.md](FEATURES.md).*

Sul telefono le pagine sono in basso: **Home**, **Controllo**, **File**, **Config**, **Sistema**. Trascina di lato su
una pagina per passare alla successiva o alla precedente. Sul computer le stesse card
stanno su pagine più larghe, con le schede in alto: **Dispositivo**, **Calibrazione**, **File**, **Config**, **Sistema**. Qui
sotto, per ogni card c'è scritto dove trovarla nei due casi.

Le card si possono spostare, nascondere e chiudere: vedi [Card](#card-e-ordine-delle-pagine).

<p align="center"><img src="images/desktop-it.jpg" alt="La dashboard su un computer durante una stampa (dati di prova)" width="900"></p>

**Indice**

- [La barra in alto](#la-barra-in-alto)
- [Stampare](#stampare): la card della stampa, prima di stampare, escludere un oggetto, la pausa a un layer, il visualizzatore del G-code, com'è andata
- [Telecamera](#telecamera)
- [Temperature, ventole e dispositivi](#temperature-ventole-e-dispositivi)
- [Muovere e calibrare](#muovere-e-calibrare): movimenti, Z-offset, livellamento, mesh del piatto, input shaper, finecorsa
- [Estrusore, regolazioni e bobine](#estrusore-regolazioni-e-bobine)
- [Macro e console](#macro-e-console)
- [File](#file): file di stampa, coda, stampe programmate, cronologia, manutenzione, timelapse
- [File di configurazione ed editor](#file-di-configurazione-ed-editor)
- [Sistema](#sistema)
- [Impostazioni](#impostazioni)

## La barra in alto

- **Il nome della stampante** (con la freccia): con più stampanti, un tocco le elenca e passa dall'una all'altra.
- **IA**: lo stato del monitor IA. Grigio senza stampa, verde se è tutto a posto, arancione o rosso con un allarme. Un tocco
  apre il pannello del monitoraggio IA, con l'ultima foto e l'ultimo giudizio. Quando sorveglia il Raspberry mostra i
  punteggi del modello locale e di OpenCV (l'ultimo e il massimo della stampa); quando sorveglia l'IA online, la sua ultima
  risposta, quante volte ha guardato e quale servizio è.
- **Lo stato della stampante**: in stampa, in pausa, pronta, errore.
- **⏻ (accensione)**: riavvia Klipper (normale o riavvio del firmware), riavvia, avvia o ferma i servizi gestiti da Moonraker
  (klipper, moonraker, crowsnest…), riavvia o spegne il Raspberry. Chiede conferma durante una stampa, e sempre prima di
  spegnere il Raspberry.
- **Salva** (il dischetto): manda `SAVE_CONFIG`, che scrive in `printer.cfg` le modifiche in sospeso (un nuovo Z-offset, una
  mesh…) e riavvia Klipper. Chiede conferma.
- **Il pulsante rosso**: arresto di emergenza. Klipper si ferma subito e va riavviato.

Quando Klipper non è pronto (si sta avviando, è spento, è scollegato), un pannello ti dice cosa succede e ti offre il
pulsante giusto, con il messaggio di Klipper se c'è stato un errore.

## Stampare

### La card della stampa

*Telefono: Home. Computer: Dispositivo, sotto la telecamera.*

Il nome del file con la sua anteprima e l'avanzamento. Due cifre grandi dicono l'ora in cui finisce la stampa e il tempo che
manca. Sotto: il tempo di stampa, il layer, la velocità e il flusso volumetrico del momento. **Più dettagli** mostra le
stime una per una (dal file, dal filamento e dallo
slicer), il tempo totale con le pause, il filamento usato, l'altezza, e i fattori di velocità e flusso. Il tempo rimanente in alto è la media di
queste tre stime, e quella dello slicer pesa meno man mano che la stampa avanza. Le notifiche e Home Assistant danno lo
stesso valore.

Qui ci sono **Pausa**, **Riprendi** e **Annulla stampa**. **Annulla stampa** si tiene premuto per circa un secondo: un
riempimento rosso cresce sul pulsante e la stampa si annulla quando è pieno. Un tocco più breve mostra solo il
suggerimento di tenere premuto. Dalla tastiera o con uno screen reader, Annulla apre invece una conferma.

### Prima che parta una stampa

Quando avvii una stampa, la finestra di conferma controlla cosa potrebbe rovinarla: Klipper non pronto, un oggetto più alto
della stampante, un file preparato per un altro ugello, temperature oltre i limiti della stampante, layer troppo spessi per
l'ugello, modifiche che aspettano ancora `SAVE_CONFIG`. Non blocca niente: decidi tu. Se è tutto a posto, lo dice una riga.

### Escludere un oggetto

Se lo slicer dà un nome agli oggetti (PrusaSlicer, OrcaSlicer, SuperSlicer: *Label objects*; Cura con un plugin) e
`printer.cfg` ha `[exclude_object]`, la card della stampa offre **Escludi un oggetto**. Una mappa del piatto mostra gli
oggetti (quello in stampa in blu): scegline uno e **Escludilo**. Gli altri vanno avanti; quello escluso non si può rimettere
in quella stampa.

### Pausa a un layer

Per inserire un dado o un magnete, o per cambiare colore, premi **Pausa a un layer** sulla card della stampa (sul telefono, sotto **Pausa**). Scegli **Al
prossimo layer**, oppure scrivi il numero di un layer e premi **Pausa a questo layer**. La stampa si ferma quando quel layer
comincia, prima che venga stampato. Il pulsante poi dice che cosa è impostato, e **Togli la pausa** la toglie. La pausa la
fa Klipper, quindi funziona anche con tutte le pagine chiuse. Quello che hai chiesto in una stampa non ferma la successiva.

Servono due cose:

- due macro, `SET_PAUSE_NEXT_LAYER` e `SET_PAUSE_AT_LAYER`. Molte stampanti le hanno già. Se la tua non le ha, le crea
  [Funzioni della stampante](#funzioni-della-stampante);
- uno slicer che dice i layer a Klipper: `SET_PRINT_STATS_INFO TOTAL_LAYER=…` nel G-code di avvio e
  `SET_PRINT_STATS_INFO CURRENT_LAYER=…` nel G-code di cambio layer. La finestra avvisa quando il file in stampa non ha
  ancora detto nessun layer.

### Il visualizzatore del G-code

**Vedi i layer** (nel menu di un file, nella card della stampa, *Layer* nel pannello dei file sul computer) disegna il file
visto dall'alto, un layer alla volta. Il cursore, ‹ › o le frecce della tastiera scelgono il layer. Le linee hanno il colore
del loro tipo (pareti esterne e interne, superfici sopra e sotto, riempimento, ponti, supporti, skirt e brim); tocca un tipo
nella legenda per nasconderlo. Il layer sotto è grigio, gli spostamenti a vuoto si vedono a richiesta. Pizzica o usa la
rotellina per lo zoom, trascina per spostarti.

**3D** (accanto al numero del layer) mostra i layer fino a quello scelto visti di sbieco: quello scelto nel colore
d'accento, quelli sotto più tenui. Trascina con un dito o con il mouse per girarlo, pizzica o usa la rotellina per lo
zoom; un doppio tocco lo rimette com'era. Con *Layer sotto* spento resta solo il layer scelto.

Mentre quel file è in stampa, **Segui la stampa** mostra il layer corrente, cosa è già stampato e dove sta l'ugello.

### Com'è andata la stampa?

A fine stampa una card in cima alla Home chiede com'è andata: *Andata bene*, oppure *C'era un problema* (di che tipo e da
quale foto si vedeva: la foto è grande, con il cursore e ‹ › subito sotto, e un tocco la ingrandisce a tutto schermo). Un
problema senza una foto scelta non insegna niente al monitor. È
facoltativa: *Salta*, oppure *Non chiedere più*. Le tue risposte aiutano il monitor IA
a imparare e a misurarsi ([guida, capitolo 5](GUIDA.md#insegnargli-comè-la-tua-stampante)).

### Finestre aperte dalle macro

Alcune macro ti chiedono qualcosa in una finestra con dei pulsanti (cambi filamento, Happy Hare, RatOS, Klippain e altri
pacchetti di macro usano le azioni *prompt* di Klipper). La finestra si apre su ogni telefono e computer, torna se ricarichi
la pagina e si chiude quando la macro ha finito.

## Telecamera

*Telefono: Home. Computer: Dispositivo, il riquadro grande.*

- **Il menu della telecamera**: con più telecamere scegli quale guardare. La scelta resta su questo dispositivo.
- **Tutte le telecamere**: con due o più telecamere il menu ha **Tutte le telecamere**, una griglia con ogni telecamera
  (una colonna su un telefono, due su un computer), ciascuna al massimo a 5 immagini al secondo; un tocco su un riquadro
  la rende l'unica telecamera. Resta su questo dispositivo.
- **Il pulsante della luce** accende e spegne le luci segnate *Comandata dal pulsante tondo*; la freccia accanto apre tutte
  le luci, con luminosità, colore e scene (vedi [Luci](#luci)).
- **⋮** (sul telefono): schermo intero e finestra piccola.
- **⛶ Schermo intero**. Nell'app Android spariscono le barre e lo schermo gira in orizzontale. In un browser che non può
  girare lo schermo (un iPhone, per esempio) gira l'immagine stessa, per riempire un telefono tenuto di traverso; ↻ lo
  disattiva. Un tocco mostra i pulsanti; ⤡, Esc o il tasto indietro escono.
- **Finestra piccola** (telefono, nel menu ⋮): l'immagine passa in una finestrella sopra la
  barra delle pagine e resta lì su ogni pagina, così guardi la stampa mentre usi le altre. Un tocco sulla finestrella la
  riporta nella Home.

Le impostazioni della telecamera sono in [Impostazioni → Telecamera](#telecamera-1).

### La striscia dell'IA

*Telefono: Home, sotto la telecamera. Computer: Dispositivo, sotto il pannello della telecamera.*

Una striscia che dice cosa fa il monitor IA: guarda, in pausa, non vede la stampa, spento, in attesa di una stampa. Mentre
guarda, una piccola barra mostra l'ultimo punteggio di chi sorveglia: il modello locale, con i suoi segni «dubbio» e
«sicuro», oppure l'IA online, con l'ora del suo sguardo e la fiducia da cui è un problema. Accanto compare l'ultimo allarme
dell'IA online. Un tocco apre il pannello del monitoraggio IA. Nella pagina Sistema non c'è più una card IA a parte.

<p align="center"><img src="images/ai-strip-it.jpg" alt="La telecamera e la striscia dell'IA durante una stampa" width="300"></p>

## Temperature, ventole e dispositivi

### Riscaldatori e temperature

*Telefono: Home. Computer: Dispositivo.*

La card dei riscaldatori mostra ugello e piatto: toccane uno per impostarne la temperatura. Durante una stampa la card è
piegata in una riga con le temperature; un tocco la apre e si richiude alla stampa dopo. La card **Temperature** elenca
ogni riscaldatore e sensore che Klipper conosce (anche `heater_generic`, `temperature_fan`, `temperature_sensor`; i nomi che
cominciano con `_` restano nascosti) con temperatura, obiettivo e potenza, e un grafico degli ultimi 5, 10 o 20 minuti.
L'obiettivo è tratteggiato nello stesso colore. Un dito o il puntatore sul grafico leggono i valori di quel momento. Tocca un
nome per nascondere o mostrare le sue linee, tocca un obiettivo per cambiarlo.

La finestra della temperatura ha **Calibra PID** per un ugello o un piatto che Klipper regola con il PID (non per i
riscaldatori `watermark` o MPC, e non per un ospite). L'obiettivo parte dalla temperatura del primo materiale. Per
l'ugello, imposta prima la ventola del pezzo come quando stampi: il test usa la ventola com'è. **Avvia** chiede conferma,
poi invia `PID_CALIBRATE`; la finestra mostra la temperatura in tempo reale e **Ferma** (dopo una domanda) fa un arresto
d'emergenza: Klipper si spegne e serve un riavvio del firmware, perché durante la misura non accetta altri comandi. Chiudere la
finestra non ferma il test; **Calibra PID** la riporta. Quando Klipper riporta il risultato, la finestra mostra Kp, Ki e Kd e
**Salva in configurazione** fa la solita domanda e invia `SAVE_CONFIG`. Non è offerto durante una stampa, e una stampa che
parte mentre la finestra aspetta **Avvia** la chiude.

### Ventole

*Telefono: Home, nella card dei riscaldatori. Computer: Dispositivo.* La ventola del pezzo e le altre ventole comandate da
Klipper, con la loro velocità. Puoi cambiare la ventola del pezzo e ogni `[fan_generic]`, tranne quella dei driver e quelle che
raffreddano l'hotend (con hotend, heatbreak, heatsink, cold end o extruder nel nome). Le altre si possono solo leggere. Un blocco evita di cambiare la velocità per sbaglio mentre scorri la pagina.

### Dispositivi

*Telefono: Controllo. Computer: Dispositivo, sotto le ventole.* Compare solo quando c'è qualcosa:

- i dispositivi `[power]` di Moonraker (prese smart, relè): spegnerli chiede conferma, perché potrebbe essere l'alimentazione
  della stampante;
- gli `[output_pin]` di Klipper: un interruttore, o un cursore per un pin PWM;
- i sensori del filamento, con il loro stato e un interruttore per accenderli o spegnerli.

## Muovere e calibrare

### Muovere la stampante

*Telefono: Home. Computer: Dispositivo.*

La croce X/Y e i pulsanti Z muovono di 1 o 10 mm (50 e 100 mm si aggiungono in *Impostazioni → Movimento*). **Home** fa
l'homing di tutti gli assi. Il verso delle frecce Z dipende da cosa muove Z: con il piatto che si muove, ↑ alza il piatto
verso l'ugello; con la testina che si muove, ↑ alza la testina. *Impostazioni → Movimento* lo legge da Klipper o te lo fa
scegliere.

Durante una stampa al posto dei movimenti c'è lo **Z-offset** (muovere la testina durante una stampa la rovinerebbe).

### Z-offset

Abbassa o alza l'ugello mentre stampa (baby stepping), a passi da 0,01 a 0,1 mm. Il nuovo valore vale finché Klipper non si
riavvia. Per tenerlo, a fine stampa **Salva offset** lo scrive in `printer.cfg` (con `SAVE_CONFIG`, che riavvia Klipper, per
questo non viene mai offerto durante una stampa).

### Livellamento

*Il pulsante Calibra della card Movimento.* Offre quello che ha la tua stampante:

- **Z tilt adjust** (`[z_tilt]`) e **Quad gantry level** (`[quad_gantry_level]`);
- **Bed screws adjust** (`[bed_screws]`, per le stampanti senza sonda): l'ugello si ferma sopra ogni vite e una finestra ti
  dice cosa fare con un foglio di carta. Rispondi *Regolata* se hai girato la vite, *Accetta* se andava già bene. Klipper fa
  un altro giro finché un giro intero non viene accettato;
- **Axis twist compensation**: con una sonda Cartographer la sua calibrazione automatica, altrimenti quella di Klipper, con
  la stessa prova del foglio in qualche punto. Poi `SAVE_CONFIG`.

### Mesh del piatto

*Telefono: Controllo. Computer: Calibrazione.*

La mappa dell'altezza del piatto, in 2D (vista dall'alto, il fondo del piatto in alto, il valore di ogni punto; tocca un
punto per vedere dov'è) o in 3D (trascina per girarla, pizzica o usa la rotellina per lo zoom, ↻ per tornare). Mostra i punti
misurati o la mesh interpolata che usa Klipper, con minimo, massimo e differenza.

**Calibra mesh** chiede il nome del profilo (e *Adattiva*: solo dove stanno gli oggetti della prossima stampa).
**Salva come…** tiene come profilo la mesh in uso, **Rimuovi** smette di usarla. In Profili: carica, rinomina o elimina i
profili di `printer.cfg`. Queste modifiche le scrive `SAVE_CONFIG` (il pulsante salva in alto).

<p align="center"><img src="images/bedmesh-it.jpg" alt="La card della mesh del piatto in 3D" width="560"></p>

### Input shaper

*Telefono: Controllo. Computer: Calibrazione.* Con un accelerometro, **Misura X** e **Misura Y** lanciano il test delle
risonanze di Klipper (`SHAPER_CALIBRATE`). Il risultato è un grafico delle vibrazioni a ogni frequenza, con quello che resta
dopo lo shaper consigliato da Klipper e le fasce che contano per le tue stampe. Una tabella confronta gli shaper (frequenza,
vibrazioni rimaste, smussatura, accelerazione massima). **Salva** scrive lo shaper scelto nella configurazione e lo applica
subito, con il rapporto di smorzamento nella stessa sezione `[input_shaper]` (0,1 per il risultato di Klipper, altrimenti
quello misurato). Poi chiede di riavviare Klipper, che fino ad allora tiene i valori di prima e li riscrive al suo prossimo
`SAVE_CONFIG`. Se nel frattempo è partita una stampa, dice di riavviare dopo la stampa. Con Shake&Tune installato, un selettore in cima sceglie lo strumento che misura (la scelta resta su questo
dispositivo). Shake&Tune ha le sue impostazioni (`FREQ_START`, `FREQ_END`, `HZ_PER_SEC`, `ACCEL_PER_HZ`, `SCV`,
`MAX_SMOOTHING`, `Z_HEIGHT`; vuoto vuol dire il suo valore predefinito), mostra l'ultimo grafico dell'asse e i suoi consigli
come scelte. I suoi numeri si leggono dalla console e restano in `tune_results.json`. Misurare e salvare sono rifiutati
durante una stampa o una pausa e mentre una misura è in corso; un ospite può solo guardare.
Con Wobblescope installato (la sua pagina trovata), il selettore ha un terzo strumento. Scegli i chip (tutti spuntati di
base) e il modo (scansione o impulso), e puoi cambiare `freq_start`, `freq_end`, `hz_per_sec` e `accel_per_hz`. La card segue
la sessione finché gira, ha un arresto di emergenza dietro una conferma e offre «Analizza in Wobblescope» quando la sessione
è chiusa (l'analisi vera e propria si fa nella pagina di Wobblescope). I suoi risultati salvati sono elencati, disegnati con
lo stesso grafico (una linea per chip e asse) e salvati come quelli degli altri strumenti, smorzamento compreso. Un ospite
può solo guardare. Se il plugin non risponde, o risponde 401 o 403, la card lo dice in una riga semplice.

### Sonda

*Telefono: Controllo. Computer: Calibrazione.* Per le sonde a scansione: Cartographer e Beacon con i loro plugin (KlippEye
non li installa) e le sonde eddy di Klipper. Se una stampante ne ha più di una, la scheda è per la prima di queste. Ha una
riga per la scansione e, per Cartographer e la sonda eddy, una per il tocco. Cartographer e Beacon possono tenere più
modelli: in quel caso un menu sulla riga ne usa un altro subito. Dopo un riavvio Klipper ne carica da solo uno solo
(`default`, o il `default_model_name` di Beacon), quindi gli altri vanno scelti di nuovo. Dell'ultima prova di precisione si
vedono la differenza in mm, un giudizio (fino a 0,010 mm buona, fino a 0,025 accettabile, oltre scarsa), quante misure e
quando.

**Calibra** apre i passi. Ognuno chiede conferma prima di mandare qualcosa, fa prima l'homing che serve e mostra le parole
di Klipper se rifiuta.

- Cartographer: la scansione (con il foglio, o con il tocco quando il tocco è calibrato), il tocco e il salvataggio in
  `printer.cfg`, che riavvia Klipper. Il tocco vuole l'ugello sotto il limite di `[cartographer touch]` (150 °C se non è
  scritto). La ricerca della soglia dura qualche minuto e ha una finestra sua, con una colonna per ogni soglia provata.
  Prima della fine la ferma solo l'arresto di emergenza. La finestra ritorna dopo una ricarica della pagina.
- Beacon: la scansione, con il contatto o con il foglio, poi il salvataggio. Il contatto vuole l'ugello sotto
  `contact_max_hotend_temperature` di `[beacon]` (180 °C se non è scritto).
- Sonda eddy: la corrente della bobina, la scansione (con il foglio, o con il tocco quando c'è una soglia) e il tocco.
  Non c'è un passo per salvare: finito un passo il suo pulsante diventa **Salva e riavvia**, e gli altri aspettano. Il
  tocco compare solo se il tuo Klipper ce l'ha, vuole la scansione salvata e il `position_min` di `[stepper_z]` sotto 0
  (su una delta, `minimum_z_position` di `[printer]`). Se la sonda è anche l'endstop di Z, la stampante non può fare
  l'homing di Z prima della prima scansione: per la corrente della bobina porta la testina a mano. La prima scansione
  chiede qualche comando scritto a mano, dalla guida di Klipper sulle sonde eddy.

A Cartographer e Beacon puoi dare un nome al modello. **Verifica** misura la precisione al centro del piatto. La scheda è
bloccata durante una stampa e mentre Klipper è occupato. Un ospite può solo guardare.

### Driver dei motori

*Telefono: Controllo. Computer: Calibrazione.* Imposta TMC Autotune (klipper_tmc_autotune, che KlippEye non installa). La
scheda compare sulle stampanti con un driver TMC dove il plugin è sul Raspberry o la configurazione ha già una sezione
`[autotune_tmc]`. I driver impostati allo stesso modo stanno su una riga: X con Y, i motori di Z, ogni estrusore. Una riga
senza motore mostra il chip del driver; una con il motore mostra il modello, la modalità con cui lavora, la corrente di
marcia e, su un TMC2240, la temperatura.

Un tocco sceglie il motore dall'elenco del plugin (si cerca per modello; c'è anche un tuo `[motor_constants]`), come deve
lavorare (Auto, Silenzioso, Prestazioni) e la tensione al driver, da 10 a 60 V. In un gruppo si può impostare solo il primo
motore. Un motore che a quella tensione fermerebbe Klipper non si può scegliere. La scelta resta nella scheda fino a
**Rivedi e salva**, che elenca cosa cambia: CoolStep spento dove lavora la correzione di fase, la sensibilità dell'homing
senza endstop che resta, una velocità di homing troppo bassa, le tue righe `driver_*` che non contano più, e le righe
scritte con il loro file. **Salva e riavvia** scrive la configurazione dove Klipper la legge (la versione di prima resta in
Config) e riavvia Klipper. La scheda è bloccata durante una stampa e mentre Klipper è occupato. Un ospite può solo
guardare. Se poi la correzione di fase segnala un problema su un motore regolato, la scheda dice che va calibrata di nuovo,
con **Calibra**.

### Correzione di fase

*Telefono: Controllo. Computer: Calibrazione.* Solo sulle stampanti con il plugin klipper-phase-correction. Mostra se la
correzione è attiva e su quanti motori. **Attiva** e **Spegni** chiedono conferma e sono bloccati durante una stampa. Un
motore spento mostra accanto a sé il motivo dato dal plugin. Senza una calibrazione salvata la scheda lo dice e non ha
interruttore. Legge il plugin quando si apre e dopo il riavvio di Klipper, poi lo segue in diretta. **Calibra** e **Verifica** aprono una
finestra: motore, numero di punti (da 2 a 15), velocità minima del motore, velocità massima di prova (mai sopra ciò che il
limite della testa permette), limite di velocità della testa, altezza Z, accelerazione, accelerometro, modello, «Verifica
alla fine», ripetizioni e scansione fine. Lasciati vuoti, i campi di velocità mostrano le velocità predefinite del plugin e
una riga sotto elenca quelle che la prova misurerà. Viene inviato solo ciò che è cambiato. Mostra il tempo stimato, chiede
conferma prima di partire e fa prima l'homing se la stampante non lo ha fatto. Una prova, anche se avviata dalla console o
dal pannello del plugin, mostra punto, velocità e tempo rimasto entro circa un secondo e blocca i pulsanti finché Klipper è
occupato. Si può fermare dopo il punto in corso.
I rapporti mostrano, per ogni motore, l'ultima verifica (variazione della vibrazione del motore con il suo intervallo, di tutte le vibrazioni,
la velocità più debole), un grafico di spenta e accesa per velocità (asse logaritmico, l'intervallo come fascia) e l'immagine
del plugin nel visualizzatore. Un rapporto fatto con tabelle diverse da quelle caricate dice «tabelle precedenti»; una
calibrazione più recente di ogni verifica dice «stima, non verificata». I rapporti si leggono quando la card si apre e quando una
prova finisce. Il pulsante del pannello apre la pagina del plugin, che KlippEye serve da sé a `/server/phase-correction/` sul proprio indirizzo.

### Finecorsa e sonda

*Telefono: Controllo. Computer: Calibrazione.* Lo stato di ogni finecorsa e della sonda Z. Si leggono solo quando premi
**Aggiorna**, e non durante una stampa.

## Estrusore, regolazioni e bobine

### Estrusore

*Telefono: Controllo. Computer: Dispositivo.* Estrudi e ritrai a mano, con la lunghezza e la velocità che scegli. L'ugello
deve essere caldo.

### Regolazioni

*Telefono: Controllo. Computer: Dispositivo.* Cambia alcune cose anche durante una stampa: i fattori di velocità e di
flusso, il pressure advance e il suo smooth time, i limiti della macchina (velocità, accelerazione, velocità negli angoli,
minimum cruise ratio) e la retrazione del firmware (quando c'è `[firmware_retraction]`). Sotto ogni valore vedi quello di
`printer.cfg`; la freccia tonda lo rimette. Non si scrive niente in `printer.cfg`: un riavvio di Klipper riporta i suoi
valori.

### Bobine (Spoolman)

*Telefono: Home. Computer: Dispositivo.* Se Moonraker ha `[spoolman]`, la card **Bobina** mostra la bobina in uso con il suo
colore, il produttore, il materiale e quanto ne resta. **Cambia bobina** elenca le bobine (le ultime usate per prime, con una
ricerca): toccane una e Moonraker conta su di essa il filamento di ogni stampa. **Nessuna bobina** non ne seleziona nessuna.

### Unità multimateriale

Con Happy Hare (MMU) o AFC (Box Turtle, Night Owl…), una card mostra gli ingressi con colore, materiale e stato, cosa è
caricato e cosa sta facendo l'unità, e i comandi di tutti i giorni: cambio utensile, scelta dell'ingresso, carica, scarica,
homing, recupero.

## Macro e console

### Macro

*Telefono: Controllo. Computer: Calibrazione.*

Le tue macro come pulsanti. **Impostazioni → Macro** (o l'ingranaggio della card) sceglie come:

- **Tutte le macro** in una card; spegni quelle che non usi mai. Le macro che cominciano con `_` non si vedono mai;
- **Gruppi**: card tue, ognuna con un nome, un colore, le macro che scegli nell'ordine che vuoi, e quando si vede (ferma, in
  stampa, in pausa). Per esempio le macro del filamento anche in pausa, le calibrazioni solo da ferma.

Una macro con parametri ha un ⚙ accanto al nome: apre un modulo con i valori da mandare. La scelta è la stessa su ogni
dispositivo.

### Console

*Telefono: Controllo. Computer: la barra in basso (la sua freccia apre tutto il log).*

Scrivi G-code o nomi di macro; un tocco su un comando precedente lo rimette nel campo. Nel titolo: cancella (svuota la
vista), le opzioni (*Scorrimento automatico*, *Più recenti in alto*, *Mostra le temperature*, tenute su questo dispositivo) e
lo schermo intero.

## File

### File di stampa

I file G-code sulla stampante, una cartella alla volta: prima le sue cartelle, poi i suoi file. **Cartella superiore**
torna su, e il menu **Nuovo** ha **Nuova cartella** e **Carica file**. La ricerca guarda in tutte le cartelle (anche per nome della
cartella); l'ordine è più recenti, più vecchi, nome, tempo di stampa, filamento, dimensione o ultima stampa. Una pressione
lunga su un file apre il suo menu:

- **Dettagli**: cartella, dimensione, date, slicer, tempo stimato, altezze dei layer, altezza dell'oggetto, filamento (tipo,
  lunghezza, peso), ugello, temperature del primo layer, con *Avvia stampa*;
- **Vedi i layer** (il [visualizzatore del G-code](#il-visualizzatore-del-g-code)), **Aggiungi alla coda**, **Programma la
  stampa**, **Apri nell'editor**, **Rinomina**, **Sposta in…**, **Elimina**.

Un tocco apre una cartella; il suo pulsante ⋯ ha **Rinomina**, **Sposta in…** ed **Elimina** (la cartella e tutto quello che
contiene, con una conferma prima). Un file o una cartella che aspetta in coda o tra le stampe programmate non si rinomina né
si sposta finché non lo togli da lì, e nemmeno il file in stampa. Si può invece eliminare: la domanda di conferma lo nomina,
perché la coda si ferma quando arriva a un file che non c'è più e una stampa programmata non parte. Un nome nuovo di file
tiene la sua estensione (`.gcode`, `.g`, …).

Sul computer il pannello accanto all'elenco ha gli stessi pulsanti. I file arrivano alla stampante dal tuo slicer, come
sempre, oppure da qui: **Nuovo**, **Carica file**, o i file trascinati dal computer sulla pagina.

**Seleziona** (sul telefono, il pulsante tondo con la spunta) lavora su più file insieme. Da lì un tocco su un file lo seleziona e non avvia mai una stampa, e la barra
dice quanti sono selezionati: **Tutti** (tutti i file che corrispondono, anche quelli dietro *Mostra altri*),
**Sposta in…**, **Elimina** e **Fatto**. Elimina chiede conferma una volta sola. I file vanno uno dopo l'altro; quelli che
non possono, come quello in stampa, restano selezionati, con i loro nomi e il motivo. La selezione finisce con **Fatto**,
con il tasto indietro, o quando cambi cartella o ricerca. Le cartelle non si selezionano.

#### Caricare

I file vanno nella cartella sullo schermo, e mentre trascini la card la nomina. Ogni file ha la sua riga con una barra, la percentuale,
il tempo che manca e la velocità; se ne caricano due alla volta e gli altri aspettano nelle loro righe. Un file che fallisce
resta con il motivo e un pulsante **Riprova** che rimanda solo quel file. Quando è arrivato la riga mostra il tipo e la
dimensione, con una piccola anteprima per le immagini, e le righe spariscono qualche secondo dopo l'ultima. I file di
configurazione usano le stesse righe.

<p align="center"><img src="images/files-it.jpg" alt="La pagina File sul computer" width="640"></p>

### Coda di stampa

Se `moonraker.conf` ha `[job_queue]`, il menu di un file offre **Aggiungi alla coda**, con il numero di copie. Mentre ci sono
lavori in attesa, la card **Coda di stampa** in cima a File li mostra in ordine con i loro tempi: spostali, toglili,
**Avvia la coda**, **Metti in pausa la coda**, **Svuota**.

Moonraker non avvia da solo il lavoro successivo, a meno che non lo dica `moonraker.conf`:

```
[job_queue]
automatic_transition: True
```

Senza quella riga ogni lavoro ti aspetta. Aggiungere un file non avvia niente e la card ha **Stampa il prossimo**, che avvia un
lavoro quando la stampante è libera. Dopo aver cambiato il file riavvia Moonraker.

### Stampe programmate

**Programma la stampa** (nel menu di un file) fa partire una stampa da sola nel giorno e all'ora che scegli. L'elenco lo tiene
il Raspberry, quindi non serve lasciare aperto niente. Se a quell'ora la stampante è occupata, Klipper non è pronto o KlippEye torna
disponibile con più di 10 minuti di ritardo (il Pi era spento), la stampa non parte più tardi da sola (il piatto
potrebbe non essere libero): la card dice che è saltata e perché.

### Cronologia

In cima a File un selettore passa da *File di stampa* a **Cronologia**. Le statistiche: numero di stampe, tempo di stampa,
filamento usato, stampa più lunga e media, come sono finite, e un grafico degli ultimi 14 giorni. Sotto, l'elenco delle
stampe con ricerca e filtri. Tocca una stampa per i dettagli, una nota (la vedono tutti i dispositivi), **Stampa di nuovo** o
**Rimuovi**. *Azzera* rimette a zero i totali di Moonraker. Senza `[history]` in `moonraker.conf`, la pagina ti dice di
aggiungerlo.

### Manutenzione

Sotto la cronologia, promemoria come «ingrassa le guide ogni 200 ore di stampa» o «cambia l'ugello ogni 2 km di
filamento». Ognuno conta ore di stampa, metri di filamento o giorni dall'ultima volta che l'hai fatto. Quando uno scade, un
messaggio lo dice una volta al giorno; **Fatto** lo fa ripartire.

Con Shake&Tune installato, una riga **Cinghie** mostra l'ultimo risultato (quanto sono simili le cinghie, salute
meccanica, data, grafico) e **Misura le cinghie** (`COMPARE_BELTS_RESPONSES`, dopo una domanda, non durante una stampa o
un'altra misura). **Aggiungi un promemoria** aggiunge «Check the belts» ogni 200 ore di stampa; un nuovo risultato lo segna
come fatto. Con il solo Wobblescope la riga rimanda alla sua pagina.

### Timelapse

Con moonraker-timelapse installato, File ha una parte **Timelapse**:

- i video (toccane uno per guardarlo a schermo intero, *Scarica*, elimina);
- le foto dell'ultima stampa non ancora diventate un video, con **Crea il video**;
- le impostazioni (anche in *Impostazioni → Telecamera → Timelapse*): acceso o spento, quale telecamera, una foto a ogni
  layer o a intervalli, parcheggio della testina per la foto e dove, video alla fine, foto al secondo o durata del video,
  qualità, e in **Avanzate** tutte le altre.

**Salva e riavvia Moonraker** scrive le modifiche nella sezione `[timelapse]` di `moonraker.conf` (solo quelle diverse dai
valori predefiniti; il resto del file resta com'è) e riavvia Moonraker. Non si può fare durante una stampa. Se `printer.cfg`
non ha `[include timelapse.cfg]`, la pagina lo dice. Senza moonraker-timelapse, la pagina spiega come installarlo.

## File di configurazione ed editor

### File di configurazione

*Telefono e computer: Config.* Prima le cartelle, poi i file. Il pulsante ⇅ sceglie l'ordine (nome, ultima modifica,
dimensione) e se mostrare le copie di sicurezza (i `printer-AAAAMMGG_HHMMSS.cfg` scritti da `SAVE_CONFIG`, `.bak`, `.bkp`…) e
i file nascosti. Una riga sotto l'elenco dice quanti ne restano fuori; toccala per vederli.

Quando Klipper segnala avvisi sulla configurazione (un'opzione obsoleta o rinominata, per esempio), una card sopra l'elenco
li mostra uno per uno, con il file e la riga della sua sezione. **Apri** apre l'editor in quel punto, e la scheda Config
porta il numero degli avvisi. Vengono letti all'apertura della dashboard e dopo ogni riavvio di Klipper.

**Nuovo** crea un file o una cartella vuoti, oppure carica file da questo dispositivo (anche più insieme). Il menu di un file
lo apre nell'editor, lo scarica, lo rinomina, lo sposta o lo elimina. Per i file che Klipper e Moonraker leggono all'avvio
(`printer.cfg`, `moonraker.conf`), KlippEye ti avvisa prima di uno spostamento, di un nome nuovo o di un'eliminazione che
impedirebbe alla stampante di partire.

### L'editor

I file di configurazione e di G-code si aprono nell'editor della dashboard (CodeMirror 6): numeri di riga, colori per
sezioni, chiavi, pin, valori, commenti, G-code e il Jinja2 delle macro.

- La freccia accanto a una `[sezione]` la chiude. Il menu ⋯ può chiudere o aprire tutte le sezioni, e **Vai alla sezione**
  le elenca tutte (toccane una per saltarci).
- **A cosa serve questa sezione (documentazione)** (nel menu ⋯) apre la documentazione della sezione in cui sta il cursore: il Config
  Reference di Klipper per i file `.cfg`, la pagina di configurazione di Moonraker per `moonraker.conf`.
- **Cerca e sostituisci** (la lente o Ctrl+F), **Annulla / Ripeti** (Ctrl+Z / Ctrl+Y), **Commenta / Decommenta**
  (Ctrl+/), **Salva** (Ctrl+S) e **Salva e riavvia**.
- **Versioni precedenti** (nel menu ⋯): prima che l'editor scriva un file di configurazione, KlippEye tiene il testo che
  aveva (le ultime 30). Per `printer.cfg` elenca anche le copie di sicurezza di Klipper. L'elenco mostra cosa cambia rispetto
  al testo nell'editor e rimette nell'editor una versione precedente. Non si scrive niente finché non premi Salva.

## Sistema

*Telefono e computer: Sistema.*

- **Annunci di Moonraker**: quello che Moonraker pubblica (un cambiamento di Klipper che richiede un'azione da parte tua, un avviso di
  sicurezza), ciascuno con **Leggi** (la sua pagina, in una nuova scheda) e **Ignora**. Uno importante mette un puntino
  sulla scheda Sistema. Gli ospiti possono leggerli, non ignorarli. Senza annunci, o con un Moonraker che non li ha, la
  card non c'è.
- **Pagine dei plugin**: pulsanti che aprono, in una nuova scheda, le pagine dei plugin installati sulla stampante: il
  pannello della correzione di fase e Wobblescope. KlippEye trova i loro indirizzi nei siti del server web, quindi non
  serve scrivere nulla. La card è in fondo alla pagina e non c'è se non trova nessuna pagina di plugin.
- **Il Raspberry**: carico del processore e memoria.
- **MCU e firmware**: le versioni delle schede.
- **Aggiornamenti dei programmi della stampante**: Klipper, Moonraker e gli altri gestiti da Moonraker, con conferma,
  avanzamento e la possibilità di tornare indietro. L'aggiornamento di KlippEye è in *Impostazioni → Aggiornamenti*.
- **Log di sistema**: i log di Klipper, Moonraker e crowsnest. Leggine uno nell'editor, scaricalo, o fallo analizzare all'IA (**Analisi
  errori e suggerimenti**, con un suo servizio e modello di IA: l'ingranaggio accanto).
- **Dispositivi collegati**: porte seriali (l'indirizzo da scrivere sotto `[mcu]` in `printer.cfg`), dispositivi
  USB, telecamere e le schede in attesa su una rete CAN (il loro `canbus_uuid`). Tocca un indirizzo per copiarlo.

## Impostazioni

**☰** in alto a sinistra. La ricerca in cima trova qualsiasi pagina, anche quelle dentro un'altra. Ogni pagina ha un **?** con
una breve spiegazione.

### Le tue stampanti

Le altre stampanti con KlippEye nella tua rete. Scrivi l'indirizzo di un'altra (la porta 8085 si aggiunge da sola): *Prova*
controlla che risponda, *Aggiungi* la mette nell'elenco. Poi un tocco sul nome nella barra in alto passa dall'una all'altra, e
la **Panoramica** le mostra tutte insieme. L'elenco è lo stesso su ogni dispositivo di questa stampante.

### Funzioni della stampante

Ogni stampante parcheggia, pulisce l'ugello, carica il filamento o accende la luce con le sue macro, oppure non lo fa. Questa
pagina dice cosa fa ogni pulsante della dashboard. KlippEye la compila da solo la prima volta, cercando i nomi più comuni
(`PARK`, `CLEAN_NOZZLE`, `LOAD_FILAMENT`, `M701`, `UNLOAD_FILAMENT`, `M702`, una coppia come `LIGHTS_ON` / `LIGHTS_OFF`).
Controllala una volta e premi **Va tutto bene**. Per ogni funzione:

- **Automatico**: quello che KlippEye ha trovato (o che non ha trovato niente, e il pulsante resta nascosto);
- **Macro**: una delle tue macro;
- **G-code**: qualche riga che scrivi nell'editor;
- **Non usata**: il pulsante è nascosto;
- **Crea una macro per questo**: KlippEye ne propone una (parcheggio dietro, scalda e carica, scalda e scarica, pulizia su
  una spazzola di cui scegli la posizione). Si apre nell'editor e, quando salvi, va in `klippeye_macros.cfg`, il file di
  KlippEye accanto a `printer.cfg`. La prima volta `printer.cfg` riceve `[include klippeye_macros.cfg]` in fondo, con una
  copia di sicurezza. Klipper legge la nuova macro dopo un riavvio: la pagina offre **Riavvia Klipper adesso** (non durante
  una stampa).

La riga **Pausa a un layer** dice se la stampante ha le due macro della [pausa a un layer](#pausa-a-un-layer). **Crea le
macro** le propone nello stesso modo. Il testo prende anche il posto di `SET_PRINT_STATS_INFO`, il comando di Klipper per i
layer. Se hai già una macro con quel nome, KlippEye non la sostituisce.
Una volta che KlippEye ha creato le macro, **Apri nell'editor** nella stessa riga mostra il loro testo, per cambiarlo.

<p align="center"><img src="images/functions-it.jpg" alt="Impostazioni, Funzioni della stampante" width="300"></p>

#### Luci

KlippEye trova le luci da solo: coppie di macro delle luci, uscite LED (`[led]`, `[neopixel]`, `[dotstar]`…) e pin con un
nome da luce. In **Luci** puoi rinominarne una, cambiare come si accende (un'uscita, due macro, G-code) e da dove si legge il
suo stato, toglierla o aggiungerne altre. *Cerca di nuovo le luci* torna a quello che trova KlippEye.

Il pulsante mostra sempre lo stato vero della luce, anche quando è stata accesa da un'altra parte (uno schermo sulla
stampante, la console, una macro). Le luci segnate *Comandata dal pulsante tondo* si accendono e spengono insieme dalla
telecamera. La freccia accanto apre tutte le luci, con luminosità, colore e scene: *Salva come scena* tiene sotto un nome
come sono le luci adesso, e un tocco le rimette così.

#### Cambio filamento

Il telefono riceve *Filamento esaurito* quando:

- un sensore del filamento dice che il filamento è finito durante una stampa;
- compare una riga della console che scegli (*Printer paused due to filament runout!* viene sempre riconosciuta). Per una
  macro tua (`M600`, la tua macro di fine filamento…), aggiungile una riga come `{action_respond_info("Cambio filamento")}`
  e scrivi qui le stesse parole. KlippEye non può avvolgere una macro tua: Klipper non partirebbe.

### Macro

Come si vedono le card delle macro: vedi [Macro](#macro).

### Movimento e Z-offset

Cosa muove Z (il piatto o la testina), i passi dei movimenti (si possono aggiungere 50 e 100 mm) e quelli della card dello
Z-offset.

Con Shake&Tune installato, *Velocità con meno vibrazioni* elenca gli intervalli di velocità dell'ultimo profilo delle
vibrazioni, dal migliore, con la simmetria e il grafico. Sono un consiglio per lo slicer: nella stampante non viene scritto
nulla. **Crea un nuovo profilo** (`CREATE_VIBRATIONS_PROFILE`, con le impostazioni che compili; quelle vuote usano i valori
di Shake&Tune) chiede conferma, porta la stampante a casa e la muove per diversi minuti. Resta spento durante una stampa e
mentre un'altra misura è in corso.

### Materiali

I materiali offerti nella finestra della temperatura. Li cambi, li aggiungi e li togli come vuoi. Un tocco su uno manda,
in quest'ordine, la temperatura di ugello e piatto, quella della camera di stampa e il G-code del materiale.

- **Camera di stampa**: una temperatura fino a 120°, che compare quando la stampante ha un riscaldatore per la camera,
  cioè un `heater_generic` con *chamber* o *enclosure* nel nome. 0 spegne il riscaldatore: un PLA lasciato a 0 spegne una
  camera calda. Un `temperature_fan` non conta: il suo comando va nel G-code.
- **G-code**: il pulsante di ogni materiale apre l'editor, per la velocità di una ventola, il pressure advance o altro,
  fino a 2000 caratteri. Parte dopo le temperature, anche durante una stampa.

Nella finestra ogni materiale mostra la temperatura della camera, se è sopra 0, e *G-code* se ne ha uno. Con Spoolman la
bobina in uso viene proposta per prima, con le temperature del suo filamento; imposta solo ugello e piatto.

### Telecamera

Il modo in cui si vede la telecamera (WebRTC, MJPEG, MJPEG adattivo, o una qualsiasi pagina web) e il suo indirizzo.
**Importa dalla stampante** prende le telecamere che Moonraker conosce (mezzo giro diventa specchio e capovolgi; una telecamera ruotata di 90° o 270° non viene importata). Lo snapshot (la foto singola) è quello che usa il
monitor IA: *Prova: scatta una foto* lo mostra come lo riceve il Raspberry. Ogni telecamera della stampante ha la sua pagina,
con i suoi ribaltamenti. Qui c'è anche il **Timelapse**.

### Monitor IA

La pagina scorre dall'alto in basso questi gruppi:

- **Acceso o spento.**
- **Chi sorveglia la stampa**: l'IA online, con ogni quanto guarda e quanto dura il piano gratuito del servizio a quel
  ritmo, oppure il Raspberry, che nel dubbio chiede all'IA online se glielo permetti.
- **Il servizio IA**: il servizio, il modello, le chiavi e i servizi di riserva. Le chiavi mostrano per prime Groq, Gemini,
  OpenAI, Anthropic, Mistral e OpenRouter, con i servizi che usi già; **Altri servizi** ha il resto.
- **Quando vede un problema**: solo una notifica, la pausa automatica, oppure pausa e annullamento automatici. Sotto, la
  fiducia minima, quali difetti contano e, quando sorveglia il Raspberry, i controlli di fila.
- **Come il Raspberry guarda la stampa**: che cosa guarda adesso OpenCV, e le pagine *Calibrazione della telecamera*, *Soglie
  del monitor* e *Modello locale*.
- **Misura il monitor IA**, con la pagina *Registrazioni*.

Se non è in uso né un'IA online (spenta, o senza chiave) né un modello locale, nessuno può giudicare la stampa: la pagina lo
dice.

La [guida](GUIDA.md#5-il-monitor-ia) spiega come configurarlo.

**Soglie del monitor** comincia con *Quanto è attento* (Pochi falsi allarmi, Equilibrato, Nota di più), che regola insieme
OpenCV e il modello locale. In *Regolazioni fini* ci sono i singoli numeri, raggruppati per quello che fanno: cosa conta
come cambiamento, lo sfondo e la luce, il modello locale, le pause, quando cominciano i controlli, e il rettangolo guardato
senza calibrazione. Un numero che con la tua configurazione non fa niente non viene mostrato.

**Modello locale** dice quale modello è in uso e come ha valutato l'ultima foto. Ha i suoi interruttori, *Prova adesso il
modello locale* sulla foto della telecamera, i falsi allarmi imparati e come dimenticarli, e l'apprendimento dalle tue
stampe.

### Notifiche

Dove arrivano (questo telefono con l'app, altri telefoni con ntfy, e Telegram, Discord, e-mail, Pushover o Gotify dietro
*Altri servizi*), quali, in che lingua, i loro testi e le tue notifiche in
più. Telegram, Discord, Pushover ed e-mail ricevono con ognuna una foto della telecamera
([cosa esce dal Raspberry](GUIDA.md#cosa-esce-dal-raspberry)). Altre due riguardano il plugin della correzione di fase: una quando finisce una calibrazione o una verifica (con la
variazione di vibrazione del motore), una quando spegne la correzione di un motore o segnala un guasto. Una notifica non
ha interruttore qui: quando il monitor IA non vede la stampa per 3 minuti ricevi un messaggio, e un
altro quando torna a vedere. Vedi la [guida, capitolo 6](GUIDA.md#6-le-notifiche-sul-telefono).

### Aspetto

- **Logo e nome** della stampante, nella barra in alto e nella scheda del browser.
- **Tema**: Scuro, Chiaro, oppure *Come il dispositivo*, che segue il telefono o il computer, anche quando cambia da solo la
  sera. L'editor del codice e la telecamera restano scuri.
- **Colore** di pulsanti, interruttori ed evidenziazioni: il viola del logo, blu, verde acqua, verde, ambra, rosa, o qualsiasi
  colore dalla ruota (uno troppo scuro o troppo chiaro viene corretto perché si legga bene).
- **Stile**: la stessa pagina con un altro aspetto: Classic (quello di partenza), Crystal, Tint, Carbon, Line, Cloud, Smoke,
  Aurora, Night (vetro scuro tinto del tuo colore), Block (contorni spessi e ombre nette), Visor (linee sottili su una
  griglia scura), Phosphor (uno schermo da terminale che brilla), Paper (carta e inchiostro), Dusk (un cielo viola che
  diventa rosa), Layer (un pezzo stampato, con le linee dei layer), Blueprint (un disegno tecnico), Circuit (un circuito
  stampato, con chip e contatti dorati), Alloy (il frontale di metallo di uno strumento), Steady (solo grigi, così ogni colore
  vuol dire un problema) o Darkroom (rosso su nero per la notte, nero su bianco di giorno). Con Darkroom anche la telecamera è
  rossa; a schermo intero tiene i suoi colori. In ogni stile il segno di ciò che è scelto, una pagina o
  un pulsante fra tanti, si allunga mentre passa al successivo, e le schede di una pagina salgono dal basso una dopo l'altra.
- **Mostra i suggerimenti**: nasconde i piccoli testi che spiegano come usare una pagina (*Tocca per modificare* e simili).

Colore, stile, tema e suggerimenti valgono per il dispositivo che stai usando.

#### Card e ordine delle pagine

Le card principali hanno in alto a destra una freccia che le chiude fino al titolo (restano così su questo dispositivo). In
*Aspetto → Card* un piccolo disegno di ogni pagina ti fa trascinare una card dalla sua maniglia (o spostarla con le frecce),
anche nell'altra colonna, e mostrarla o nasconderla con il suo interruttore. Telefono e computer tengono ognuno la
sua disposizione, salvata sul Raspberry: ogni indirizzo e ogni rotazione del telefono mostrano lo stesso ordine. La card
della stampa resta al suo posto. *Ordine predefinito, tutto visibile* chiede conferma, poi torna all'inizio.

Sul telefono la Home segue anche la stampante e mostra solo quello che serve in quel momento.

- Nessuna stampa in corso: la card **Prossime stampe** (il prossimo lavoro della coda e i tre file più recenti, ognuno con
  **Stampa**, che chiede conferma).
- Riscaldamento per una stampa: le card del movimento e della bobina si fanno da parte.
- In stampa: si fa da parte la bobina, la card del movimento diventa lo Z-offset e compare una card **Velocità e flusso**.
- Una stampa è appena finita (completata, annullata o fermata da un errore): per 30 minuti una card **Completata** mostra
  il file e il tempo di stampa, con **Com'è andata?**, **Stampa di nuovo** e **Raffredda** (ognuno chiede conferma) e
  **Fatto**. La chiude anche una nuova stampa o una temperatura alzata. Le stampe annullate o fallite hanno solo **Stampa
  di nuovo** e **Fatto**.
- In pausa: una card **Filamento** con **Carica**, **Scarica** e **Parcheggia**, solo se la stampante ha quelle funzioni
  (vedi [Funzioni della stampante](#funzioni-della-stampante)). Ognuna chiede conferma.
- Il monitor IA propone una pausa o un annullamento: la telecamera va in cima e le altre card si attenuano, tranne quella
  della stampa.

Una card che nascondi qui resta nascosta in ogni momento, e l'ordine è sempre il tuo. Le card scivolano al nuovo posto
invece di saltare. Sul computer le card che una stampa mette da parte vanno in fondo alla colonna laterale, sotto **Messe da
parte per ora**.

<p align="center"><img src="images/home-idle-it.jpg" alt="La Home senza stampa" width="260"></p>

### Menu ed elenchi

Ogni menu ed elenco di scelte funziona allo stesso modo: si apre verso l'alto quando sotto non c'è spazio, funzionano le
frecce, Home, Fine e Invio, Esc lo chiude e ridà il focus al pulsante. Un elenco con più di 10 scelte ha un campo di ricerca.

### Lingua

Inglese, italiano, spagnolo, tedesco, francese, portoghese (Brasile), polacco, russo, ucraino, cinese semplificato,
olandese, ceco, giapponese o turco, scelta su
ogni dispositivo. *Automatico* segue la lingua del dispositivo.

### Indirizzi

Solo per usare KlippEye fuori casa con una VPN: l'indirizzo del Raspberry nella rete di casa e nella VPN. Con la guida di
ZeroTier (*Da fuori casa con ZeroTier: la guida*), sei passi con i comandi da copiare. Vedi la [guida, capitolo 8](GUIDA.md#8-usarla-fuori-casa).

### Accesso

La password facoltativa e la password ospiti. Il pulsante mostra un cerchio che gira mentre salva e una spunta per 2
secondi dopo; una password sbagliata fa tremare il campo sbagliato, in questa pagina e in quella di accesso. Vedi la
[guida, capitolo 10](GUIDA.md#10-password-sicurezza-e-privacy).

### Home Assistant / MQTT

La stampante in Home Assistant o in un altro sistema di domotica. Vedi la [guida, capitolo 11](GUIDA.md#11-home-assistant-e-mqtt).

### Aggiornamenti

La versione installata e quelle nuove, il canale degli aggiornamenti, il ritorno alla versione precedente, il ripristino dei
file del programma, il riavvio dei servizi, l'app Android, il rapporto di diagnostica e il controllo automatico delle nuove
versioni. Vedi la [guida, capitolo 9](GUIDA.md#9-aggiornamenti).

### Configurazione guidata

Fa ripartire la [configurazione guidata](GUIDA.md#3-il-primo-avvio).
