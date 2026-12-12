# HRI_final_project

Reachy Mini ASL activity: participants learn the signs, then show them directly to the robot. The operator accepts each detected letter or enters a correction. No card-arrangement step is required.

**Letter pairs:** EL · MS · RH · OA · IT

**Words:** HATERS, HEATS, MOTHER, HAMLET, MASTER, ALERTS, EARTHS, MORTAL, TRIALS, HOTELS.

## 1. Setup once

Get the repository files, including `sounds/`, then run from the repository root:

```sh
cd reachy_asl_wizard
python3.12 -m venv .venv312
.venv312/bin/python -m pip install -r requirements-robot.txt
python3.12 -m venv .venv_asl
.venv_asl/bin/python -m pip install -r requirements-recognition.txt
.venv312/bin/python prepare_models.py
```

Keep both environments separate because robot/media and recognition dependencies differ. Model downloads need internet; inference runs locally. Wait for **Model assets ready**. Keep all application files together.

## 2. Connect the physical Wireless Reachy

Power on Reachy, start its normal daemon in Reachy Mini Control, and connect the Mac and robot to the same Wi-Fi. Use the physical robot, not Simulation.

Edit [`deploy-wireless.json`](reachy_asl_wizard/deploy-wireless.json): replace `REPLACE_WITH_REACHY_IP_OR_HOSTNAME` with the robot's actual address. Keep the other settings unchanged.

From the application folder:

```sh
.venv312/bin/python app.py --settings deploy-wireless.json --check
```

The check must report a running daemon with both simulation flags false. It does not move the robot. Once it passes, launch:

```sh
.venv312/bin/python app.py --settings deploy-wireless.json
```

Open [localhost:8765](http://localhost:8765/). Leave Terminal running; **Ctrl+C** stops the app. Confirm **Physical Reachy** and **Camera: reachy**, then wait for camera readiness and a fresh positioning preview. First startup may take several minutes for model/voice preparation.

## 3. Operator flow and teammate test

Keep the operator screen away from participants—it shows the answer.

1. **Position:** show a hand to Reachy's camera, away from the Mac webcam. Verify the live preview follows it with acceptable delay.
2. **Start:** choose **HEATS** and press **Start round**. Check Reachy's speaker and head/antenna response.
3. **Confirm/correct:** show H, E, A, T, S one at a time. Use **Accept & next letter** for a correct proposal, or enter the actual signed letter and press **Save letter & next**. Proposals are not recorded until confirmed.
4. **Next:** lower the hand briefly between letters. Reading resumes automatically. Use **Undo last letter** to correct a saved entry; **Pause/Resume reading** controls intervention.
5. **Cast:** after all five letters are recorded, give the wand cue and press **Cast spell**. Correct words produce success/review. A first incorrect attempt gets a spoken count of differing letter positions (without revealing which letters) and one whole-word retry; a second error moves to review. Counts use operator-confirmed letters.
6. **Recovery test:** start another HEATS round, record HEATT, and cast. Confirm Reachy says one letter needs another try and offers a retry. Check **New round** resets the sequence and timer.

Record wrong proposals, approximate recognition delays, and manual corrections. Check all ten activity letters before a participant session. Record what was actually signed, even when it differs from the target word.

## 4. Troubleshooting

| Problem | Action |
|---|---|
| Connection fails | Check the actual robot IP, Wi-Fi, daemon, and port 8000; run `--check` again |
| Preview missing/frozen | Check `recognition.log` and robot media access; use **Reconnect camera** when offered |
| Wrong/no prediction | Enter the actual letter manually; do not accept an incorrect proposal |
| Robot audio fails | Check daemon media; restart with `--audio-output laptop` only if intentionally using laptop sound |
| Need a hardware-free rehearsal | Run `.venv312/bin/python app.py --robot manual --camera webcam`; this uses the Mac camera and Mac speakers, with no robot movement; it is not a physical-robot test |
| Port already busy | Stop the previous app with Ctrl+C, or add `--port 8766` and open that port |

**Current model:** [SigLIP alphabet image classifier](https://huggingface.co/prithivMLmods/Alphabet-Sign-Language-Detection), with hand cropping and operator confirmation. Edit activity settings in [`config.json`](reachy_asl_wizard/config.json). Physical robot camera/audio and participant recognition accuracy still require on-site verification. [Official Reachy troubleshooting](https://github.com/pollen-robotics/reachy_mini/blob/main/docs/source/troubleshooting.md).

## Assests
* `Spell Cards.ai` is an Adobe Illustrator file for the letter cards that were laser cut and glued for the game. This file was designed by our team from scratch. The images of sign language was [licensed from Adobe Stock](https://stock.adobe.com/images/hand-sign-language-alphabet-collection-vector-line-illustration/242658839). We used font [Antiquarian Scribe from Adobe Fonts](https://fonts.adobe.com/fonts/antiquarian-scribe).
* `Word Cards.ai` is an Adobe Illustrator file for the word cards that were laser cut as a backup, in case the UI failed. We used font [Antiquarian Scribe from Adobe Fonts](https://fonts.adobe.com/fonts/antiquarian-scribe).
* `Wands.3mf` is a printable 3mf file [downloaded from MakerWorld](https://makerworld.com/en/models/1943685-harry-potter-wand-easy-to-print?from=search) and modified slightly. We sanded and painted the wands after printing.
