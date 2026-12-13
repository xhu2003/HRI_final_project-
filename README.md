# HRI_final_project

Reachy’s spell room is an ASL fingerspelling game played with a Reachy Mini robot. Players sign a word one letter at a time, Reachy’s camera reads each sign, and Pip, the robot’s wizard character, encourages them as they go. Each session lasts **five minutes total**, shared across words.

**Letter pairs:** EL · MS · RH · OA · IT

**Words:** HEATS, MOTHER, HAMLET, MASTER, ALERTS, EARTHS, MORTAL, TRIALS, HOTELS.

- [What you need](#what-you-need)
- [1. Set up the environment](#1-set-up-the-environment)
- [2. Connect Reachy Mini](#2-connect-reachy-mini)
- [3. Run the game](#3-run-the-game)
- [Play a session](#play-a-session)
- [Run without the robot](#run-without-the-robot)
- [Troubleshooting](#troubleshooting)

## What you need

| Item | Details |
|---|---|
| Robot | Reachy Mini Wireless, running daemon version 1.15.1 (the SDK version this project pins) |
| Computer | A Mac. Developed on macOS 15 with Apple silicon; laptop sound uses the macOS `afplay` command |
| Python | 3.12 |
| Disk space | About 3.5 GB for the two Python environments and the model files |
| OpenAI API key | An account with billing and access to `gpt-6-luna` (sign reading and Pip’s lines) and `gpt-4o-mini-tts` (Pip’s voice). Usage is billed to that account |
| Network | Internet access, and a Wi-Fi network on which the Mac can reach the robot |

Node.js is only needed for the optional JavaScript check under [Tests](#tests).

## 1. Set up the environment

Clone the repository:

```sh
git clone https://github.com/xhu2003/HRI_final_project-.git
cd HRI_final_project-/reachy_asl_wizard
```

All commands below run from the `reachy_asl_wizard` folder.

Create the two Python environments:

```sh
python3.12 -m venv .venv312
.venv312/bin/python -m pip install -r requirements-robot.txt
python3.12 -m venv .venv_asl
.venv_asl/bin/python -m pip install -r requirements-recognition.txt
```

| Environment | Used for |
|---|---|
| `.venv312` | The app itself and the robot’s camera and audio |
| `.venv_asl` | Sign recognition, which runs as a separate process |

The two sets of packages differ, so keep them separate. Use these exact folder names and keep them inside `reachy_asl_wizard`: the app starts each one by path.

Download the model files (about 0.5 GB):

```sh
.venv312/bin/python prepare_models.py
```

Wait for `Model assets ready.` Files already downloaded are reused.

Save your OpenAI API key:

```sh
.venv312/bin/python configure_openai.py
```

Paste the key once at the hidden prompt and press Return. It is saved to `.openai-key`, which Git ignores. Never commit or share that file. You can set the `OPENAI_API_KEY` environment variable instead.

## 2. Connect Reachy Mini

1. Power on Reachy Mini and connect it and the Mac to the same Wi-Fi network.
2. In the Reachy Mini Control app, start the physical robot’s daemon (not Simulation).
3. Find the robot’s IP address. Reachy Mini Control shows it, or run the command below and read the `wlan_ip` field:

   ```sh
   curl http://reachy-mini.local:8000/api/daemon/status
   ```

   If several Reachy Minis share the network, `reachy-mini.local` may reach a different one, so use your own robot’s IP address.

4. Open [`deploy-wireless.json`](reachy_asl_wizard/deploy-wireless.json) and set `robot_host` to that address. Leave the other settings as they are. The address usually changes when you move to another network.
5. Check the connection. This does not move the robot:

   ```sh
   .venv312/bin/python app.py --settings deploy-wireless.json --check
   ```

   It should print a status with `"state": "running"`, `"simulation_enabled": false` and `"mockup_sim_enabled": false`.

**macOS permission:** the app you run these commands from (for example Terminal) needs access under **System Settings → Privacy & Security → Local Network**. Without it the connection fails with `No route to host`, even when the robot is fine.

## 3. Run the game

```sh
.venv312/bin/python app.py --settings deploy-wireless.json
```

Then open:

- **Operator screen:** <http://localhost:8765/>
- **Student screen:** <http://localhost:8765/student>

Keep the operator screen away from players, because it shows the answer. The server only accepts connections from the Mac itself, so show the student screen on an extended display rather than a separate tablet.

The first start can take a few minutes. On the operator screen, open **Settings** and check that it shows **Camera: reachy**, then wait until the camera is ready.

Press **Ctrl+C** in Terminal to stop. After changing any code, stop and restart the app; refreshing the browser is not enough.

| Option | Effect |
|---|---|
| `--robot-host <ip>` | Use this address for one run instead of the one in the settings file |
| `--recognizer local` | Read signs with the local SigLIP classifier instead of OpenAI |
| `--openai-model <name>` | Use a different OpenAI model, for example `gpt-5.4-mini-2026-03-17` |
| `--review-detections` | Ask the operator to approve every detected letter |
| `--no-character` | Turn off Pip’s generated lines and voice |
| `--port <number>` | Serve the screens on a different port (default 8765) |

## Play a session

1. Open the **Operator** and **Student** screens.
2. Tap **Begin** on the student screen, or press **Start session**. The shared **5:00** begins after Pip’s introduction, once the camera is ready.
3. Show one sign at a time, briefly lowering the hand between attempts. A matching letter advances automatically with encouragement. A reading that does not match pauses for the operator before any corrective feedback. An unclear image gets help with positioning and is not marked wrong. A hand dip of about 0.1 seconds is enough to separate two signs.
4. When a word is complete, the player points the wand at the tree. The operator presses **Wand pointed — cast spell**, which plays the chime, moves Reachy and wakes the charm on the student screen. The next word follows on the same timer. The camera does not detect the wand.
5. Write completed words on a whiteboard. At time-up, press **New 5-minute session**. **End session** stops everything at once: Pip stops mid-sentence, queued lines and gestures are dropped, Reachy’s head returns to level and the game resets with a fresh 5:00. A session also ends when all nine words are complete.

**When a sign looks wrong,** choose **Student was correct**, **Confirmed incorrect — teach this sign**, or **Read again**. Only a confirmed mistake gives a hand-shape tip and a retry of the same letter. The timer keeps running during review.

**Other controls:** enter the actual sign under **Manual override**, or press **Mark sign correct** once you have checked it yourself. **Last accepted letter** or **Undo last letter** removes a false match. **Pause reading** stops recognition. **Reading & feedback** holds the spoken-feedback and confirmation controls, and **Settings** shows camera, audio and model details.

Under the current word, the operator screen shows a handshape card for each letter. The card for the letter being signed is highlighted and accepted letters are dimmed. The student screen does not show these cards.

The timer and completed words are saved in `.cache/competition.json` and survive a restart. **New 5-minute session** resets them.

**Before players arrive:** test all ten letters on Reachy’s camera. Check that a suspected wrong letter waits for review, that confirming a mistake teaches the same letter, that overriding a false reading advances one letter, that the wand sound waits for the operator’s cast, and that a new session starts at 5:00. Also check undo, camera loss and recovery after a restart.

## Run without the robot

To try the screens and game flow with no robot, camera or API key, run the command below and press **Start session**. After Pip’s introduction, use **Mark sign correct** to move through the letters:

```sh
.venv312/bin/python app.py --robot manual --camera manual --no-character
```

To rehearse sign reading with the Mac’s webcam and speakers (needs the API key, with no robot movement):

```sh
.venv312/bin/python app.py --robot manual --camera webcam --recognizer openai
```

## Troubleshooting

| Problem | What to do |
|---|---|
| `No route to host` | Give your terminal app **Local Network** access (see [Connect Reachy Mini](#2-connect-reachy-mini)) |
| `--check` times out or fails | Confirm the robot’s current IP address, that both devices are on the same network, and that the daemon is running on port 8000 |
| `Deployment requires a physical Reachy` | The daemon is running a simulator. Start the physical robot’s daemon |
| `Set OPENAI_API_KEY locally…` | Run `configure_openai.py` |
| OpenAI rejects the key (HTTP 401) | Run `configure_openai.py` again and paste the key only once |
| Camera preview missing or frozen | Check `recognition.log`, and press **Reconnect** when it appears |
| Wrong or no reading | Enter the signed letter under **Manual override** |
| No robot sound | Check the daemon’s media status. To use the Mac’s speakers instead, add `--audio-output laptop` |
| Game opens on a finished session | Press **New 5-minute session** |
| Port already in use | Stop the earlier copy with Ctrl+C, or add `--port 8766` and open that port |

See also the [official Reachy Mini troubleshooting guide](https://github.com/pollen-robotics/reachy_mini/blob/main/docs/source/troubleshooting.md).

## Tests

```sh
.venv_asl/bin/python -m unittest discover -s tests -v
node --check web/ui.js
```

The tests run without a robot.

## Repository layout

| Path | Contents |
|---|---|
| `reachy_asl_wizard/app.py` | Starts the app and serves the two screens |
| `reachy_asl_wizard/session.py`, `game.py`, `competition.py` | Game rules, session timer and saved results |
| `reachy_asl_wizard/robot.py` | Robot movements and sound |
| `reachy_asl_wizard/recognition*.py`, `vlm_recognizer.py`, `openai_vision.py` | Camera handling and sign recognition |
| `reachy_asl_wizard/character.py`, `character_prompt.txt` | Pip’s dialogue and voice |
| `reachy_asl_wizard/web/` | Operator and student screens |
| `reachy_asl_wizard/sounds/` | Sound files |
| `reachy_asl_wizard/config.json` | Words, letter pairs and round length |
| `reachy_asl_wizard/deploy-wireless.json`, `deploy-lite.json` | Connection settings |
| `Assets/` | 3D-print and laser-cut files |

## Student screen: Lost Magic

The student screen is deliberately minimal: near-black, lots of space, chrome lettering, one line from Pip, one short instruction, and nine charms in a straight grid. Lines are straight only, and no tree is drawn.

- **Lettering:** the big chrome capitals (flared stems, hairline loops and swashes) are drawn in `web/lettering.js`, not taken from a font. Only the letters used by the nine words, LOST MAGIC and ALL HOME exist. Add new letters there before adding words that need them.
- **While spelling:** signed letters turn chrome and the rest stay dim but readable. Directly under each letter, its own marker shows progress: a star once signed, the letter in a lime ring for the one to sign now, and a dot for the rest. Each letter sits in an equal-width column, so letters and markers stay evenly spaced at any screen size.
- **Operator screen:** same look (`web/ui.css`). The middle holds only the word, the handshape cards and Pip’s line, with the review and cast panels under them and manual override at the bottom. The side column holds the camera, the latest reading, **Reading & feedback** and **Settings**. Connection status is in the top bar.
- **Charms:** each word has an abstract 3D charm that only hints at it. HEATS is a silver drop holding molten amber, MOTHER cradles a pearl, HAMLET is a huddle of domes, MASTER is a two-strand knot, ALERTS is a gem-tipped burr, EARTHS is banded strata with a companion, MORTAL is two drops tip to tip, TRIALS is balanced pebbles, and HOTELS is a diamond with a lit stone.
- **Wand moment:** the sleeping charm appears large and pulses. On the cast it wakes in colour, then stays lit in the grid with its word. All nine ends on ALL HOME. **End session** and **New 5-minute session** put every charm back to sleep.
- **Art:** images are in `web/charms/`. Regenerate them with `.venv_asl/bin/python render_charms.py` (about a minute).

## Robot movement

When Reachy isn’t doing a game gesture, its antennas sway slowly, one full sway every eight seconds, mirroring each other. Idle moves the antennas only, and the head rests level. The sway continues while Pip speaks and during signing, pauses while a game gesture plays, does not delay camera readings, and adds no sounds or OpenAI requests.

Game gestures are much larger so they stand apart from the idle sway. They use head tilts, a turn of the body, bounces and wide antenna swings. A matching letter gets a double nod. A suspected mismatch gets no movement while the operator reviews it, and **Confirmed incorrect — teach this sign** triggers a head shake. Word celebrations and the wand cast sway side to side, hints get a puzzled tilt, and time-up gets a slumped head shake.

## Sound cues

- Each accepted letter, including the final one: a faded two-second excerpt of Universfield’s `spell-casting-229208`.
- Wand cast: Universfield’s `magic-spell-278824` (about six seconds), with movement during playback.
- First session introduction: a three-second excerpt of Emand Edroff’s `fairy-dust-magical-chime-576279`.

The edited mono WAVs and source credits are in `sounds/magic_cues.json`. With the physical robot, sound plays through Reachy; student-screen browser sound is optional and off by default. Avoid enabling both speakers if they echo. A mismatch that has not been reviewed never gets an accepted-letter sound.

## Pip and sign recognition

Pip is a passionate forest wizard whose rival Bramble trapped his magic inside an old tree. Players repair letter spells and release the magic with their wand, and Pip responds with hopeful enthusiasm, relief and gratitude. The lines are generated live by a language model and spoken with OpenAI’s Marin voice, delivered as an animated cartoon wizard who stays kind and speaks sign instructions clearly. Adjust the delivery in `VOICE_STYLE` in `character.py`, and the character in `character_prompt.txt`. Without an API key, or with `--no-character`, the app uses text and sound effects.

Letter comparison, timing and scores are deterministic. The recognition model receives only fresh crops of the player’s hand and the permitted alphabet, never the target word or expected letter. After a mismatch, the separate coach may receive the required letter and gives practice tips from the ASL University alphabet chart. Natural signing differs between people, so override a misreading. Use **Pause spoken feedback** to stop guidance while you step in.

The wireless settings use OpenAI vision. `--recognizer local` selects a local classifier, the [SigLIP alphabet image model](https://huggingface.co/prithivMLmods/Alphabet-Sign-Language-Detection). Neither has a measured accuracy with participants. OpenAI errors pause reading, and losing the camera is not treated as a wrong sign. Speech uses temporary WAV uploads required by Reachy’s sound API, deleted after playback. Keys, clips, models and scores are excluded from Git. Logs are in `recognition.log`.

## Assets
* `Spell Cards.ai` is an Adobe Illustrator file for the letter cards that were laser cut and glued for the game. This file was designed by our team from scratch. The images of sign language was [licensed from Adobe Stock](https://stock.adobe.com/images/hand-sign-language-alphabet-collection-vector-line-illustration/242658839). We used font [Antiquarian Scribe from Adobe Fonts](https://fonts.adobe.com/fonts/antiquarian-scribe).
* `Word Cards.ai` is an Adobe Illustrator file for the word cards that were laser cut as a backup, in case the UI failed. We used font [Antiquarian Scribe from Adobe Fonts](https://fonts.adobe.com/fonts/antiquarian-scribe).
* `Wands.3mf` is a printable 3mf file [downloaded from MakerWorld](https://makerworld.com/en/models/1943685-harry-potter-wand-easy-to-print?from=search) and modified slightly. We sanded and painted the wands after printing.
* `reachyFinal.3mf` is the editable witch shell and hat for Reachy. Its inner shape comes from Pollen Robotics’ Reachy Mini skin ([CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/)).
* `front10.gcode.3mf`, `back11.gcode.3mf` and `hat11.gcode.3mf` are the print-ready front, back and hat.

## Data
Survey results are available in aggregate on [Google Drive]([https://docs.google.com/spreadsheets/d/1_HnMEEEbQGG7ZqwwbxRpiE44YG0h7M6X7ZSlwANvnDo/edit?gid=590920831#gid=590920831](https://docs.google.com/spreadsheets/d/1_HnMEEEbQGG7ZqwwbxRpiE44YG0h7M6X7ZSlwANvnDo/edit?usp=sharing)) (Cornell login required).
