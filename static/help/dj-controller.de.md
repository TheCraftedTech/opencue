# DJ-Pult (Hercules DJ Console RMX)

Die **Hercules DJ Console RMX** (erste Ausführung) lässt sich als Pult für die Show benutzen: Tasten starten Cues, Fader regeln Cue-Listen und Master, die Jogwheels bewegen Scheinwerfer, und die Lampen an den Tasten zeigen, was gerade läuft.

## Anschließen

Das Pult per USB an den Rechner stecken, auf dem OpenCue läuft. **Ein Treiber ist nicht nötig.** Dann **Steuerung → DJ-Pult …** öffnen. Oben steht *Verbunden*, sobald das Pult gefunden ist.

Andere DJ-Programme am besten schließen: Sie können das Pult belegen oder gleichzeitig auf dieselben Tasten reagieren.

## Herausfinden, was was ist

- **Funktionen im Bild** schreibt auf jedes Teil, was es tut.
- Unter dem Bild steht **Zuletzt bewegt**: Bewege etwas am Pult, und du siehst Namen, Stellung in Prozent und den Befehl.
- Rechts ist die ganze **Belegung**, nach Deck A, Mitte und Deck B und nach Art geordnet, mit Suche. Zeigst du auf eine Zeile, wird das Teil im Bild markiert.
- **Klick auf ein Teil** (im Bild oder in der Liste) öffnet seinen Befehl.
- **Am Pult auswählen**: Was du am Gerät anfasst, wird rechts ausgewählt und löst dabei **nichts** aus.
- **Ausprobieren** führt die Belegung sofort aus, auch ohne angeschlossenes Pult. **Lampen testen** schaltet alle 15 Lampen für zwei Sekunden ein.

## Als Panel: anschauen und bedienen

**Panel hinzufügen → Eingabe → DJ-Pult** legt das Pult als Bild in die Oberfläche. Auf jedem Teil steht, was es tut, und man bedient es direkt, **auch ohne angeschlossenes Gerät** (auch am Tablet). Die Belegung ändert man dort nicht.

- **Tasten** anklicken; gedrückt halten wirkt wie am Gerät (zum Beispiel *Blackout halten*).
- **Regler** ziehen oder mit dem Mausrad drehen, **Fader** ziehen oder an die Stelle klicken, **Jogwheels** im Kreis ziehen.
- Die Knöpfe oben wechseln den **Modus**. Unbelegte Teile sind blass, unten steht zum Teil unter der Maus der ganze Befehl.
- Fader zeigen, wo möglich, den echten Wert der Konsole (Master, Cue-Listen, Helligkeit).

## Modi

Ein Modus ist eine vollständige Belegung. Es gibt zwei feste und beliebig viele eigene.

- **Programmieren**: Licht einstellen.
- **Abspielen**: die fertige Show fahren.
- **Neu …** legt eine Kopie des jetzigen Modus unter eigenem Namen an. *Umbenennen …* und *Löschen …* gibt es für eigene Modi.
- **Vorbelegung …** stellt bei den festen Modi den ausgelieferten Stand wieder her.

**Umschalten:** oben im Fenster, am Pult mit **Beat Lock** (links oder rechts: wechselt zwischen Programmieren und Abspielen; eigene Modi kommen danach an die Reihe; außerhalb von Programmieren leuchten die Lampen) oder in der Befehlszeile mit `DJ Program`, `DJ Play`, `DJ "Mein Modus"`, `DJ Next`.

Die Modi liegen auch im **Dateimanager** unter *DJ-Pult*: öffnen (wählen), umbenennen, kopieren, herunterladen, hochladen, löschen (Papierkorb).

## Vorbelegung: in beiden Modi gleich

| Teil | Wirkung |
|---|---|
| Play | Go der Cue-Liste (Deck A = Liste 1, Deck B = Liste 2); Lampe an, wenn sie läuft |
| Cue | Pause / Weiter (Lampe an, wenn pausiert) |
| Stop | Überblendung abbrechen, Effekte beenden |
| Zurück / Vor | vorheriger Cue / Go |
| Cue Select | Cue-Liste auswählen |
| Load Deck | zum Cue 1 der Liste |
| Vol. Deck A / B | Fader der Cue-Liste 1 / 2 |
| Vol. Main | Grand Master |
| Sync | Tempo antippen |
| Pitch A | Tempo 60 bis 180 BPM |
| Scratch | Blackout (mit Lampe) |
| Beat Lock A / B | Modus wechseln (Programmieren ↔ Abspielen) |

## Vorbelegung: Programmieren

Alles wirkt auf die **ausgewählten** Scheinwerfer.

| Teil | Wirkung |
|---|---|
| Jogwheel A / B | Pan / Tilt |
| Treble, Medium, Bass (Deck A) | Farbe mischen: Rot, Grün, Blau. Links aus, rechts voll |
| Treble, Medium, Bass (Deck B) | Fokus, Prisma, Frost |
| Gain A / B | Dimmer / Gobo |
| Crossfader | Zoom |
| Keypad 1–6 (A) | Gruppe 1 bis 6 auswählen |
| Keypad 1–6 (B) | Rot, Grün, Blau, Weiß, Amber, Magenta |
| Kill (A) | Dimmer 100 %, 50 %, 0 % |
| Kill (B) | Gelb, Cyan, Effekte aus |
| Source 1 / 2 | Clear / alles an |
| Pitch Reset A / B | Tempo automatisch / Pan und Tilt in die Mitte |
| Up / Down | Dimmer +10 / −10 |
| Left / Right | vorigen / nächsten Scheinwerfer wählen |

## Vorbelegung: Abspielen

| Teil | Wirkung |
|---|---|
| Keypad 1–6 (A) | Cue-Liste 3 bis 8: starten bzw. nächster Cue |
| Treble, Medium, Bass (Deck A) | Fader der Cue-Listen 3, 4, 5 |
| Treble, Medium, Bass (Deck B) | Fader der Cue-Listen 6, 7, 8 |
| Keypad 1–6 (B) | Cue 1 bis 6 der ausgewählten Liste |
| Kill Treble / Medium (A) | Clear / Effekte aus |
| Kill Treble / Medium (B) | alles auf 100 % / 0 % |
| Kill Bass (A, B) | dunkel, solange gedrückt |
| Source 1 | Clear |
| Pitch Reset A | Tempo automatisch |
| Up / Down / Left | Timecode Start / Stopp / Pause |

## Selbst belegen

Jedes Teil löst einen Befehl der **Befehlszeile** aus. Alles, was man dort tippen kann, geht auch hier (siehe die Anleitung *Befehlsreferenz*). *Vorlage einsetzen …* füllt häufige Befehle ein.

- **Tasten** haben die Arten *Taste*, *Schalter* (abwechselnd zwei Befehle), *Halten* (ein Befehl beim Drücken, einer beim Loslassen), *Doppelklick* und *Lang halten*.
- **Fader und Drehregler** setzen ihren Wert für `{value}` ein. Der **ganze Weg** geht von *Von* bis *Bis* (Standard 0 bis 100): links 0 %, Mitte 50 %, rechts 100 %, in Schritten von 0,5.
- **Jogwheels** setzen ihre Schritte für `{delta}` ein, mit Vorzeichen: `Pan {delta}`.
- Ein Regler kann die Stellung **anderer Regler** mitbenutzen: `Color {a.high} {a.mid} {a.bass}` (Kennungen: `a.` = Deck A, `b.` = Deck B, `m.` = Mitte).
- **Aufnehmen**: Der Fader greift erst, wenn er den aktuellen Wert erreicht. So springt beim ersten Anfassen nichts.
- **Lampe leuchtet bei**: 15 Tasten haben eine Lampe (Scratch und je Deck Play, Cue, Cue Select, Source, Sync, Beat Lock, Pitch Reset).
- **Beschriftung:** Unter dem Befehl kann man selbst benennen, was auf dem Teil steht (zum Beispiel *Refrain*). Leer = automatisch aus dem Befehl. Eigene Texte sind blau hinterlegt.

## Auf einen anderen Rechner mitnehmen

**Exportieren …** speichert den angezeigten Modus als kleine Datei. **Importieren …** legt ihn am anderen Rechner als Modus an und wählt ihn. Nichts wird überschrieben. Die Modi gehören zum Programm, nicht zur Show; die *Sicherung* im Dateimanager nimmt sie mit. Auch *Show exportieren …* kann sie ins Paket legen: dort **DJ-Pult (Tastenbelegungen)** aufklappen und die Modi wählen (standardmäßig aus).

## Von der KI belegen lassen

Mit dem **MCP-Server** (Anleitung *MCP*) kann eine KI das Pult ansehen (Liste aller Teile und ein Bild), Befehle zuweisen, Modi anlegen und umschalten. Beispiel: „Lege die Keypads links auf meine sechs Cue-Listen.“

## Gut zu wissen

- Die Regler **Mic Vol.** und **Phones Vol.** sind rein analog und senden nichts.
- **Löschen und Überschreiben sind vom Pult aus gesperrt**, damit eine versehentlich getroffene Taste keine Daten vernichtet.
- Das Pult hängt am Hauptrechner. Belegen kann man auch von einem Tablet oder zweiten Rechner aus.

## Wenn nichts ankommt

1. Steht oben *Pult an* auf eingeschaltet?
2. Andere DJ-Programme schließen und das Pult neu einstecken, möglichst direkt am Rechner.
3. Ist *Am Pult auswählen* eingeschaltet? Dann wird absichtlich nichts ausgelöst.
4. Regler und Jogwheels im Modus Programmieren wirken nur, wenn Scheinwerfer **ausgewählt** sind, die die Eigenschaft auch haben.
