# HRI_final_project

Reachy’s spell room: students draw a word from a digital magic box, then fingerspell it to Reachy. The student and operator screens share one round. Stable detections are recorded automatically; operator correction remains available.

**Letters:** EL · MS · RH · OA · IT

**Words:** HATERS, HEATS, MOTHER, HAMLET, MASTER, ALERTS, EARTHS, MORTAL, TRIALS, HOTELS.

## Setup

From the repository root (Python 3.12; prepared Mac setup):

```sh
cd reachy_asl_wizard
python3.12 -m venv .venv312
.venv312/bin/python -m pip install -r requirements-robot.txt
python3.12 -m venv .venv_asl
.venv_asl/bin/python -m pip install -r requirements-recognition.txt
.venv312/bin/python prepare_models.py
```

Keep the environments separate. Include the repository’s `sounds/` and `web/` folders. Model downloads require internet.

## Choose recognition

**OpenAI trial:** use an OpenAI API account with billing/model access, then enter the key locally (hidden input):

```sh
.venv312/bin/python configure_openai.py
```

This saves `.openai-key`, excluded from Git. Never share that file or paste keys into chat. Alternatively set `OPENAI_API_KEY` in the launch environment. The trial uses `gpt-5.4-mini-2026-03-17`; `--openai-model MODEL_ID` overrides it. No additional API library is required. Two steady, unmirrored hand crops are sent to OpenAI per reading; target words and expected letters are excluded. `store:false` is requested; this is not a guarantee of zero provider retention. Images are not saved by this application.

**Offline:** `--recognizer local` uses the existing SigLIP ASL classifier. Model availability, fine finger positions, hand orientation, and camera quality affect results. Neither route has established accuracy with your participants. OpenAI errors pause reading rather than silently switching models; an unclear result adds no letter and retries after a short pause. VLM confidence percentages are not invented.

## Launch and test

For a hardware-free rehearsal (Mac camera and speakers, no robot movement):

```sh
.venv312/bin/python app.py --robot manual --camera webcam --recognizer openai
```

For the **physical Wireless Reachy**, connect the Mac and robot to the same Wi-Fi and start the physical daemon. Set `robot_host` in `deploy-wireless.json` to the actual robot address, then:

```sh
.venv312/bin/python app.py --settings deploy-wireless.json --check
.venv312/bin/python app.py --settings deploy-wireless.json --recognizer openai
```

The check must report a running physical daemon, with both simulation flags false. The Wireless preset now selects OpenAI recognition and uses Reachy’s camera and speaker. Use `--recognizer local` for either launch if testing offline. Stop with Ctrl+C.

Open **operator:** [localhost:8765](http://localhost:8765/) and **student:** [localhost:8765/student](http://localhost:8765/student), preferably on an extended display. Use the **Operator / Student** switch at the top of either screen; the current round stays intact. **Open student separately** supports a second display. The student view uses a witch’s spell chest, moon, potion, and parchment word reveal. Both are served from the same Mac; this release listens on localhost, not another tablet. Keep the operator screen away from students.

1. Wait for camera readiness; verify the preview follows a hand in front of the selected camera. Physical mode must say **Camera: reachy**.
2. Let the student tap the magic box. It draws without repetition until the word bank is exhausted; both screens receive the same word. Browser chimes unlock on the student’s tap; the sound toggle mutes them.
3. Show one steady sign at a time. OpenAI waits about 0.6 seconds for a steady hand before the API request; network/model time is additional and shown in the operator view. A recorded letter gets a chime, a small Reachy gesture, and a student progress sparkle. A sparkle means recorded, not correct.
4. Lower the hand out of view briefly between signs; the app waits for a clear view before reading another. No approval is needed in automatic mode. **Require confirmation** restores supervised proposals when needed.
5. If needed, **Pause reading**, then choose **Last recorded letter** to correct, or **Next empty slot** to add a missed sign. **Undo** removes the last entry. Corrections do not reload the page. Resume when ready.
6. Once all letters are recorded, point the wand and press **Cast my spell** on the student screen (or the operator’s Cast button). A first incorrect word gets the exact error count and one whole-word retry; a second error ends in review. **End / new round** resets for the next draw.

Before participants arrive, test all ten letters with the actual camera. Compare recorded letters and response time against what was signed. Test HEATS success, HEATT → one-error retry, correction/undo, lost internet, and a held hand not being counted twice. Physical camera/audio/gestures and real sign accuracy still require on-site validation.

## Personality and recovery

**Pip** is Reachy’s curious apprentice witch’s familiar. With an API key configured, Pip’s lines are composed by the LLM and voiced on demand by OpenAI (`gpt-4o-mini-tts`, `coral`)—no offline voice-pack preparation. This covers the introduction, letter acknowledgements, positioning guidance, whole-word results, and retries. Small listening chimes fill longer detection waits. Guidance uses fresh camera observations, has cooldowns, and is cancelled when the observation or round changes. It never reveals the target sign or judges an individual letter. Exact retry counts remain controlled by the game.

The robot’s sound API needs a short WAV upload, so each live response uses a temporary transport file in ignored `.cache/character/`, deleted after playback. Dialogue generation does not block the web UI. Reading waits briefly for feedback and during playback; detections begun before spoken guidance are discarded. API failures show brief fallback text. Edit `character_prompt.txt` and `VOICE_STYLE` in `character.py` to adjust Pip. `--no-character` restores the prior voice/interaction. The student screen identifies the generated voice.

If reading fails, inspect the operator warning and `recognition.log`; correct the connection/key/quota, then Resume. Use Reconnect camera after camera initialization errors. For a busy port, stop the previous app or add `--port 8766`. No automatic fallback to the Mac camera occurs in physical mode.

## Version control

Changes are isolated on `feature/magic-student-auto-recognition`. `checkpoint-before-magic-ui` marks the prior version, including the deployment settings present before this change. To try it later, stop the app, ensure `git status` is clean, and run `git switch --detach checkpoint-before-magic-ui`; return with `git switch feature/magic-student-auto-recognition`. Do not overwrite uncommitted teammate work. Models, environments, and API keys are not versioned.

Run checks from the application folder: `.venv_asl/bin/python -m unittest discover -s tests -v` and `node --check web/ui.js`.
