# DJ-controller (Hercules DJ Console RMX)

De **Hercules DJ Console RMX** (eerste uitvoering) is te gebruiken als lichttafel voor de show: toetsen starten cues, faders regelen cuelijsten en master, de jogwheels bewegen armaturen en de lampjes in de toetsen tonen wat er loopt.

## Aansluiten

Sluit de controller met USB aan op de computer met OpenCue. **Er is geen stuurprogramma nodig.** Open dan **Bedieningen → DJ-controller...**. Bovenaan staat *Verbonden* zodra het apparaat gevonden is.

Sluit andere DJ-programma's liefst: ze kunnen het apparaat bezetten of op dezelfde toetsen reageren.

## Uitzoeken wat wat is

- **Functies in de afbeelding** schrijft op elk onderdeel wat het doet.
- Onder de afbeelding staat **Laatst bewogen**: beweeg iets en je ziet de naam, de stand in procenten en het commando.
- Rechts staat de hele **toewijzing**, geordend op deck A, midden en deck B en op soort, met zoeken. Wijs een regel aan en het onderdeel wordt in de afbeelding gemarkeerd.
- **Klik op een onderdeel** (afbeelding of lijst) om het commando te openen.
- **Op het apparaat kiezen**: wat je aanraakt wordt rechts geselecteerd en voert **niets** uit.
- **Uitproberen** voert de toewijzing meteen uit, ook zonder apparaat. **Lampjes testen** laat alle 15 lampjes twee seconden branden.

## Als paneel: bekijken en bedienen

**Paneel toevoegen → Invoer → DJ-controller** zet de controller als afbeelding in de interface. Op elk onderdeel staat wat het doet en je bedient het rechtstreeks, **ook zonder aangesloten apparaat** (ook op een tablet). De toewijzing wijzig je daar niet.

- Klik op **toetsen**; ingedrukt houden werkt als op het apparaat (bijvoorbeeld *Blackout vasthouden*).
- Sleep **draaiknoppen** of draai ze met het muiswiel, sleep **faders** of klik op de gewenste plek, sleep **jogwheels** in het rond.
- De knoppen bovenaan wisselen de **modus**. Niet toegewezen onderdelen zijn bleek; onderaan staat het hele commando van het onderdeel onder de muis.
- Waar mogelijk tonen faders de echte waarde van de console (master, cuelijsten, helderheid).

## Modi

Een modus is een volledige toewijzing. Er zijn twee vaste en zo veel eigen modi als je wilt.

- **Programmeren**: licht instellen.
- **Afspelen**: de klare show draaien.
- **Nieuw …** maakt een kopie van de huidige modus onder een eigen naam. *Hernoemen …* en *Verwijderen …* gelden voor eigen modi.
- **Standaardtoewijzing …** herstelt bij de vaste modi de geleverde stand.

**Wisselen:** boven in het venster, op het apparaat met **Beat Lock** (links of rechts: wisselt tussen Programmeren en Afspelen; eigen modi komen daarna; buiten Programmeren branden de lampjes) of op de commandoregel met `DJ Program`, `DJ Play`, `DJ "Mijn modus"`, `DJ Next`.

De modi staan ook in het **bestandsbeheer** onder *DJ-controller*: openen (kiezen), hernoemen, kopiëren, downloaden, uploaden, verwijderen (prullenbak).

## Standaard: in beide modi gelijk

| Onderdeel | Werking |
|---|---|
| Play | Go van de cuelijst (deck A = lijst 1, deck B = lijst 2); lampje aan als die loopt |
| Cue | Pauze / verder (lampje aan bij pauze) |
| Stop | Overgang afbreken, effecten stoppen |
| Vorige / volgende | vorige cue / Go |
| Cue Select | Cuelijst kiezen |
| Load Deck | naar cue 1 van de lijst |
| Vol. deck A / B | Fader van cuelijst 1 / 2 |
| Vol. Main | Grand master |
| Sync | Tempo tikken |
| Pitch A | Tempo 60 tot 180 BPM |
| Scratch | Blackout (met lampje) |
| Beat Lock A / B | Modus wisselen (Programmeren ↔ Afspelen) |

## Standaard: Programmeren

Alles werkt op de **geselecteerde** armaturen.

| Onderdeel | Werking |
|---|---|
| Jogwheel A / B | Pan / tilt |
| Treble, Medium, Bass (deck A) | Kleur mengen: rood, groen, blauw. Links uit, rechts vol |
| Treble, Medium, Bass (deck B) | Focus, prisma, frost |
| Gain A / B | Dimmer / gobo |
| Crossfader | Zoom |
| Keypad 1–6 (A) | Groep 1 tot 6 kiezen |
| Keypad 1–6 (B) | Rood, groen, blauw, wit, amber, magenta |
| Kill (A) | Dimmer 100 %, 50 %, 0 % |
| Kill (B) | Geel, cyaan, effecten uit |
| Source 1 / 2 | Clear / alles aan |
| Pitch Reset A / B | Tempo automatisch / pan en tilt naar het midden |
| Up / Down | Dimmer +10 / −10 |
| Left / Right | vorige / volgende armatuur kiezen |

## Standaard: Afspelen

| Onderdeel | Werking |
|---|---|
| Keypad 1–6 (A) | Cuelijst 3 tot 8: starten of volgende cue |
| Treble, Medium, Bass (deck A) | Faders van cuelijst 3, 4, 5 |
| Treble, Medium, Bass (deck B) | Faders van cuelijst 6, 7, 8 |
| Keypad 1–6 (B) | Cue 1 tot 6 van de gekozen lijst |
| Kill Treble / Medium (A) | Clear / effecten uit |
| Kill Treble / Medium (B) | alles naar 100 % / 0 % |
| Kill Bass (A, B) | donker zolang ingedrukt |
| Source 1 | Clear |
| Pitch Reset A | Tempo automatisch |
| Up / Down / Left | Timecode start / stop / pauze |

## Zelf toewijzen

Elk onderdeel voert een commando van de **commandoregel** uit. Alles wat je daar kunt typen werkt ook hier (zie de *Commandoreferentie*). *Voorinstelling invoegen...* vult veelgebruikte commando's in.

- **Toetsen** hebben de soorten *toets*, *schakelaar* (om en om twee commando's), *vasthouden* (een commando bij indrukken, een bij loslaten), *dubbelklik* en *lang indrukken*.
- **Faders en draaiknoppen** zetten hun waarde in `{value}`. De **hele slag** loopt van *van* tot *tot* (normaal 0 tot 100): links 0 %, midden 50 %, rechts 100 %, in stappen van 0,5.
- **Jogwheels** zetten hun stappen in `{delta}`, met teken: `Pan {delta}`.
- Een knop kan de stand van **andere knoppen** gebruiken: `Color {a.high} {a.mid} {a.bass}` (`a.` = deck A, `b.` = deck B, `m.` = midden).
- **Pickup**: de fader neemt pas over als hij de huidige waarde bereikt, zo springt er niets.
- **Lampje brandt bij**: 15 toetsen hebben een lampje (Scratch en per deck Play, Cue, Cue Select, Source, Sync, Beat Lock, Pitch Reset).
- **Opschrift:** onder het commando kun je zelf benoemen wat op het onderdeel staat (bijvoorbeeld *Refrein*). Leeg = uit het commando. Eigen teksten hebben een blauwe achtergrond.

## Meenemen naar een andere computer

**Exporteren …** bewaart de getoonde modus in een klein bestand. **Importeren …** voegt hem op de andere computer als modus toe en kiest hem. Er wordt niets overschreven. De modi horen bij het programma, niet bij de show; de *back-up* in het bestandsbeheer neemt ze mee. Ook *Show exporteren …* kan ze in het pakket stoppen: klap daar **DJ-controller (toewijzingen)** open en kies de modi (standaard uit).

## Door de AI laten toewijzen

Met de **MCP-server** (handleiding *MCP*) kan een AI de controller bekijken (lijst van onderdelen en een afbeelding), commando's toewijzen, modi aanmaken en wisselen. Voorbeeld: "Zet mijn zes cuelijsten op de linker keypads."

## Goed om te weten

- De knoppen **Mic Vol.** en **Phones Vol.** zijn puur analoog en sturen niets.
- **Wissen en overschrijven zijn vanaf het apparaat geblokkeerd**, zodat een per ongeluk geraakte toets niets vernietigt.
- De controller hangt aan de hoofdcomputer. Toewijzen kan ook vanaf een tablet of tweede computer.

## Als er niets aankomt

1. Staat *Controller aan* aan?
2. Sluit andere DJ-programma's en sluit het apparaat opnieuw aan, liefst rechtstreeks op de computer.
3. Staat *Op het apparaat kiezen* aan? Dan wordt er met opzet niets uitgevoerd.
4. Knoppen en jogwheels werken in de modus Programmeren alleen als er armaturen zijn **geselecteerd** die die eigenschap hebben.
