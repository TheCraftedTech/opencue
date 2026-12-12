# Controller DJ (Hercules DJ Console RMX)

La **Hercules DJ Console RMX** (prima versione) si può usare come banco per lo show: i tasti avviano i cue, i fader regolano le liste di cue e il master, le jog wheel muovono i proiettori e le spie dei tasti mostrano cosa è in esecuzione.

## Collegare

Collega la console via USB al computer con OpenCue. **Non serve alcun driver.** Apri **Controlli → Controller DJ...**. In alto compare *Collegato* appena la console viene trovata.

Meglio chiudere altri programmi DJ: possono occupare la console o reagire agli stessi tasti.

## Capire cosa è cosa

- **Funzioni sull'immagine** scrive su ogni elemento cosa fa.
- Sotto l'immagine, **Ultimo mosso**: muovi qualcosa e vedi nome, posizione in percento e comando.
- A destra c'è tutta l'**assegnazione**, ordinata per deck A, centro e deck B e per tipo, con ricerca. Indicando una riga l'elemento viene evidenziato nell'immagine.
- **Clic su un elemento** (immagine o elenco) per aprire il suo comando.
- **Seleziona sul dispositivo**: ciò che tocchi viene selezionato a destra e non esegue **nulla**.
- **Prova** esegue subito l'assegnazione, anche senza console. **Prova le spie** accende le 15 spie per due secondi.

## Come pannello: vedere e comandare

**Aggiungi pannello → Immissione → Controller DJ** mette il controller nell'interfaccia come immagine. Ogni elemento dice cosa fa e si comanda direttamente, **anche senza dispositivo collegato** (anche su tablet). L'assegnazione lì non si cambia.

- Clicca i **tasti**; tenere premuto funziona come sul dispositivo (per esempio *Blackout, tieni*).
- Trascina le **manopole** o ruotale con la rotella, trascina i **fader** o clicca nel punto voluto, trascina le **jog wheel** in cerchio.
- I pulsanti in alto cambiano **modalità**. Gli elementi liberi sono sbiaditi; in basso compare il comando completo dell'elemento sotto il mouse.
- Dove possibile i fader mostrano il valore reale della console (master, liste di cue, intensità).

## Modalità

Una modalità è un'assegnazione completa. Ce ne sono due fisse e quante vuoi di personali.

- **Programmare**: impostare le luci.
- **Riprodurre**: condurre lo show finito.
- **Nuova …** crea una copia della modalità attuale con un tuo nome. *Rinomina …* ed *Elimina …* valgono per le tue modalità.
- **Assegnazione predefinita...** ripristina lo stato originale di una modalità fissa.

**Cambiare:** in alto nella finestra, sulla console con **Beat Lock** (sinistro o destro: alterna tra Programmare e Riprodurre; poi vengono le modalità proprie; le spie sono accese fuori da Programmare) o nella riga di comando con `DJ Program`, `DJ Play`, `DJ "La mia"`, `DJ Next`.

Le modalità sono anche nella **gestione file**, sotto *Controller DJ*: aprire (scegliere), rinominare, copiare, scaricare, caricare, eliminare (cestino).

## Di fabbrica: uguale nelle due modalità

| Elemento | Effetto |
|---|---|
| Play | Go della lista di cue (deck A = lista 1, deck B = lista 2); spia accesa mentre gira |
| Cue | Pausa / riprendi (spia accesa in pausa) |
| Stop | Ferma la dissolvenza e gli effetti |
| Precedente / successivo | cue precedente / Go |
| Cue Select | Scegli la lista di cue |
| Load Deck | al cue 1 della lista |
| Vol. deck A / B | Fader della lista 1 / 2 |
| Vol. Main | Grand master |
| Sync | Batti il tempo |
| Pitch A | Tempo da 60 a 180 BPM |
| Scratch | Blackout (con spia) |
| Beat Lock A / B | Cambiare modalità (Programmare ↔ Riprodurre) |

## Di fabbrica: Programmare

Tutto agisce sui proiettori **selezionati**.

| Elemento | Effetto |
|---|---|
| Jog wheel A / B | Pan / tilt |
| Treble, Medium, Bass (deck A) | Mescolare il colore: rosso, verde, blu. A sinistra spento, a destra pieno |
| Treble, Medium, Bass (deck B) | Fuoco, prisma, frost |
| Gain A / B | Dimmer / gobo |
| Crossfader | Zoom |
| Keypad 1–6 (A) | Seleziona il gruppo da 1 a 6 |
| Keypad 1–6 (B) | Rosso, verde, blu, bianco, ambra, magenta |
| Kill (A) | Dimmer 100 %, 50 %, 0 % |
| Kill (B) | Giallo, ciano, effetti spenti |
| Source 1 / 2 | Clear / tutto acceso |
| Pitch Reset A / B | Tempo automatico / pan e tilt al centro |
| Up / Down | Dimmer +10 / −10 |
| Left / Right | proiettore precedente / successivo |

## Di fabbrica: Riprodurre

| Elemento | Effetto |
|---|---|
| Keypad 1–6 (A) | Liste di cue da 3 a 8: avvio o cue successivo |
| Treble, Medium, Bass (deck A) | Fader delle liste 3, 4, 5 |
| Treble, Medium, Bass (deck B) | Fader delle liste 6, 7, 8 |
| Keypad 1–6 (B) | Cue da 1 a 6 della lista scelta |
| Kill Treble / Medium (A) | Clear / effetti spenti |
| Kill Treble / Medium (B) | tutto al 100 % / 0 % |
| Kill Bass (A, B) | buio finché premuto |
| Source 1 | Clear |
| Pitch Reset A | Tempo automatico |
| Up / Down / Left | Timecode avvio / stop / pausa |

## Assegnare a modo tuo

Ogni elemento esegue un comando della **riga di comando**. Tutto ciò che si può scrivere lì vale anche qui (vedi il *Riferimento comandi*). *Inserisci un modello...* compila i comandi frequenti.

- I **tasti** hanno i tipi *Tasto*, *Interruttore* (due comandi alternati), *Mantieni* (un comando alla pressione, uno al rilascio), *Doppio clic* e *Pressione lunga*.
- **Fader e manopole** mettono il loro valore in `{value}`. **Tutta la corsa** va da *da* a *a* (di norma 0–100): a sinistra 0 %, al centro 50 %, a destra 100 %, a passi di 0,5.
- Le **jog wheel** mettono i passi in `{delta}`, con segno: `Pan {delta}`.
- Una manopola può usare la posizione di **altre manopole**: `Color {a.high} {a.mid} {a.bass}` (`a.` = deck A, `b.` = deck B, `m.` = centro).
- **Pickup**: il fader agisce solo quando raggiunge il valore attuale, così nulla salta.
- **La spia si accende con**: 15 tasti hanno una spia (Scratch e per deck Play, Cue, Cue Select, Source, Sync, Beat Lock, Pitch Reset).
- **Etichetta:** sotto il comando puoi scrivere cosa mostra l'elemento (per esempio *Ritornello*). Vuoto = preso dal comando. I tuoi testi hanno lo sfondo blu.

## Portarlo su un altro computer

**Esporta …** salva la modalità mostrata in un piccolo file. **Importa …** la aggiunge sull'altro computer come modalità e la seleziona. Nulla viene sovrascritto. Le modalità appartengono al programma, non allo show; il *backup* della gestione file le comprende. Anche *Esporta show …* può inserirle nel pacchetto: aprite **Controller DJ (assegnazioni)** e scegliete le modalità (disattivato in partenza).

## Far assegnare all'IA

Con il **server MCP** (guida *MCP*) un'IA può guardare la console (elenco degli elementi e immagine), assegnare comandi, creare e cambiare modalità. Esempio: «Metti le mie sei liste di cue sui keypad di sinistra».

## Da sapere

- Le manopole **Mic Vol.** e **Phones Vol.** sono puramente analogiche e non inviano nulla.
- **Cancellare e sovrascrivere sono bloccati dalla console**, così un tasto premuto per sbaglio non distrugge dati.
- La console è collegata al computer principale. Si può assegnare anche da un tablet o da un secondo computer.

## Se non arriva nulla

1. *Controller attivo* è attivato?
2. Chiudi altri programmi DJ e ricollega la console, meglio direttamente al computer.
3. È attivo *Seleziona sul dispositivo*? Allora di proposito non parte nulla.
4. In modalità Programmare manopole e jog wheel agiscono solo se sono **selezionati** proiettori con quella proprietà.
