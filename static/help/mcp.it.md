# L'IA controlla OpenCue (server MCP)

Con il **server MCP** un'IA su questo computer (per esempio **Claude Desktop** o **Claude Code**) può leggere e programmare il tuo show: fare il patch dei proiettori, creare cue ed effetti, allestire il palco 3D, assegnare tasti e altro. Scrivi in frasi normali cosa vuoi. Cosa può fare l'IA lo decidi tu in OpenCue.

Non è l'*assistente IA* integrato: lì lavora un modello locale, qui un programma di IA separato si collega a OpenCue.

---

## 1. Collegare

1. Apri **Impostazioni → Server MCP**, attiva **Attiva il server MCP** e premi **Salva**.
2. **Claude Desktop:** premi **Configura**. OpenCue crea un piccolo file con cui Claude Desktop installa il collegamento. Basta farlo una volta.
3. **Claude Code:** copia la riga mostrata ed eseguila una volta in un terminale. Contiene la tua chiave, non condividerla.

Senza altre autorizzazioni si può collegare solo questo computer. Dopo un aggiornamento di OpenCue riavvia una volta OpenCue e il programma di IA.

---

## 2. Da un altro dispositivo

**Nella stessa rete** (un portatile con Claude Code, un secondo PC con Claude Desktop):

1. **Impostazioni → Server MCP → Rete:** attiva **Raggiungibile in rete** e premi **Salva**. Se manca la regola nel firewall di Windows, il pulsante sotto la crea.
2. In **Dispositivi** aggiungine uno per ogni computer e scegli i permessi: **Solo lettura**, **Leggere e modificare** o **Come questo PC**. Nessun dispositivo può fare più di quanto consentono gli interruttori dei permessi.
3. **Claude Code:** **Copia il comando per Claude Code** ed esegui la riga in un terminale sull'altro computer. **Claude Desktop:** crea il **File per Claude Desktop**, copialo sull'altro computer e installalo lì come estensione.

- Ogni dispositivo ha la propria chiave. **Rimuovi** lo blocca subito. La chiave di questo PC non vale mai dalla rete.
- La connessione **non è cifrata**. Attivala solo in una rete di cui ti fidi, non nel Wi-Fi di una sala sconosciuta. Gli indirizzi provenienti da Internet vengono rifiutati.
- I percorsi dei file che dai all'IA sono sempre sul computer con OpenCue.

**Dal telefono, anche in viaggio:** usa **Remote Control** di Claude Code. Avvia `claude remote-control` sul computer e apri la sessione nell'app Claude. Per questo OpenCue non deve essere raggiungibile in rete; il computer deve essere acceso e la sessione attiva. L'app Claude non può collegarsi direttamente a OpenCue.

---

## 3. Permessi

Ogni funzione ha il proprio interruttore. Sono ordinati per **area** e, in ogni area, in tre tipi:

| Tipo | Significato |
| --- | --- |
| **Leggere** | L'IA vede qualcosa ma non cambia nulla. |
| **Modificare** | L'IA crea e modifica. |
| **Critico** | Eliminare, sovrascrivere, eseguire comandi e interventi con effetto immediato (uscita DMX, porta di rete). |

- I pulsanti **Sola lettura**, **Scrittura**, **Tutto, anche critico** e **Tutto spento** compilano solo gli interruttori. Poi puoi cambiarli uno per uno.
- Accanto a ogni area, i pulsanti **Leggere**, **Modificare** e **Critico** commutano tutto quel tipo per l'area.
- Apri un'area per vedere ogni singola funzione.
- Con una selezione **personalizzata**, le funzioni aggiunte da un aggiornamento sono all'inizio spente.
- Ricordati di premere **Salva**.

---

## 4. Cosa può fare l'IA

| Area | Esempi |
| --- | --- |
| Show e backup | salvare, aprire, fare backup, ripristinare |
| Proiettori e gruppi | patch, indirizzi, gruppi, importare ed esportare MVR, costruire la vista *Layout* della selezione |
| Libreria proiettori | creare tipi di proiettore propri |
| Programmer, variabili, cue, effetti | costruire look, memorizzare cue, creare effetti |
| Script degli effetti | scrivere nuovi effetti e controllarli prima senza lampade |
| Musica e timeline | analizzare la musica e creare un light show |
| Pianificazione, scorciatoie da tastiera, MIDI, OSC, ingresso DMX | per esempio «avvia la cue 1 alle 19» o «il tasto F6 esegue un comando» |
| Controller DJ | per esempio «metti le mie liste di cue sui keypad di sinistra»; l'IA vede l'assegnazione e un'immagine della console |
| Uscita DMX e impostazioni | Art-Net, sACN, USB, porta, lingua, colori, valori predefiniti |
| Palco 3D, disposizioni e pannelli | costruire il palco, puntare le lampade, vederne immagini, organizzare lo schermo |
| Chat e note | liste di controllo e messaggi per te |
| Eliminare file e cestino | eliminare disposizioni, palchi, media, script degli effetti e altro (*critico*), recuperarli dal cestino |
| Panoramica e molte modifiche | controllare tutto lo show, leggere tutti i cue con il loro contenuto, rinominare molti cue insieme |
| File da Internet | caricare un modello 3D (STL, OBJ), un'immagine, un audio, un video o un GDTF da un link diretto (*critico*); cercare e caricare proiettori da GDTF Share |
| Schermi, flussi, MIDI | mettere immagini e video sugli schermi del palco 3D, aggiungere flussi di telecamere, “apprendere” un segnale MIDI |

Per GDTF Share accedi tu una volta nella libreria dei proiettori; l'IA non riceve mai la password. Da un link carica solo da Internet, non dalla tua rete, e non esegue nulla.

Può anche fare un'**immagine dell'interfaccia** con qualsiasi disposizione salvata, senza cambiare la tua finestra.

Del **palco 3D** fa immagini da qualsiasi punto e in qualsiasi direzione, oppure una **panoramica**: una griglia di 3 × 3 riquadri con gli otto lati e la vista dall'alto. I proiettori portano il loro numero e un contorno luminoso; luce di sala, foschia e luminosità li sceglie solo per l'immagine, il tuo palco resta com'è. Con le **linee di puntamento** vede dove punta ogni proiettore e riceve i punti colpiti.

---

## 5. Modelli

Per le attività frequenti ci sono modelli pronti. In **Claude Desktop** li trovi sotto il pulsante più, in *OpenCue*; in **Claude Code** digita `/mcp__opencue__` e scegli.

| Modello | Cosa succede |
| --- | --- |
| Controlla lo show (`check_show`) | cerca errori e mancanze, non modifica nulla |
| Panoramica dei cue (`cue_overview`) | tutti i cue con nome e cosa fanno |
| Dai un nome ai cue (`name_cues`) | propone i nomi e li rinomina tutti dopo il tuo OK |
| Show di luci sulla musica (`music_to_cues`) | analizza un brano e crea cue sul timecode |
| Costruisci il palco 3D (`build_stage`) | dalla tua descrizione della sala |
| Riordina l'interfaccia (`tidy_layout`) | propone una disposizione più chiara |

I modelli non danno permessi aggiuntivi.

---

## 6. Cosa l'IA non può mai fare

- Impostare password, modificare l'accesso remoto o l'accesso dei controller, creare chiavi API.
- Modificare il server MCP e i suoi permessi.
- Modificare il blocco operatore, l'assistente integrato, gli aggiornamenti, la cartella dati, l'avvio automatico e il firewall.
- Disattivare le conferme prima di eliminare o i backup automatici.
- Svuotare il cestino o eliminare qualcosa definitivamente: ciò che l'IA elimina resta 7 giorni nel cestino.

Quando la console è bloccata per un operatore, l'IA può solo riprodurre e controllare.

---

## 7. Passo passo, finestre e domande

Quando devi fare qualcosa tu (impostare una password, collegare un cavo) o vuoi imparare qualcosa, l'IA può mostrarti in OpenCue una **scheda passo passo**: passi numerati in basso a destra.

- **Mostra** apre la pagina delle impostazioni, il menu, la guida o il pannello giusto e fa lampeggiare il punto. Nulla viene cliccato al posto tuo.
- Un clic sul testo spunta il passo.
- Trascina la scheda dal titolo per spostarla; **✕** la chiude.
- L'IA può anche **aprire una finestra** (per esempio l'assegnazione MIDI o della tastiera) o farti una **domanda con pulsanti** in una propria finestra e continuare con la tua risposta.

La scheda compare solo su questo computer, non sui tablet collegati.

---

## 8. Sicurezza

- Prima della prima modifica OpenCue crea un **backup** dello show (*File → Ripristina backup*).
- **Cosa ha fatto l'IA** elenca le sue chiamate. Le ultime 1000 chiamate restano lì anche dopo un riavvio.
- **Disconnetti ora** spegne subito il server.
- Durante un evento in corso, **Sola lettura** o **Tutto spento** è la scelta sicura.

---

## 9. Se non funziona

- **L'IA non trova OpenCue:** OpenCue è in esecuzione? Il server è attivato e salvato?
- **Manca una funzione:** il suo interruttore è acceso? Riavvia il programma di IA dopo una modifica.
- **Claude Code viene rifiutato:** dopo **Genera nuova chiave** la riga va eseguita di nuovo.

---

## 10. Esempi

- «Fai il patch di 8 PAR LED dall'indirizzo 1 e crea cinque atmosfere di colore come cue.»
- «Scrivi un effetto in cui un punto bianco corre sulle lampade e mettilo sul gruppo 1.»
- «Avvia la lista cue Ingresso ogni giorno alle 19.»
- «Metti il blackout sul tasto F9.»
- «Mostrami dove impostare la password dell'accesso remoto.»
- “Dai nomi sensati a tutti i cue dell'atto 1.”
- “Carica questa pedana come STL da questo link e mettila in fondo al palco.”
