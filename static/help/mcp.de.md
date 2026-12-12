# KI steuert OpenCue (MCP-Server)

Über den **MCP-Server** kann eine KI auf diesem Computer (zum Beispiel **Claude Desktop** oder **Claude Code**) deine Show lesen und programmieren: Scheinwerfer patchen, Cues und Effekte bauen, die 3D-Bühne einrichten, Tasten belegen und mehr. Du schreibst in normalen Sätzen, was du möchtest. Was die KI dabei darf, legst du in OpenCue fest.

Das ist nicht der eingebaute *KI-Assistent*: Dort rechnet ein lokales Modell, hier verbindet sich ein eigenes KI-Programm mit OpenCue.

---

## 1. Verbinden

1. Öffne **Einstellungen → MCP-Server**, schalte **MCP-Server aktivieren** ein und drücke **Speichern**.
2. **Claude Desktop:** Drücke **Einrichten**. OpenCue erzeugt eine kleine Datei, mit der Claude Desktop die Verbindung installiert. Das ist nur einmal nötig.
3. **Claude Code:** Kopiere die angezeigte Zeile und führe sie einmal in einem Terminal aus. Sie enthält deinen Schlüssel, gib sie nicht weiter.

Ohne weitere Freigabe kann sich nur dieser Computer verbinden. Nach einem Update von OpenCue starte OpenCue und das KI-Programm einmal neu.

---

## 2. Von einem anderen Gerät

**Im selben Netzwerk** (Laptop mit Claude Code, zweiter PC mit Claude Desktop):

1. **Einstellungen → MCP-Server → Netzwerk:** schalte **Im Netzwerk erreichbar** ein und drücke **Speichern**. Fehlt die Regel in der Windows-Firewall, legt der Knopf darunter sie an.
2. Lege unter **Geräte** für jeden Computer eines an und wähle seine Rechte: **Nur lesen**, **Lesen und ändern** oder **Wie dieser PC**. Mehr als die Schalter der Berechtigungen darf kein Gerät.
3. **Claude Code:** **Befehl für Claude Code kopieren** und die Zeile auf dem anderen Computer im Terminal ausführen. **Claude Desktop:** **Datei für Claude Desktop** erzeugen, auf den anderen Computer kopieren und dort als Erweiterung installieren.

- Jedes Gerät hat seinen eigenen Schlüssel. **Entfernen** sperrt es sofort. Der Schlüssel dieses PCs gilt nie aus dem Netzwerk.
- Die Verbindung ist **nicht verschlüsselt**. Schalte das nur in einem Netzwerk ein, dem du vertraust, nicht in einem fremden Hallen-WLAN. Adressen aus dem Internet werden abgewiesen.
- Dateipfade, die du der KI nennst, liegen immer auf dem Computer mit OpenCue.

**Vom Handy, auch von unterwegs:** Das geht über **Remote Control** von Claude Code. Starte auf dem Computer `claude remote-control` und öffne die Sitzung in der Claude-App. OpenCue selbst muss dafür nicht im Netzwerk erreichbar sein; der Computer muss an sein und die Sitzung laufen. Die Claude-App kann sich nicht direkt mit OpenCue verbinden.

---

## 3. Berechtigungen

Jede Funktion hat einen eigenen Schalter. Die Schalter sind nach **Bereichen** sortiert und in jedem Bereich nach drei Arten:

| Art | Bedeutung |
| --- | --- |
| **Lesen** | Die KI sieht etwas, ändert aber nichts. |
| **Ändern** | Die KI baut und ändert Dinge. |
| **Kritisch** | Löschen, Überschreiben, Befehle ausführen und Eingriffe, die sofort Folgen haben (DMX-Ausgabe, Netzwerk-Port). |

- Die Knöpfe **Nur lesen**, **Schreiben**, **Alles inkl. kritisch** und **Alles aus** füllen nur die Schalter aus. Danach kannst du jeden einzeln ändern.
- Neben jedem Bereich schalten die Knöpfe **Lesen**, **Ändern** und **Kritisch** die ganze Art dieses Bereichs.
- Klappe einen Bereich auf, um jede Funktion einzeln zu sehen.
- Wenn du eine **eigene Auswahl** hast, sind Funktionen, die mit einem Update neu dazukommen, zunächst aus.
- Vergiss nicht, auf **Speichern** zu drücken.

---

## 4. Was die KI kann

| Bereich | Beispiele |
| --- | --- |
| Show-Dateien und Sicherungen | speichern, öffnen, sichern, wiederherstellen |
| Scheinwerfer und Gruppen | patchen, Adressen, Gruppen, MVR einlesen und ausgeben, Ansicht *Layout* der Auswahl bauen |
| Scheinwerfer-Bibliothek | eigene Scheinwerfertypen anlegen |
| Programmer, Variablen, Cues, Effekte | Looks bauen, Cues speichern, Effekte anlegen |
| Effekt-Skripte | neue Effekte selbst schreiben, vorher ohne Scheinwerfer prüfen |
| Musik und Timeline | Musik analysieren und eine Lichtshow dazu bauen |
| Zeitplan, Tastenkürzel, MIDI, OSC, DMX-Eingang | zum Beispiel „um 19 Uhr Cue 1 starten“ oder „Taste F6 führt einen Befehl aus“ |
| DJ-Pult | zum Beispiel „Lege die Keypads links auf meine Cue-Listen“; die KI sieht Belegung und Bild des Pults |
| DMX-Ausgabe und Einstellungen | Art-Net, sACN, USB, Port, Sprache, Farben, Standardwerte |
| 3D-Bühne, Layouts und Panels | Bühne bauen, Lampen ausrichten, Bilder davon ansehen, Oberfläche einrichten |
| Chat und Notizen | Checklisten und Nachrichten für dich |
| Dateien löschen und Papierkorb | Layouts, Bühnen, Medien, Effekt-Skripte und mehr löschen (*kritisch*), aus dem Papierkorb zurückholen |
| Überblick und viele Änderungen | die ganze Show auf Fehler prüfen, alle Cues mit ihrem Inhalt lesen, viele Cues auf einmal umbenennen |
| Dateien aus dem Internet | von einem direkten Link ein 3D-Modell (STL, OBJ), Bild, Ton, Video oder GDTF laden (*kritisch*); Scheinwerfer auf GDTF Share suchen und laden |
| Leinwände, Streams, MIDI | Bilder und Videos auf Leinwände der 3D-Bühne legen, Kamera-Streams anlegen, ein MIDI-Signal „lernen“ |

Für GDTF Share meldest du dich selbst einmal in der Scheinwerfer-Bibliothek an; die KI bekommt das Passwort nicht. Von einem Link lädt sie nur aus dem Internet, nicht aus deinem Netzwerk, und führt nichts davon aus.

Außerdem kann sie ein **Bild der Oberfläche** mit jedem gespeicherten Layout machen, ohne dein Fenster umzuschalten.

Von der **3D-Bühne** macht sie Bilder von jedem Standort und in jede Richtung oder ein **Sammelbild**: ein Raster aus 3 × 3 Feldern mit den acht Seiten und der Draufsicht. Die Scheinwerfer tragen ihre Nummer und einen Leuchtrand; Raumlicht, Dunst und Helligkeit wählt sie für das Bild selbst, deine Bühne bleibt unverändert. Mit **Ziellinien** sieht sie, worauf jeder Scheinwerfer zeigt, und bekommt die getroffenen Punkte.

---

## 5. Vorlagen

Für häufige Aufgaben gibt es fertige Vorlagen. In **Claude Desktop** findest du sie beim Plus-Zeichen unter *OpenCue*, in **Claude Code** tippst du `/mcp__opencue__` und wählst aus.

| Vorlage | Was passiert |
| --- | --- |
| Show prüfen (`check_show`) | sucht Fehler und Lücken, ändert nichts |
| Cue-Übersicht (`cue_overview`) | alle Cues mit Name und was sie tun |
| Cues sinnvoll benennen (`name_cues`) | schlägt Namen vor und benennt nach deinem OK alle auf einmal um |
| Lichtshow zur Musik (`music_to_cues`) | untersucht ein Lied und baut Cues auf dem Timecode |
| 3D-Bühne bauen (`build_stage`) | aus deiner Beschreibung des Raums |
| Oberfläche aufräumen (`tidy_layout`) | schlägt eine übersichtlichere Anordnung vor |

Vorlagen geben keine zusätzlichen Rechte.

---

## 6. Was die KI nie kann

- Passwörter setzen, den Fernzugriff oder die Controller-Anmeldung ändern, API-Schlüssel anlegen.
- Den MCP-Server und seine Berechtigungen ändern.
- Die Bedien-Sperre, den eingebauten Assistenten, Updates, den Datenordner, Autostart und Firewall ändern.
- Die Sicherheitsabfragen beim Löschen oder die automatischen Sicherungen abschalten.
- Den Papierkorb leeren oder etwas endgültig löschen: was die KI löscht, liegt 7 Tage im Papierkorb.

Ist die Konsole als Bedien-Konsole gesperrt, darf die KI nur abspielen und steuern.

---

## 7. Wegweiser, Fenster und Fragen

Wenn du selbst etwas tun musst (ein Passwort setzen, ein Kabel einstecken) oder etwas lernen möchtest, kann die KI dir eine **Wegweiser-Karte** in OpenCue zeigen: nummerierte Schritte unten rechts.

- **Zeigen** öffnet die passende Einstellungsseite, das Menü, die Anleitung oder das Panel und lässt die Stelle aufleuchten. Geklickt wird nichts, das machst du selbst.
- Ein Klick auf den Text hakt den Schritt ab.
- Am Titel kannst du die Karte wegziehen, mit **✕** schließt du sie.
- Die KI kann auch ein **Fenster öffnen** (zum Beispiel die MIDI- oder Tastatur-Belegung) oder dir in einem eigenen Dialog eine **Frage mit Knöpfen** stellen und mit deiner Antwort weiterarbeiten.

Die Karte erscheint nur an diesem Computer, nicht auf verbundenen Tablets.

---

## 8. Sicherheit

- Vor der ersten Änderung legt OpenCue eine **Sicherung** der Show an (*Datei → Sicherung wiederherstellen*).
- Unter **Was die KI getan hat** siehst du ihre Aufrufe. Dort bleiben die letzten 1000 Aufrufe auch nach einem Neustart erhalten.
- **Sofort trennen** schaltet den Server auf der Stelle aus.
- Während einer laufenden Veranstaltung ist **Nur lesen** oder **Alles aus** die sichere Wahl.

---

## 9. Wenn es nicht klappt

- **Die KI findet OpenCue nicht:** Läuft OpenCue? Ist der Server eingeschaltet und gespeichert?
- **Eine Funktion fehlt:** Ist ihr Schalter an? Starte nach einer Änderung das KI-Programm neu.
- **Claude Code wird abgewiesen:** Nach **Neuen Schlüssel erzeugen** muss die Zeile erneut ausgeführt werden.

---

## 10. Beispiele

- „Patche 8 LED-PARs ab Adresse 1 und bau mir fünf Farbstimmungen als Cues.“
- „Schreib einen Effekt, bei dem ein weißer Punkt über die Lampen läuft, und leg ihn auf Gruppe 1.“
- „Starte jeden Tag um 19 Uhr die Cue-Liste Einlass.“
- „Leg Blackout auf die Taste F9.“
- „Zeig mir, wo ich das Fernzugriffs-Passwort setze.“
- „Benenne alle Cues in Akt 1 sinnvoll um.“
- „Lade dieses Podest als STL von diesem Link und stell es hinten auf die Bühne.“
