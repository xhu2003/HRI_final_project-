# HRI_final_project

Reachy’s spell room is an ASL word game. Each session lasts **five minutes total**, shared across words. Both screens show the same timer; keep team results on your whiteboard.

**Letter pairs:** EL · MS · RH · OA · IT

**Words:** HEATS, MOTHER, HAMLET, MASTER, ALERTS, EARTHS, MORTAL, TRIALS, HOTELS.

## Setup

From the repository root, using Python 3.12:

```sh
cd reachy_asl_wizard
python3.12 -m venv .venv312
.venv312/bin/python -m pip install -r requirements-robot.txt
python3.12 -m venv .venv_asl
.venv_asl/bin/python -m pip install -r requirements-recognition.txt
.venv312/bin/python prepare_models.py
.venv312/bin/python configure_openai.py
```

Enter the OpenAI API key at the hidden prompt. It saves to ignored `.openai-key`; never share it. The API account needs billing/model access. Keep both Python environments separate. Include `sounds/` and `web/`. Model downloads need internet.

## Connect and launch

Power on Wireless Reachy, connect it and the Mac to the same Wi-Fi, and start the physical daemon in Reachy Mini Control. Set `robot_host` in `deploy-wireless.json` to the robot’s current address.

```sh
.venv312/bin/python app.py --settings deploy-wireless.json --check
.venv312/bin/python app.py --settings deploy-wireless.json
```

The check must show a running daemon with both simulation flags false. Open [operator](http://localhost:8765/) and [student](http://localhost:8765/student) screens. Use their **Operator / Student** switch, or **Open student separately** on an extended display. The server listens on localhost; another tablet cannot connect directly.

For a Mac-camera rehearsal, use `.venv312/bin/python app.py --robot manual --camera webcam --recognizer openai`. This uses Mac speakers and no robot movement. Ctrl+C stops the app. After code updates, stop and restart the Terminal app; refreshing the browser alone is insufficient.

## Run the game

1. Open the **Operator** and **Student** views. Check that Settings shows **Camera: reachy** for physical deployment.
2. Tap **Begin** on the student screen or **Start session**. The shared **5:00** begins after the introduction and camera readiness.
3. Show one sign at a time, briefly lowering the hand between attempts. Matching letters advance with encouragement. A nonmatching reading pauses for operator review before any corrective feedback; unclear images receive positioning help without a wrong-sign grade. A hand dip of about 0.1 seconds across at least two fresh frames is enough; release is checked during praise.
4. After a completed word, point the wand at the tree. The operator presses **Wand pointed — cast spell** to sync the six-second chime, joyful Reachy movement and the charm waking on the student screen. The next word follows after the celebration, keeping the same timer. The camera does not detect the wand.
5. Record completed words on your whiteboard. At time-up, use **New 5-minute session**. **End session** stops everything at once. Pip stops mid-sentence, queued lines and gestures are dropped, Reachy's head returns to level, and the game resets to the start with a fresh 5:00 timer. All nine words completed also ends a session.

Under the current word, the operator view shows a handshape card for each of its letters. The card for the letter being signed is highlighted, and accepted letters are dimmed. The cards are cropped from `reachy_asl_wizard/web/asl_alphabet_chart.png` into `web/signs/` for the ten letters the word list uses. The student view does not show them.

For a suspected mismatch, choose **Student was correct**, **Confirmed incorrect — teach this sign**, or **Read again**. Only a confirmed mistake triggers a specific reference hand-shape tip and retry at the same slot. The five-minute timer continues during review. You can also enter the actual sign under **Manual override**, or use **Mark sign correct** when you have verified the current sign yourself. Choose **Last accepted letter** or **Undo last letter** to retract a false match. **Pause reading** stops recognition; **Reading & feedback** keeps spoken-feedback and confirmation controls visible. **Settings** holds camera/audio details and the selected recognition model. Corrections update in place without reloading.

The running timer and internal completed-word record survive restart in ignored `.cache/competition.json`. **New 5-minute session** resets this record and the timer; no leaderboard or team setup is displayed.

<<<<<<< HEAD
**Current model:** [SigLIP alphabet image classifier](https://huggingface.co/prithivMLmods/Alphabet-Sign-Language-Detection), with hand cropping and operator confirmation. Edit activity settings in [`config.json`](reachy_asl_wizard/config.json). Physical robot camera/audio and participant recognition accuracy still require on-site verification. [Official Reachy troubleshooting](https://github.com/pollen-robotics/reachy_mini/blob/main/docs/source/troubleshooting.md).

## Assets
* `Spell Cards.ai` is an Adobe Illustrator file for the letter cards that were laser cut and glued for the game. This file was designed by our team from scratch. The images of sign language was [licensed from Adobe Stock](https://stock.adobe.com/images/hand-sign-language-alphabet-collection-vector-line-illustration/242658839). We used font [Antiquarian Scribe from Adobe Fonts](https://fonts.adobe.com/fonts/antiquarian-scribe).
* `Word Cards.ai` is an Adobe Illustrator file for the word cards that were laser cut as a backup, in case the UI failed. We used font [Antiquarian Scribe from Adobe Fonts](https://fonts.adobe.com/fonts/antiquarian-scribe).
* `Wands.3mf` is a printable 3mf file [downloaded from MakerWorld](https://makerworld.com/en/models/1943685-harry-potter-wand-easy-to-print?from=search) and modified slightly. We sanded and painted the wands after printing.
=======
When Reachy isn't doing a game gesture, its antennas sway slowly, one full sway every eight seconds, the two antennas mirroring each other. Idle sends antenna targets only and never moves the head; the head rests level from startup or from the end of the last gesture. The sway continues while Pip speaks and during signing, pauses only while a game gesture plays, doesn't delay camera readings, and adds no sounds or OpenAI requests.

Game gestures are deliberately much larger so they stand apart from the idle sway. They use head tilts, a turn of the body, bounces and wide antenna swings. A matching letter still advances automatically, now with a clear double nod. A suspected mismatch gets no movement while the operator reviews it. **Confirmed incorrect — teach this sign** triggers a head shake. Word celebrations and the wand cast sway side to side. Hints get a puzzled tilt, and time-up gets a slumped head shake.

## Student screen: Lost Magic

The student screen is deliberately minimal: near-black, lots of space, chrome lettering, one line from Pip, one short instruction, and nine charms in a straight grid. Lines are straight only, and no tree is drawn.

- **Lettering:** the big chrome capitals (flared stems, hairline loops and swashes) are drawn in `web/lettering.js`, not taken from a font. Only the letters used by the nine words, LOST MAGIC and ALL HOME exist. Add new letters there before adding words that need them.
- **While spelling:** signed letters turn chrome and the rest stay dim but readable. Directly under each letter, its own marker shows progress: a star once signed, the letter in a lime ring for the one to sign now, and a dot for the rest. The markers are drawn as part of the word (`web/lettering.js`), so they stay aligned at any screen size. While spelling, each letter sits in an equal-width column, so letters and markers are evenly spaced.
- **Operator screen:** same look (`web/ui.css`). The middle holds only the word, the handshape cards (white line art that also shows progress, each directly under its letter) and Pip's line, with the review and cast panels directly under them and manual override at the bottom. The side column holds the camera, the latest reading, **Reading & feedback** and **Settings**. Connection status is in the top bar, and no team or score line is shown. Its controls and their behaviour are unchanged: matching signs advance automatically, and a mismatch waits for your decision.
- **Charms:** each word has an abstract 3D charm that only hints at it. HEATS is a silver drop holding molten amber, MOTHER cradles a pearl, HAMLET is a huddle of domes, MASTER is a two-strand knot, ALERTS is a gem-tipped burr, EARTHS is banded strata with a companion, MORTAL is two drops tip to tip, TRIALS is balanced pebbles, and HOTELS is a diamond with a lit stone.
- **Wand moment:** the sleeping charm appears large and pulses. On the cast it wakes in colour, then stays lit in the grid with its word. All nine ends on ALL HOME. **End session** and **New 5-minute session** put every charm back to sleep.
- **Art:** images are in `web/charms/`. Regenerate them with `.venv_asl/bin/python render_charms.py` from `reachy_asl_wizard` (about a minute).

## Sound cues

- Each accepted letter, including the final one: a faded two-second excerpt of Universfield’s `spell-casting-229208`.
- Wand cast: Universfield’s `magic-spell-278824` (about six seconds), with movement during playback.
- First session introduction: a three-second excerpt of Emand Edroff’s `fairy-dust-magical-chime-576279`.

The edited mono WAVs and source credits are in `sounds/magic_cues.json`. Physical mode plays through Reachy; student browser sound is optional and off by default. Avoid enabling both speakers if they echo. Unreviewed mismatches never get an accepted-letter sound.

## Pip, recognition, and testing

Pip uses live LLM dialogue and OpenAI’s conversational voice. Pip is a passionate forest wizard whose rival Bramble trapped his magic inside an old tree. Students repair letter spells and release the magic with their wand; Pip responds with hopeful enthusiasm, relief and gratitude. Marin speaks as an animated cartoon wizard. The voice is bubbly and wonder-filled, with a wide pitch range, gasps of delight and playful interjections. It stays kind and never stern, and sign instructions are spoken clearly. Adjust the delivery in `VOICE_STYLE` in `character.py`. The active wizard prompt in `character_prompt.txt` guides introductions, encouragement, positioning help and celebrations; factual retry tips remain grounded in the ASL reference chart. Letter comparison, time, and scores remain deterministic. The recognition VLM receives only fresh hand crops and its permitted alphabet—never the target word or expected letter. The separate coach may receive the required letter after a mismatch, and gives reference practice tips from the ASL University alphabet chart, rather than inventing a diagnosis. Natural signing variants exist; override a model misreading. Use **Pause spoken feedback** to suspend guidance while intervening. Edit `character_prompt.txt` to adjust its style. Without an API key, or with `--no-character`, the app uses text and sound effects rather than obsolete scripted speech.

Recognition and character dialogue default to `gpt-6-luna`; speech remains OpenAI TTS with Marin. Use `--openai-model gpt-5.4-mini-2026-03-17` to compare or roll back recognition without changing the interface. Settings shows the active model. The Wireless preset uses OpenAI vision; `--recognizer local` selects the existing local classifier. Neither has established participant accuracy. OpenAI errors pause reading; camera loss is not treated as a wrong sign. Speech uses temporary WAV uploads required by Reachy’s sound API, deleted locally after playback. Keys, clips, models, and scores are excluded from Git.

Before students arrive, test all ten letters on the physical camera. Check a suspected wrong first letter waits for review without feedback, confirming a mistake teaches the same letter, overriding a false negative advances one slot, a whole word adds exactly one point, wand sound waits for the operator’s cast, the next word keeps the same timer, and a new session starts at 5:00. Check undo, camera loss, and restart recovery. Logs are in `recognition.log`.

Checks: `.venv_asl/bin/python -m unittest discover -s tests -v` and `node --check web/ui.js`.

Changes are on `feature/magic-student-auto-recognition`. `checkpoint-before-team-rounds` preserves the previous word/retry mode. Stop the app and ensure Git is clean before switching versions. API keys and saved competition data are not part of Git rollback.
>>>>>>> feature/magic-student-auto-recognition
