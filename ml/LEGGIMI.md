# Il modello locale del monitor IA

*In English: [README.md](README.md).*

Il modello locale è un piccolo modello per immagini che gira sul Raspberry, senza internet e senza costi, e dice quanto è
probabile che una foto mostri una stampa fallita (spaghetti, pezzo staccato…). KlippEye ne ha già uno (`models/base/`):
questa cartella contiene gli strumenti che lo creano. Ti servono solo per addestrarne uno tuo, su un computer o su Google
Colab, con foto pubbliche e, se vuoi, con le tue; poi lo misuri sulle tue stampe prima di usarlo.

La rete è MobileNetV3-Small (licenza BSD): parte da ciò che sa già sulle immagini (ImageNet) e impara solo com'è una
stampa fallita. Sul Raspberry lo esegue OpenCV, già installato con KlippEye.

Il modo più semplice: apri [il notebook su Colab](https://colab.research.google.com/github/BotuPotto/KlippEye/blob/main/ml/KlippEye_modello_locale.ipynb)
ed esegui le celle dall'alto in basso (serve solo una chiave Roboflow gratuita).
Quando Colab non ha più GPU gratis, `ml/KlippEye_kaggle.ipynb` addestra su Kaggle partendo dai dati preparati dal notebook
di Colab (compressi e condivisi da Google Drive); gira in background, quindi una pagina chiusa non lo ferma.

1. Foto di stampe fallite e di stampe andate bene:
   - tutte le raccolte pubbliche di `ml/sources.json` insieme: `ROBOFLOW_API_KEY=… python ml/download.py` (in `ml/data/`,
     con `CREDITS.md` che elenca ogni licenza), poi `python ml/datasets.py --auto ml/data …`. Le classi si leggono dai
     nomi: i guasti che rovinano la stampa contano come «fallita», le stampe normali come «buona», i difetti di qualità
     restano fuori;
   - raccolte pubbliche: [Roboflow Universe](https://universe.roboflow.com), cerca «3D print failure», «spaghetti»; Download
     Dataset → formato YOLOv8. Controlla la licenza di ogni raccolta (molte sono CC BY 4.0). Per esempio
     [FDM Failures – Spaghetti](https://universe.roboflow.com/bu-engme500-vision-project/fdm-failures-spaghetti),
     [3D Printing Defects](https://universe.roboflow.com/3d-printing-monitoring-system-team-129-spring-2024-survm/3d-printing-defects-e2fsz),
     [3D Print Failure Detection](https://universe.roboflow.com/om-sakharkar-d0y3z/3d-print-failure-detection-pbxw5);
   - le tue stampe: copia la cartella dei dati di KlippEye dal Raspberry (`scp -r pi@ADDRESS:~/printer_data/klippeye ./klippeye-data`):
     le registrazioni con etichetta e le risposte a «Com'è andata la stampa?»;
   - foto che hai già diviso: una cartella con `ok/` e `fail/`;
   - stampe andate bene, da tante stampanti (1.130): `python ml/download.py --bambu` (o `--bambu-only`, senza chiave
     Roboflow) scarica anche il [Bambu Timelapse Dataset](https://huggingface.co/datasets/v2thegreat/bambu-timelapse-dataset)
     (la licenza è letta da una riga `license:` del README del dataset, e se manca o non è aperta il dataset viene escluso; ~3 GB) e prende
     8 foto da ogni timelapse; uno trovato due volte conta una volta. Nessun modello giudica i timelapse se non passi
     `--model CARTELLA` (un timelapse la cui ultima foto quel modello prende per un guasto va in `doubtful.txt`): il
     modello che stai sostituendo sceglierebbe da solo una parte dei propri dati. Scrivi quelli falliti in
     `ml/data/bambu-timelapses/failed.txt` dopo aver guardato `last-pictures/` (`python ml/contact_sheet.py ml/data/bambu-timelapses/last-pictures` le mette su fogli
     numerati). `--auto` le legge come stampe andate bene.

   Il modello base, quello distribuito a tutti, è addestrato su foto pubbliche e varie e, dalla 1.135.0, su alcune
   stampe giudicate dalla stampante dell'autore (`models/base/CREDITS.md`). Le stampe di ogni stampante vanno nel suo
   livello personale, che KlippEye impara sul Raspberry. Le raccolte la cui licenza non permette di condividere il modello
   (ShareAlike, NonCommercial, private) vengono cancellate di nuovo da `download.py`. Dalla 1.150.0 tiene una raccolta
   solo se la sua licenza è nota come aperta (CC BY 4.0, CC0, pubblico dominio, MIT, Apache): anche una licenza scritta
   con gli spazi, ODbL, GPL o una che non si trova resta fuori, e il log lo dice (`--any-licence` tiene tutto). Una
   raccolta il cui download si è interrotto viene scaricata di nuovo alla prossima esecuzione.

   Stampe tenute per misurare (1.150.0): `models/base/kept-out.txt` le elenca, l'inizio di un id per riga. `datasets.py
   --klippeye` salta ognuna e la risposta data sulla stessa stampa, e dice quante ne ha saltate. Anche una stampa
   registrata e con risposta ora conta come una sola, come in `evaluate.py`. 1.198.19: la protezione vale per ogni
   fonte: se il percorso di una foto contiene `/recordings/<id>/` o `/reviews/<id>/` di una stampa in elenco (una copia
   delle registrazioni data a `--folders`, per esempio), `datasets.py` si ferma prima di scrivere l'elenco, e
   `train.py` rifiuta un elenco che ne contiene una (un `prepared.zip` fatto altrove). Una foto incollata (`--paste`)
   prende il gruppo della foto su cui è incollata, così una quasi copia di una foto di addestramento non finisce mai
   tra le foto tenute da parte. Il notebook di Kaggle clona `main`.
2. L'elenco delle foto: `pip install -r ml/requirements.txt` poi
   `python ml/datasets.py --yolo ./spaghetti --klippeye ./klippeye-data --out ml/work`
   (`--fail-classes a,b` per nominare le classi di guasto di una raccolta; `--empty-is-ok` quando le sue foto senza riquadri
   sono stampe andate bene).
   Per un modello che funzioni su ogni stampante aggiungi `--hard-cases 0.3` (cose simili a un guasto che non lo sono: una
   linea di spurgo, un grumo di spurgo, un singolo filo sciolto, il contorno di un brim; disegnate sul 30% delle foto
   buone, e anche su qualcuna di quelle fallite, così un disegno da solo non dice nulla) e `--mine models/base` (le foto
   buone che il modello attuale prende per guasti pesano 3 volte di più nell'addestramento: i suoi errori). `--paste 0.2`
   incolla gli spaghetti ritagliati dalle foto pubbliche sul 20% delle foto buone (diventano fallite) e altrettanti pezzi
   di piano pulito allo stesso modo (restano buone): guasti in posti nuovi.
   I pezzi incollati di oggi sono toppe tonde che si vede che sono finte, quindi il modello distribuito è stato addestrato senza.
   Le raccolte pubbliche sono quasi tutte di guasti: i pezzi delle stesse foto lontani dai riquadri diventano gli esempi
   buoni, la foto intera si tiene solo quando il guasto ne copre almeno un quinto, e ogni raccolta dà al massimo 3000 foto
   (`--max-per-dataset`).
3. Addestramento: `python ml/train.py --manifest ml/work/manifest.csv --out ml/out/model`. Richiede da minuti a un'ora su
   una CPU, molto meno su [Google Colab](https://colab.research.google.com) con la sua GPU gratuita. Scrive `model.onnx` +
   `model.json` e controlla che OpenCV risponda come PyTorch. I punteggi sono calibrati (temperature scaling, messo dentro
   il modello: un 70% è giusto circa 7 volte su 10), e la soglia è la più bassa che tiene 9 allarmi su 10 giusti prendendo
   per guasti al massimo 3 foto buone su 100.
4. Misura: `python ml/evaluate.py --model ml/out/model --data ./klippeye-data` dà, per varie soglie, i falsi allarmi
   all'ora sulle stampe andate bene e le stampe fallite prese (e con quanto ritardo). Gira anche sul Raspberry. Dalla
   1.198.19 scrive una tabella per le stampe tenute da parte (`models/base/kept-out.txt`, in nessun elenco di
   addestramento: la misura di cui fidarsi) e una per le altre, che il modello può aver visto (numeri troppo buoni),
   senza opzioni da ricordare. Le righe «monitor» e «+ motion» sono la regola del solo modello: la memoria dei falsi
   allarmi e lo strato personale, che il monitor sul Raspberry aggiunge, non ci sono. `model.json` conserva una voce
   `provenance` (commit git, seed, SHA-256 dell'elenco di foto, versione di ogni dataset scaricato).

`ml/try_decision.py` misura invece l'IA online: mostra a Gemini Decision 2 foto pubbliche e le stampe che hai giudicato, uno
sguardo al minuto, e conta i guasti che prende e le stampe buone che disturba. Gira sul Raspberry con la chiave di Gemini
salvata in KlippEye: `python3 ~/klippeye/ml/try_decision.py`. Le foto vanno a Google; la stampante non viene toccata.

`ml/tests/test_tools.py` (senza PyTorch, parte di `tests/run_all.sh`) e `ml/tests/smoke_train.py` (il job «Local model»
della CI) controllano la catena su foto sintetiche.
