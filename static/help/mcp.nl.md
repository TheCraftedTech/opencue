# AI bedient OpenCue (MCP-server)

Via de **MCP-server** kan een AI op deze computer (bijvoorbeeld **Claude Desktop** of **Claude Code**) je show lezen en programmeren: armaturen patchen, cues en effecten maken, het 3D-podium inrichten, toetsen toewijzen en meer. Je schrijft in gewone zinnen wat je wilt. Wat de AI mag, bepaal jij in OpenCue.

Dit is niet de ingebouwde *AI-assistent*: daar werkt een lokaal model, hier maakt een apart AI-programma verbinding met OpenCue.

---

## 1. Verbinden

1. Open **Instellingen → MCP-server**, zet **MCP-server inschakelen** aan en klik op **Opslaan**.
2. **Claude Desktop:** klik op **Instellen**. OpenCue maakt een klein bestand waarmee Claude Desktop de verbinding installeert. Dat is maar één keer nodig.
3. **Claude Code:** kopieer de getoonde regel en voer die één keer uit in een terminal. Hij bevat je sleutel, geef hem niet door.

Zonder extra toestemming kan alleen deze computer verbinden. Start na een update van OpenCue zowel OpenCue als het AI-programma één keer opnieuw.

---

## 2. Vanaf een ander apparaat

**In hetzelfde netwerk** (een laptop met Claude Code, een tweede pc met Claude Desktop):

1. **Instellingen → MCP-server → Netwerk:** zet **Bereikbaar in het netwerk** aan en druk op **Opslaan**. Ontbreekt de regel in de Windows Firewall, dan maakt de knop eronder die aan.
2. Voeg onder **Apparaten** er een toe voor elke computer en kies de rechten: **Alleen lezen**, **Lezen en wijzigen** of **Zoals deze pc**. Geen apparaat mag meer dan de rechtenschakelaars toestaan.
3. **Claude Code:** **Opdracht voor Claude Code kopiëren** en de regel in een terminal op de andere computer uitvoeren. **Claude Desktop:** maak het **Bestand voor Claude Desktop**, kopieer het naar de andere computer en installeer het daar als extensie.

- Elk apparaat heeft een eigen sleutel. **Verwijderen** sluit het meteen buiten. De sleutel van deze pc werkt nooit vanuit het netwerk.
- De verbinding is **niet versleuteld**. Zet dit alleen aan in een netwerk dat je vertrouwt, niet op de wifi van een onbekende zaal. Adressen van het internet worden geweigerd.
- Bestandspaden die je de AI geeft, staan altijd op de computer met OpenCue.

**Vanaf je telefoon, ook onderweg:** gebruik **Remote Control** van Claude Code. Start op de computer `claude remote-control` en open de sessie in de Claude-app. OpenCue hoeft daarvoor niet in het netwerk bereikbaar te zijn; de computer moet aanstaan en de sessie lopen. De Claude-app kan niet rechtstreeks met OpenCue verbinden.

---

## 3. Rechten

Elke functie heeft een eigen schakelaar. Ze zijn per **onderdeel** gesorteerd, en binnen elk onderdeel in drie soorten:

| Soort | Betekenis |
| --- | --- |
| **Lezen** | De AI ziet iets maar verandert niets. |
| **Wijzigen** | De AI maakt en wijzigt dingen. |
| **Kritiek** | Verwijderen, overschrijven, opdrachten uitvoeren en ingrepen die direct gevolgen hebben (DMX-uitgang, netwerkpoort). |

- De knoppen **Alleen lezen**, **Schrijven**, **Alles incl. kritiek** en **Alles uit** vullen alleen de schakelaars in. Daarna kun je elke schakelaar apart wijzigen.
- Naast elk onderdeel zetten de knoppen **Lezen**, **Wijzigen** en **Kritiek** die hele soort van het onderdeel om.
- Klap een onderdeel open om elke functie apart te zien.
- Heb je een **aangepaste** keuze, dan staan functies die met een update bijkomen eerst uit.
- Vergeet niet op **Opslaan** te klikken.

---

## 4. Wat de AI kan

| Onderdeel | Voorbeelden |
| --- | --- |
| Shows en back-ups | opslaan, openen, back-uppen, terugzetten |
| Armaturen en groepen | patchen, adressen, groepen, MVR importeren en exporteren, de weergave *Layout* van de selectie opbouwen |
| Armaturenbibliotheek | eigen armatuurtypes maken |
| Programmer, variabelen, cues, effecten | looks bouwen, cues opslaan, effecten maken |
| Effectscripts | nieuwe effecten schrijven en eerst zonder lampen controleren |
| Muziek en tijdlijn | muziek analyseren en er een lichtshow bij bouwen |
| Tijdschema, sneltoetsen, MIDI, OSC, DMX-ingang | bijvoorbeeld „start cue 1 om 19 uur” of „toets F6 voert een opdracht uit” |
| DJ-controller | bijvoorbeeld "zet mijn cuelijsten op de linker keypads"; de AI ziet de toewijzing en een afbeelding van het apparaat |
| DMX-uitgang en instellingen | Art-Net, sACN, USB, poort, taal, kleuren, standaardwaarden |
| 3D-podium, indelingen en panelen | podium bouwen, lampen richten, er beelden van bekijken, het scherm indelen |
| Chat en notities | checklists en berichten voor jou |
| Bestanden verwijderen en prullenbak | indelingen, podia, media, effectscripts en meer verwijderen (*kritiek*), uit de prullenbak terughalen |
| Overzicht en veel wijzigingen | de hele show controleren, alle cues met inhoud lezen, veel cues tegelijk hernoemen |
| Bestanden van het internet | een 3D-model (STL, OBJ), afbeelding, geluid, video of GDTF van een directe link laden (*kritiek*); armaturen op GDTF Share zoeken en laden |
| Schermen, streams, MIDI | afbeeldingen en video's op schermen van het 3D-podium zetten, camerastreams toevoegen, een MIDI-signaal “leren” |

Voor GDTF Share meld je je zelf één keer aan in de armaturenbibliotheek; de AI krijgt het wachtwoord nooit. Van een link laadt ze alleen vanaf het internet, niet uit je netwerk, en voert niets ervan uit.

Ze kan ook een **beeld van de interface** maken met elke opgeslagen indeling, zonder je venster om te schakelen.

Van het **3D-podium** maakt ze beelden vanaf elk punt en in elke richting, of een **overzicht**: een raster van 3 × 3 vakken met de acht kanten en het bovenaanzicht. De armaturen dragen hun nummer en een oplichtende rand; zaallicht, nevel en helderheid kiest ze alleen voor het beeld, je podium blijft ongewijzigd. Met **richtlijnen** ziet ze waarop elke armatuur gericht is en krijgt ze de geraakte punten.

---

## 5. Sjablonen

Voor veelvoorkomende taken zijn er kant-en-klare sjablonen. In **Claude Desktop** vind je ze onder de plusknop bij *OpenCue*, in **Claude Code** typ je `/mcp__opencue__` en kies je er een.

| Sjabloon | Wat er gebeurt |
| --- | --- |
| Show controleren (`check_show`) | zoekt fouten en hiaten, wijzigt niets |
| Cue-overzicht (`cue_overview`) | alle cues met naam en wat ze doen |
| Cues zinvol benoemen (`name_cues`) | stelt namen voor en hernoemt na jouw akkoord alles in één keer |
| Lichtshow op muziek (`music_to_cues`) | analyseert een nummer en maakt cues op de timecode |
| 3D-podium bouwen (`build_stage`) | op basis van je beschrijving van de zaal |
| Indeling opruimen (`tidy_layout`) | stelt een overzichtelijkere indeling voor |

Sjablonen geven geen extra rechten.

---

## 6. Wat de AI nooit kan

- Wachtwoorden instellen, de toegang op afstand of de aanmelding van controllers wijzigen, API-sleutels maken.
- De MCP-server en zijn rechten wijzigen.
- De bedieningsvergrendeling, de ingebouwde assistent, updates, de gegevensmap, automatisch starten en de firewall wijzigen.
- De veiligheidsvragen vóór verwijderen of de automatische back-ups uitschakelen.
- De prullenbak legen of iets definitief verwijderen: wat de AI verwijdert, blijft 7 dagen in de prullenbak.

Als het paneel voor een bediener is vergrendeld, mag de AI alleen afspelen en bedienen.

---

## 7. Wegwijzer, vensters en vragen

Als je zelf iets moet doen (een wachtwoord instellen, een kabel insteken) of iets wilt leren, kan de AI in OpenCue een **wegwijzerkaart** tonen: genummerde stappen rechtsonder.

- **Tonen** opent de bijbehorende instellingenpagina, het menu, de handleiding of het paneel en laat de plek oplichten. Er wordt niets voor je aangeklikt.
- Een klik op de tekst vinkt de stap af.
- Sleep de kaart aan de titel om haar te verplaatsen; **✕** sluit haar.
- De AI kan ook een **venster openen** (bijvoorbeeld de MIDI- of toetsentoewijzing) of je in een eigen dialoog een **vraag met knoppen** stellen en met je antwoord verdergaan.

De kaart verschijnt alleen op deze computer, niet op verbonden tablets.

---

## 8. Veiligheid

- Vóór de eerste wijziging maakt OpenCue een **back-up** van de show (*Bestand → Back-up herstellen*).
- **Wat de AI deed** toont de aanroepen. De laatste 1000 aanroepen blijven daar bewaard, ook na een herstart.
- **Nu verbreken** schakelt de server direct uit.
- Tijdens een lopend evenement is **Alleen lezen** of **Alles uit** de veilige keuze.

---

## 9. Als het niet werkt

- **De AI vindt OpenCue niet:** draait OpenCue? Is de server ingeschakeld en opgeslagen?
- **Een functie ontbreekt:** staat de schakelaar aan? Start het AI-programma na een wijziging opnieuw.
- **Claude Code wordt geweigerd:** na **Nieuwe sleutel maken** moet de regel opnieuw worden uitgevoerd.

---

## 10. Voorbeelden

- „Patch 8 led-PARs vanaf adres 1 en bouw vijf kleurstemmingen als cues.”
- „Schrijf een effect waarbij een witte stip over de lampen loopt en zet het op groep 1.”
- „Start de cuelijst Inloop elke dag om 19 uur.”
- „Zet blackout op toets F9.”
- „Laat me zien waar ik het wachtwoord voor toegang op afstand instel.”
- “Geef alle cues in akte 1 zinvolle namen.”
- “Laad dit podiumdeel als STL van deze link en zet het achter op het podium.”
