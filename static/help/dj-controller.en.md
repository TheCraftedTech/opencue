# DJ controller (Hercules DJ Console RMX)

The **Hercules DJ Console RMX** (first version) can be used as a desk for the show: buttons start cues, faders control cue lists and the master, the jog wheels move fixtures, and the lamps in the buttons show what is running.

## Connecting

Plug the console into the computer running OpenCue with USB. **No driver is needed.** Then open **Controls → DJ controller...**. *Connected* appears at the top once the console is found.

Best close other DJ programs: they can occupy the console or react to the same buttons.

## Finding out what is what

- **Functions on the picture** writes on every part what it does.
- **Last touched** below the picture: move something on the console and you see its name, position in percent and command.
- On the right is the whole **mapping**, sorted by deck A, middle and deck B and by kind, with a search. Point at a row and the part is marked in the picture.
- **Click a part** (picture or list) to open its command.
- **Select on the device**: whatever you touch is selected on the right and triggers **nothing**.
- **Try it** runs the mapping at once, even without a console. **Test lamps** lights all 15 lamps for two seconds.

## As a panel: look and operate

**Add panel → Input → DJ controller** puts the controller into the interface as a picture. Every part says what it does and you operate it directly, **even without a connected device** (also on a tablet). The mapping cannot be changed there.

- Click **buttons**; holding one works as on the device (for example *Blackout, hold*).
- Drag **knobs** or turn them with the mouse wheel, drag **faders** or click where you want them, drag **jog wheels** in circles.
- The buttons at the top switch the **mode**. Unassigned parts are pale; the line at the bottom shows the whole command of the part under the mouse.
- Where possible, faders show the real value of the console (master, cue lists, brightness).

## Modes

A mode is a complete mapping. There are two fixed ones and any number of your own.

- **Program**: setting up the light.
- **Play**: running the finished show.
- **New ...** creates a copy of the current mode under your own name. *Rename ...* and *Delete ...* work for your own modes.
- **Default mapping...** restores the delivered state of a fixed mode.

**Switching:** at the top of the window, on the console with **Beat Lock** (left or right: toggles between Program and Play; your own modes come after them; the lamps are lit outside Program), or on the command line with `DJ Program`, `DJ Play`, `DJ "My mode"`, `DJ Next`.

The modes are also in the **file manager** under *DJ controller*: open (select), rename, copy, download, upload, delete (trash).

## Default mapping: the same in both modes

| Part | Effect |
|---|---|
| Play | Go of the cue list (deck A = list 1, deck B = list 2); lamp on while it runs |
| Cue | Pause / resume (lamp on while paused) |
| Stop | Stop the fade, end effects |
| Previous / next | previous cue / Go |
| Cue Select | Select the cue list |
| Load Deck | to cue 1 of the list |
| Vol. deck A / B | Fader of cue list 1 / 2 |
| Vol. Main | Grand master |
| Sync | Tap the tempo |
| Pitch A | Tempo 60 to 180 BPM |
| Scratch | Blackout (with lamp) |
| Beat Lock A / B | Switch mode (Program ↔ Play) |

## Default mapping: Program

Everything acts on the **selected** fixtures.

| Part | Effect |
|---|---|
| Jog wheel A / B | Pan / tilt |
| Treble, Medium, Bass (deck A) | Mix the colour: red, green, blue. Left off, right full |
| Treble, Medium, Bass (deck B) | Focus, prism, frost |
| Gain A / B | Dimmer / gobo |
| Crossfader | Zoom |
| Keypad 1–6 (A) | Select group 1 to 6 |
| Keypad 1–6 (B) | Red, green, blue, white, amber, magenta |
| Kill (A) | Dimmer 100 %, 50 %, 0 % |
| Kill (B) | Yellow, cyan, effects off |
| Source 1 / 2 | Clear / everything on |
| Pitch Reset A / B | Automatic tempo / pan and tilt to the centre |
| Up / Down | Dimmer +10 / −10 |
| Left / Right | select previous / next fixture |

## Default mapping: Play

| Part | Effect |
|---|---|
| Keypad 1–6 (A) | Cue lists 3 to 8: start, or next cue |
| Treble, Medium, Bass (deck A) | Faders of cue lists 3, 4, 5 |
| Treble, Medium, Bass (deck B) | Faders of cue lists 6, 7, 8 |
| Keypad 1–6 (B) | Cue 1 to 6 of the selected list |
| Kill Treble / Medium (A) | Clear / effects off |
| Kill Treble / Medium (B) | everything to 100 % / 0 % |
| Kill Bass (A, B) | dark while held |
| Source 1 | Clear |
| Pitch Reset A | Automatic tempo |
| Up / Down / Left | Timecode play / stop / pause |

## Assigning your own

Every part runs a command of the **command line**. Everything you can type there works here too (see the *Command reference*). *Insert a preset...* fills in common commands.

- **Buttons** have the kinds *Key*, *Switch* (two commands in turn), *Hold* (one command on press, one on release), *Double click* and *Long press*.
- **Faders and knobs** put their value into `{value}`. The **whole travel** goes from *from* to *to* (normally 0 to 100): left 0 %, middle 50 %, right 100 %, in steps of 0.5.
- **Jog wheels** put their steps into `{delta}`, with a sign: `Pan {delta}`.
- A knob can use the position of **other knobs**: `Color {a.high} {a.mid} {a.bass}` (`a.` = deck A, `b.` = deck B, `m.` = middle).
- **Pickup**: the fader only takes over once it reaches the current value, so nothing jumps on first touch.
- **Lamp lights when**: 15 buttons have a lamp (Scratch and per deck Play, Cue, Cue Select, Source, Sync, Beat Lock, Pitch Reset).
- **Label:** below the command you can name what the part shows (for example *Chorus*). Empty = taken from the command. Your own texts have a blue background.

## Taking it to another computer

**Export ...** saves the shown mode as a small file. **Import ...** adds it on the other computer as a mode and selects it. Nothing is overwritten. The modes belong to the program, not to the show; the *backup* in the file manager includes them. *Export show …* can add them to the package too: open **DJ controller (mappings)** there and choose the modes (off by default).

## Letting the AI assign

With the **MCP server** (guide *MCP*) an AI can look at the console (list of all parts and a picture), assign commands, create and switch modes. Example: "Put my six cue lists on the left keypads."

## Good to know

- The knobs **Mic Vol.** and **Phones Vol.** are purely analogue and send nothing.
- **Delete and overwrite are blocked from the console**, so a button hit by accident cannot destroy data.
- The console is connected to the main computer. You can also assign from a tablet or a second computer.

## If nothing arrives

1. Is *Controller on* switched on?
2. Close other DJ programs and plug the console in again, preferably directly into the computer.
3. Is *Select on the device* switched on? Then nothing is triggered on purpose.
4. Knobs and jog wheels in Program mode only work while fixtures are **selected** that have the property.
