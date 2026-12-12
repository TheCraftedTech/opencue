# AI controls OpenCue (MCP server)

Through the **MCP server** an AI on this computer (for example **Claude Desktop** or **Claude Code**) can read and program your show: patch fixtures, build cues and effects, set up the 3D stage, assign keys and more. You write what you want in plain sentences. What the AI may do is decided by you in OpenCue.

This is not the built-in *AI assistant*: there a local model does the work, here a separate AI program connects to OpenCue.

---

## 1. Connect

1. Open **Settings → MCP server**, switch **MCP server** on and press **Save**.
2. **Claude Desktop:** press **Set up**. OpenCue creates a small file with which Claude Desktop installs the connection. You only need to do this once.
3. **Claude Code:** copy the line shown and run it once in a terminal. It contains your key, do not pass it on.

Unless you allow more, only this computer can connect. After an update of OpenCue, restart OpenCue and the AI program once.

---

## 2. From another device

**In the same network** (a laptop with Claude Code, a second PC with Claude Desktop):

1. **Settings → MCP server → Network:** switch on **Reachable in the network** and press **Save**. If the Windows Firewall has no rule yet, the button below adds it.
2. Under **Devices**, add one for every computer and choose its permissions: **Read only**, **Read and change** or **Like this PC**. No device may do more than the permission switches allow.
3. **Claude Code:** **Copy Claude Code command** and run the line in a terminal on the other computer. **Claude Desktop:** create the **File for Claude Desktop**, copy it to the other computer and install it there as an extension.

- Every device has its own key. **Remove** locks it out at once. The key of this PC never works from the network.
- The connection is **not encrypted**. Only switch this on in a network you trust, not in the Wi-Fi of an unknown venue. Addresses from the internet are refused.
- File paths you give the AI are always on the computer that runs OpenCue.

**From your phone, also on the go:** use **Remote Control** of Claude Code. Run `claude remote-control` on the computer and open the session in the Claude app. OpenCue itself does not need to be reachable in the network for this; the computer has to be on and the session running. The Claude app cannot connect to OpenCue directly.

---

## 3. Permissions

Every function has its own switch. The switches are sorted by **category**, and inside each category into three kinds:

| Kind | Meaning |
| --- | --- |
| **Read** | The AI sees something but changes nothing. |
| **Change** | The AI builds and changes things. |
| **Critical** | Deleting, overwriting, running commands and steps that take effect at once (DMX output, network port). |

- The buttons **Read only**, **Write**, **Everything incl. critical** and **All off** only fill in the switches. Afterwards you can change every single one.
- Next to each category, the buttons **Read**, **Change** and **Critical** switch that whole kind of the category.
- Open a category to see every function on its own.
- If you have a **custom** selection, functions added by an update are off at first.
- Remember to press **Save**.

---

## 4. What the AI can do

| Category | Examples |
| --- | --- |
| Show files and backups | save, open, back up, restore |
| Fixtures and groups | patch, addresses, groups, import and export MVR, build the *Layout* view of the selection |
| Fixture library | create own fixture types |
| Programmer, variables, cues, effects | build looks, store cues, create effects |
| Effect scripts | write new effects and check them first without lamps |
| Music and timeline | analyse music and build a light show for it |
| Schedule, keyboard shortcuts, MIDI, OSC, DMX input | for example "start cue 1 at 7 pm" or "key F6 runs a command" |
| DJ controller | for example "put my cue lists on the left keypads"; the AI sees the mapping and a picture of the console |
| DMX output and settings | Art-Net, sACN, USB, port, language, colours, default values |
| 3D stage, layouts and panels | build the stage, aim lamps, look at pictures of it, arrange the screen |
| Chat and notes | checklists and messages for you |
| Deleting files and the trash | delete layouts, stages, media, effect scripts and more (*critical*), bring them back from the trash |
| Overview and many changes | check the whole show for problems, read all cues with their content, rename many cues at once |
| Files from the internet | load a 3D model (STL, OBJ), picture, sound, video or GDTF from a direct link (*critical*); search and load fixtures from GDTF Share |
| Screens, streams, MIDI | put pictures and videos on screens of the 3D stage, add camera streams, “learn” a MIDI signal |

For GDTF Share you sign in once yourself in the fixture library; the AI never gets the password. From a link it only loads from the internet, not from your network, and runs none of it.

It can also take a **picture of the interface** with any saved layout without switching your window.

Of the **3D stage** it takes pictures from any position and in any direction, or one **overview**: a grid of 3 × 3 tiles with the eight sides and the top view. Fixtures carry their number and a glowing outline; it picks room light, haze and brightness for the picture itself, your stage stays unchanged. With **aim lines** it sees what every fixture points at and gets the points that are hit.

---

## 5. Templates

There are ready-made templates for common tasks. In **Claude Desktop** you find them under the plus button in *OpenCue*, in **Claude Code** type `/mcp__opencue__` and pick one.

| Template | What happens |
| --- | --- |
| Check the show (`check_show`) | looks for mistakes and gaps, changes nothing |
| Cue overview (`cue_overview`) | all cues with name and what they do |
| Name the cues (`name_cues`) | suggests names and renames them all after your OK |
| Light show to music (`music_to_cues`) | analyses a song and builds cues on the timecode |
| Build the 3D stage (`build_stage`) | from your description of the venue |
| Tidy up the layout (`tidy_layout`) | suggests a clearer arrangement |

Templates give no extra permissions.

---

## 6. What the AI can never do

- Set passwords, change remote access or the controller sign-in, create API keys.
- Change the MCP server and its permissions.
- Change the operator lock, the built-in assistant, updates, the data folder, autostart and firewall.
- Switch off the safety questions before deleting, or the automatic backups.
- Empty the trash or delete anything for good: what the AI deletes stays in the trash for 7 days.

While the console is locked as an operator console, the AI may only play back and control.

---

## 7. Signpost, windows and questions

When you have to do something yourself (set a password, plug in a cable) or want to learn something, the AI can show you a **signpost card** in OpenCue: numbered steps at the bottom right.

- **Show** opens the matching settings page, menu, guide or panel and lets the spot light up. Nothing is clicked for you.
- A click on the text ticks the step off.
- Drag the card by its title to move it; **✕** closes it.
- The AI can also **open a window** (for example the MIDI or keyboard assignment) or ask you a **question with buttons** in its own dialog and carry on with your answer.

The card appears only on this computer, not on connected tablets.

---

## 8. Safety

- Before its first change OpenCue takes a **backup** of the show (*File → Restore backup*).
- **What the AI did** lists its calls. The last 1000 calls are kept there, also after a restart.
- **Disconnect now** switches the server off at once.
- During a running event, **Read only** or **All off** is the safe choice.

---

## 9. If it does not work

- **The AI does not find OpenCue:** is OpenCue running? Is the server switched on and saved?
- **A function is missing:** is its switch on? Restart the AI program after a change.
- **Claude Code is rejected:** after **Generate new key** the line has to be run again.

---

## 10. Examples

- "Patch 8 LED PARs from address 1 and build five colour looks as cues."
- "Write an effect in which a white dot runs across the lamps and put it on group 1."
- "Start the cue list Doors every day at 7 pm."
- "Put blackout on key F9."
- "Show me where to set the remote access password."
- “Give all cues in Act 1 sensible names.”
- “Load this riser as an STL from this link and put it at the back of the stage.”
