"""Facilitator web panel for the Reachy Mini ASL wizard game."""

import argparse
import html
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

from game import Game
from recognition import RecognitionUnavailable, IsolatedCamera
from robot import Robot
from deployment import check_physical


BASE = Path(__file__).parent


def page(game, robot, source, notice="", adapter=None, feedback="", busy=False, automatic=True, release=False, pending=None):
    game.tick()
    word_options = "".join(
        f'<option value="{html.escape(w)}" {"selected" if w == game.word else ""}>{html.escape(w)}</option>'
        for w in game.config["word_bank"]
    )
    audio_label = "Reachy speaker" if getattr(robot, "audio_output", "laptop") == "robot" else "Mac speakers"
    positioning_target = "robot" if source == "reachy" else "selected camera"
    letter_pairs = " · ".join(game.config.get("letter_pairs", []))
    captured = "".join("● " for _ in game.letters) + "○ " * (len(game.word) - len(game.letters))
    # Observed letters are visible only to the facilitator; hide this panel from players.
    observed = html.escape("".join(game.letters) or "—")
    def button(label, action, enabled=True, extra=""):
        return f'<form method="post"><input type="hidden" name="action" value="{action}">{extra}<button {"" if enabled else "disabled"}>{label}</button></form>'
    active = game.state == 'show_letters'
    complete = len(game.letters) == len(game.word)
    controls = []
    if game.state == 'ready':
        controls.append(button('Start round', 'start', extra=f'<select name="word">{word_options}</select>'))
    if active:
        if pending:
            controls.append(button('Accept & next letter', 'accept_letter'))
        if not complete:
            controls.append(button('Save letter & next', 'letter', extra='<label>Actual letter <input name="letter" maxlength="1" pattern="[A-Za-z]" aria-label="Actual letter" placeholder="A–Z" required autocomplete="off"></label>'))
            if source != 'manual':
                controls.append(button('Pause reading' if automatic else 'Resume reading', 'toggle_auto'))
        if game.letters:
            controls.append(button('Undo last letter', 'undo'))
        if complete and not pending:
            controls.append(button('Cast spell (wand pointed)', 'submit'))
    if game.state == 'retry':
        controls.append(button('Try the spell again', 'retry'))
    if source != 'manual' and (not adapter or not adapter.ready or 'error' in adapter.status.lower()):
        controls.append(button('Reconnect camera', 'reconnect'))
    if game.state != 'ready':
        controls.append(button('New round', 'reset'))
    controls = ''.join(controls)
    next_step = (f'Letter {len(game.letters)+1} of {len(game.word)}' if active and not complete
                 else 'All letters confirmed — ready to cast' if active else game.state.replace('_', ' ').capitalize())
    warning = html.escape(notice or robot.error)
    prediction = html.escape(pending[0]) if pending else '—'
    prediction_detail = f'{"Tentative · " if pending[1] < .75 else ""}Model confidence {pending[1]:.0%} · awaiting your confirmation' if pending else 'Waiting for a sign' 
    camera_status = html.escape(adapter.status if adapter else "Manual entry: camera recognition is off.")
    return f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Reachy Wizard — facilitator</title>
<style>body{{font:18px system-ui;max-width:850px;margin:2rem auto;padding:0 1rem;background:#19132c;color:#fff}}h1{{color:#e5c3ff}}.card{{background:#302348;border-radius:16px;padding:1.3rem;margin:1rem 0}}.controls{{display:flex;flex-wrap:wrap;gap:.55rem}}form{{display:inline-flex;gap:.3rem}}button,select,input{{font:inherit;padding:.5rem;border-radius:8px}}button{{background:#d6b0ff;border:0;cursor:pointer}}button:disabled{{opacity:.4;cursor:default}}.alert{{color:#ffd18c}}small{{color:#c6b8d5}}</style>
<aside class="card" id="positioning"><h2>Participant positioning</h2><p><strong>{html.escape(getattr(robot, 'deployment_label', 'Rehearsal mode'))}</strong> · Camera: {html.escape(source)} · Audio: {audio_label}</p>
<div style="position:relative;max-width:640px"><img id="live-camera" alt="Connecting to camera" style="width:100%;display:block;border-radius:12px"><div style="position:absolute;inset:12% 20%;border:2px dashed #d6b0ff;pointer-events:none"></div></div><p id="preview-state" role="status">Connecting to live view…</p><p>Ask the participant to face the {positioning_target} and keep their signing hand fully visible. Keep one signing hand in view.</p></aside>
<main><h1>Reachy Mini: Cursed Wizard</h1><p><strong>Facilitator screen only.</strong> Keep the answer and observed letters away from students.</p>
<div class="card"><p>State: <strong>{html.escape(game.state.replace("_", " "))}</strong> · Time left: <strong>{game.remaining()//60}:{game.remaining()%60:02}</strong> · Retry used: {"yes" if game.retry_used else "no"}</p><p>Letter pairs: <strong>{html.escape(letter_pairs)}</strong></p><p>Spell: <strong>{html.escape(game.word)}</strong> · Progress: {captured} · Observed: {observed}</p><p>{html.escape(game.message)}</p><p class="alert">{warning}</p></div>
<div class="card"><h2>{html.escape(next_step)}</h2>
<div style="text-align:center;background:#171024;border:3px solid #d6b0ff;border-radius:16px;padding:16px" aria-live="polite"><div>PROPOSED LETTER · CONFIRM OR CORRECT</div><div style="font-size:110px;font-weight:800;line-height:1.2">{prediction}</div><div>{prediction_detail}</div></div>
<p role="status" aria-live="polite"><strong>{"Lower your hand before the next letter" if release else camera_status if busy else camera_status}</strong></p>
<p><strong>{html.escape(feedback or "Start a round to begin automatic reading.")}</strong></p>
<p>Reading: <strong>{"Automatic" if automatic else "Paused"}</strong>. Participants show the learned signs directly, one letter at a time. Accept the proposed letter or enter the actual letter. After saving, ask the participant to lower their hand briefly before the next sign.</p></div>
<div class="card controls">{controls}</div><p><small>When all letters are confirmed, ask for the wand cue and press Cast spell. Use Undo to correct the last saved letter.</small></p></main><script>
const camera=document.getElementById('live-camera');
const previewState=document.getElementById('preview-state');
let previewStopped=false;
async function refreshPreview(){{
 try{{const response=await fetch('/preview.jpg?t='+Date.now(),{{cache:'no-store'}});
 if(!response.ok)throw new Error('unavailable');
 const blob=await response.blob();const next=URL.createObjectURL(blob);const old=camera.dataset.url;
 camera.src=next;camera.dataset.url=next;if(old)URL.revokeObjectURL(old);
 previewState.textContent='Live camera · '+new Date().toLocaleTimeString();camera.style.opacity=1;
 }}catch(error){{previewState.textContent='Live view unavailable — check camera connection before positioning participants.';camera.style.opacity=.3;}}
 if(!previewStopped)setTimeout(refreshPreview,250);
}}
refreshPreview();
window.addEventListener('pagehide',()=>{{previewStopped=true;}});
let refreshing=false;
setInterval(async()=>{{
 if(refreshing)return;refreshing=true;
 try{{
 if(document.activeElement.matches('input,select'))return;
 const response=await fetch('/');const doc=new DOMParser().parseFromString(await response.text(),'text/html');
 document.querySelector('main').replaceWith(doc.querySelector('main'));
 }}catch(error){{}}finally{{refreshing=false;}}
}},500);
</script></html>'''


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--robot", choices=["physical", "sim", "control", "manual"], default="manual")
    parser.add_argument("--camera", choices=["manual", "webcam", "reachy"], default="manual")
    parser.add_argument("--camera-index", type=int, default=0)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--daemon-port", type=int, default=8000)
    parser.add_argument("--no-media", action="store_true", help="Connect to a simulator started with --no-media (motion check only)")
    parser.add_argument('--settings', type=Path, help='Deployment JSON preset')
    parser.add_argument('--robot-host', default='127.0.0.1')
    parser.add_argument('--connection-mode', choices=['localhost_only','network'], default='localhost_only')
    parser.add_argument('--audio-output', choices=['robot','laptop'], default='laptop')
    parser.add_argument('--check', action='store_true', help='Check physical daemon status without moving or opening media')
    preliminary, _ = parser.parse_known_args()
    if preliminary.settings:
        settings = json.loads(preliminary.settings.read_text())
        allowed = {'robot','camera','robot_host','connection_mode','daemon_port','audio_output'}
        if set(settings)-allowed: parser.error('Unknown deployment settings')
        parser.set_defaults(**settings)
    args = parser.parse_args()
    if 'REPLACE_' in args.robot_host:
        parser.error('Edit robot_host in your deployment JSON with the physical Reachy hostname or IP.')
    if args.robot == 'physical' or args.check:
        try: status = check_physical(args.robot_host, args.daemon_port)
        except Exception as exc: parser.error(str(exc))
        if args.check:
            print(json.dumps(status, indent=2)); return
        if args.no_media: parser.error('Physical deployment needs camera media; remove --no-media.')
        if args.camera != 'reachy': parser.error('Physical deployment requires --camera reachy; use a rehearsal mode for webcam tests.')
    if args.robot == 'manual' and args.audio_output != 'laptop':
        parser.error('Manual rehearsal uses laptop audio; choose physical mode for the robot speaker.')
    config = json.loads((BASE / "config.json").read_text())
    try:
        robot = Robot(enabled=args.robot != "manual", config=config, daemon_port=args.daemon_port, no_media=args.no_media, transport="rest" if args.robot in ("control", "physical") else "sdk", host=args.robot_host, connection_mode=args.connection_mode, audio_output=args.audio_output)
    except Exception as exc:
        raise SystemExit(
            f"Could not connect to Reachy at {args.robot_host}:{args.daemon_port}: {exc}. "
            "Check that the selected robot daemon is running, "
            "or use --robot manual for a panel-only rehearsal."
        ) from exc
    robot.deployment_label = (f'Physical Reachy · {args.robot_host}' if args.robot == 'physical' else 'Rehearsal mode')
    game = Game(config)
    lock = threading.RLock()
    adapter = None
    camera_error = ""
    feedback = ""
    busy = False
    revision = 0
    automatic = args.camera != 'manual'
    release = False
    pending = None
    stopped = threading.Event()
    if args.camera != "manual":
        try:
            adapter = IsolatedCamera(args.camera, args.camera_index, args.daemon_port, config["confidence_threshold"], host=args.robot_host, connection_mode=args.connection_mode)
        except RecognitionUnavailable as exc:
            camera_error = f"Camera unavailable: {exc}. Enter letters manually."

    def begin_capture():
        nonlocal busy, feedback
        busy = True
        token = revision
        current = adapter
        feedback = 'Reading sign…'
        def capture():
            nonlocal busy, feedback, release, automatic, pending
            try:
                letter, confidence = current.capture_letter(config['hold_seconds'])
                with lock:
                    if token != revision:
                        pass  # Operator changes take precedence over in-flight recognition.
                    elif letter:
                        pending = (letter, confidence)
                        feedback = f'Recognized {letter}. Accept it, or type the actual letter below.' 
                    else:
                        feedback = 'No reliable letter yet — still looking. You can enter the actual letter below.'
            except Exception as exc:
                with lock:
                        feedback = f'Camera error: {exc}. Reconnect or enter the letter manually.'
                        automatic = False
            finally:
                with lock: busy = False
        threading.Thread(target=capture, daemon=True).start()

    def automatic_loop():
        nonlocal busy, release, feedback, automatic
        import time
        while not stopped.wait(0.2):
            with lock:
                if pending or not automatic or busy or not adapter or not adapter.ready or game.state != 'show_letters': continue
                if len(game.letters) >= len(game.word): continue
                if not release:
                    begin_capture()
                    continue
                busy = True
                current, token = adapter, revision
            try:
                lowered = current.wait_release()
                with lock:
                    if token == revision and lowered: release = False
            except Exception as exc:
                with lock:
                    automatic = False
                    feedback = f'Camera error: {exc}. Reconnect or use manual entry.'
            finally:
                with lock: busy = False

    threading.Thread(target=automatic_loop, daemon=True).start()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path.startswith('/preview.jpg'):
                import time
                current = adapter
                if not current or not current.preview or time.monotonic()-current.preview_time > 3:
                    self.send_error(503, 'No fresh camera frame'); return
                data = current.preview
                self.send_response(200)
                self.send_header('Content-Type', 'image/jpeg')
                self.send_header('Cache-Control', 'no-store')
                self.send_header('Content-Length', str(len(data)))
                self.end_headers(); self.wfile.write(data); return
            with lock:
                if game.tick(): robot.perform(game.effect, game.word, game.error_count)
                body = page(game, robot, args.camera if adapter else "manual", camera_error, adapter, feedback, busy, automatic, release, pending).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            nonlocal adapter, feedback, busy, revision, automatic, release, pending
            fields = parse_qs(self.rfile.read(int(self.headers.get("Content-Length", "0"))).decode())
            action = fields.get("action", [""])[0]
            notice = ""
            with lock:
                try:
                    if game.tick(): robot.perform(game.effect, game.word, game.error_count)
                    if action != "capture": revision += 1
                    if action == "start": game.start(fields.get("word", [""])[0])
                    elif action == 'accept_letter':
                        if not pending: raise ValueError('No prediction to confirm')
                        game.letter(pending[0])
                        feedback = f'Confirmed {pending[0]} and added to Observed. Lower the hand before the next letter.'
                        pending = None
                        release = True
                        automatic = True
                    elif action == 'reject_letter':
                        if not pending: raise ValueError('No prediction to correct')
                        pending = None
                        automatic = False
                        feedback = 'Prediction rejected. Enter the letter the student actually signed, then Resume automatic reading.'
                    elif action == 'letter':
                        game.letter(fields.get('letter', [''])[0])
                        pending = None
                        release = True
                        automatic = args.camera != 'manual'
                    elif action == 'toggle_auto':
                        automatic = not automatic
                        feedback = 'Automatic reading resumed.' if automatic else 'Automatic reading paused. You can correct letters now.'
                    elif action == "reconnect":
                        if adapter: adapter.close()
                        adapter = IsolatedCamera(args.camera, args.camera_index, args.daemon_port, config["confidence_threshold"], host=args.robot_host, connection_mode=args.connection_mode)
                    elif action == "capture":
                        if adapter is None: raise ValueError("Camera unavailable; enter a letter manually")
                        if busy: raise ValueError('A capture is already running')
                        if game.state != 'show_letters' or len(game.letters) >= len(game.word):
                            raise ValueError('Start a round with an empty letter slot before reading')
                        begin_capture()
                    elif action == 'replace':
                        if game.state != 'show_letters' or not game.letters: raise ValueError('No letter to replace')
                        old = game.letters.pop()
                        try: game.letter(fields.get('letter', [''])[0])
                        except Exception:
                            game.letters.append(old)
                            raise
                        feedback = f'Operator corrected the last letter to {game.letters[-1]}.'
                    elif action == "undo": game.undo()
                    elif action == "uncertain_letter": game.uncertain_letter()
                    elif action == "submit":
                        if pending: raise ValueError('Accept or correct the pending letter before submitting')
                        if len(game.letters) != len(game.word): raise ValueError('Confirm all letters before casting')
                        game.submit()
                        robot.perform(game.effect, game.word, game.error_count)
                        game.result('auto')
                    elif action in ("auto", "correct", "incorrect", "uncertain"): game.result(action)
                    elif action == "retry": game.retry()
                    elif action == "reset": game.reset()
                    else: raise ValueError("Unknown control")
                    if action in ('replace', 'undo', 'uncertain_letter'): automatic = False
                    if action == 'undo':
                        pending = None
                        release = True
                        automatic = args.camera != 'manual'
                    if action in ('start', 'retry', 'reset'):
                        release = False
                        pending = None
                        automatic = args.camera != 'manual'
                    if action == 'letter': feedback = f'Saved {game.letters[-1]}. Lower the hand briefly; the next letter starts automatically.'
                    if action in ('letter', 'accept_letter') and len(game.letters) == len(game.word):
                        feedback = 'All letters confirmed. Point the wand, then Cast spell.'
                    elif action == 'undo': feedback = 'Last letter removed. Read again or enter it manually.'
                    elif action in ('start', 'reset', 'retry'): feedback = 'Automatic reading starts when the camera is ready. Show your right-hand sign to the camera.'
                    elif action in ('correct', 'incorrect', 'uncertain'): feedback = f'Operator overrode the whole-word result: {action}.'
                    if action in ('start', 'letter', 'accept_letter', 'replace', 'undo', 'uncertain_letter', 'submit', 'auto', 'correct', 'incorrect', 'uncertain', 'retry', 'reset'):
                        robot.perform(game.effect, game.word, game.error_count)
                except Exception as exc:
                    notice = str(exc)
                body = page(game, robot, args.camera if adapter else "manual", notice or camera_error, adapter, feedback, busy, automatic, release, pending).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    print(f"Facilitator panel: http://localhost:{args.port}  |  robot={args.robot}, camera={args.camera}")
    try:
        ThreadingHTTPServer(("127.0.0.1", args.port), Handler).serve_forever()
    finally:
        stopped.set()
        if adapter: adapter.close()
        robot.close()


if __name__ == "__main__":
    main()
