# HRI_final_project

Reachy’s spell room is a team ASL competition. Each team gets **5 minutes total** to complete as many word spells as possible. Both screens show the live team timer. Record scores on your whiteboard; the operator retains a completed-word count.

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

## Run the competition

1. In **Team setup**, choose and name the teams. **Manage competition** adds teams or resets all scores/timers for a new competition.
2. Check the live camera. Physical mode must say **Camera: reachy**. Keep one signing hand fully visible.
3. The student opens the spell chest. Pip introduces the team turn; its **5:00 starts after the introduction and camera readiness**.
4. Show one letter at a time. Matching readings fill the current slot; nonmatching readings stay on that slot with immediate guidance. Lower the hand briefly between attempts. Unclear images add no letter. There is no whole-word retry limit; keep practising the current letter within the team’s remaining time.
5. Completing every letter earns **one word point automatically**. Point the wand during the completion sound and six-second celebration; the next word then follows automatically. Wand detection is not required. The team timer continues; there is no Cast button or timer reset between words. Each configured word scores once per team.
6. At time-up, the team’s score is final. Completing all nine words also ends its turn. Choose the next team; it receives a fresh 5:00. Record results on your whiteboard; the student screen has no leaderboard.

If recognition misreads a student, pause reading and enter what was actually signed in **Current sign / current slot**. To retract a falsely accepted letter, use **Last accepted letter** or **Undo**. Undo during the word-completion celebration also retracts its point. **Require confirmation** enables operator review when needed. **End team turn** finishes early without scoring an incomplete word.

Scores and the running deadline are saved in ignored `.cache/competition.json`; restarting does not reset the competition or stop its running timer. Use **Reset all scores and timers** for a clean match.

## Pip, recognition, and testing

Pip uses live LLM dialogue and OpenAI’s conversational voice. The tone is conversational and appropriate for middle schoolers; recent dialogue varies the brief praise. Letter comparison, time, and scores remain deterministic. The recognition VLM receives only fresh hand crops and its permitted alphabet—never the target word or expected letter. The separate coach may receive the required letter after a mismatch, and gives reference practice tips from the ASL University alphabet chart, rather than inventing a diagnosis. Natural signing variants exist; override a model misreading. Use **Pause spoken feedback** to suspend guidance while intervening. Edit `character_prompt.txt` to adjust its style. Without an API key, or with `--no-character`, the app uses text and sound effects rather than obsolete scripted speech.

The Wireless preset uses OpenAI vision; `--recognizer local` selects the existing local classifier. Neither has established participant accuracy. OpenAI errors pause reading; camera loss is not treated as a wrong sign. Speech uses temporary WAV uploads required by Reachy’s sound API, deleted locally after playback. Keys, clips, models, and scores are excluded from Git.

Before students arrive, test all ten letters on the physical camera. Check a wrong first letter stays at zero progress, correcting it advances one slot, a whole word adds exactly one point, the next word keeps the same timer, and a second team starts at 5:00. Check undo, camera loss, and restart recovery. Logs are in `recognition.log`.

Checks: `.venv_asl/bin/python -m unittest discover -s tests -v` and `node --check web/ui.js`.

Changes are on `feature/magic-student-auto-recognition`. `checkpoint-before-team-rounds` preserves the previous word/retry mode. Stop the app and ensure Git is clean before switching versions. API keys and saved competition data are not part of Git rollback.
