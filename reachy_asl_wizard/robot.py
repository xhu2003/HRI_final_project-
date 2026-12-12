"""Reachy Mini presentation layer; the game also runs without a daemon."""

import math
import queue
import shutil
import subprocess
import threading
import time
import json
import hashlib
import wave
import random
from pathlib import Path
from urllib.request import Request, urlopen


def make_sounds(folder):
    folder.mkdir(exist_ok=True)
    patterns = {
        "cast": [(660, 0.10), (880, 0.10), (1100, 0.15)],
        "success": [(523, 0.12), (659, 0.12), (784, 0.12), (1046, 0.24)],
        "hint": [(440, 0.16), (392, 0.22)],
        "uncertain": [(523, 0.12), (523, 0.12)],
        "timeout": [(392, 0.18), (330, 0.24)],
        "ack": [(740, 0.055), (988, 0.07)],
        "listening": [(659,0.045),(784,0.065)],
        "letter_retry": [(392,0.06),(440,0.08)],
    }
    for name, notes in patterns.items():
        path = folder / f"{name}.wav"
        if path.exists():
            continue
        samples = bytearray()
        rate = 22050
        for frequency, duration in notes:
            count = int(rate * duration)
            for i in range(count):
                envelope = min(1.0, i / 300, (count - i) / 500)
                value = int((0.055 if name=="listening" else 0.22) * envelope * math.sin(2 * math.pi * frequency * i / rate) * 32767)
                samples.extend(value.to_bytes(2, "little", signed=True))
        with wave.open(str(path), "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(rate)
            wav.writeframes(samples)


class Robot:
    def __init__(self, enabled=False, config=None, daemon_port=8000, no_media=False, transport="sdk", host="127.0.0.1", connection_mode="localhost_only", audio_output="laptop"):
        self.enabled = enabled
        self.no_media = no_media
        self.transport = transport
        self.daemon_url = f"http://{host}:{daemon_port}"
        self.audio_output = audio_output
        self.uploaded_sounds = set()
        self.mini = None
        self.events = queue.Queue()
        self.error = ""
        self.closed = threading.Event()
        self.idle_enabled = False
        self.idle_failed = False
        self.idle_since = 0.
        self.next_idle_step = 0.
        self.idle_retry_at = 0.
        # The idle antenna sway runs on its own thread so it continues during
        # speech; gestures take this lock so the two never send competing targets.
        self.motion_lock = threading.Lock()
        self.gesturing = False
        # End session cuts speech, sounds and gestures mid-way: `cut` wakes any
        # playback wait, and events fetched before the newest token are dropped.
        self.cut = threading.Event()
        self.interrupt_token = 0
        self.player = None
        self.sound_dir = Path(__file__).parent / "sounds"
        make_sounds(self.sound_dir)
        self.dialogue = {}
        voice_config = (config or {}).get("voice", {})
        self.voice_engine = voice_config.get("engine", "macos")
        self.voice_name = voice_config.get("name", "Samantha")
        self.voice_rate = int(voice_config.get("rate", 165))
        self.voice_speed = float(voice_config.get("speed", 1.0))
        if config:
            for word, lines in config["word_bank"].items():
                for cue in ("intro", "success", "hint"):
                    self.dialogue[f"{cue}:{word}"] = lines[cue]
                self.dialogue[f"timeout:{word}"] = f"The spell was {word}. Let's review the letters together."
                self.dialogue[f"finish:{word}"] = f"The spell was {word}. Let's review the letters together."
        if config:
            numbers = {1:'One',2:'Two',3:'Three',4:'Four',5:'Five',6:'Six',7:'Seven',8:'Eight'}
            for count in range(1, max(map(len, config['word_bank'])) + 1):
                phrase = 'One letter needs' if count == 1 else f"{numbers.get(count, str(count))} letters need"
                self.dialogue[f'hint_count:{count}'] = f"{phrase} another try. Let's try the whole spell again."
        self.dialogue.update({
            "uncertain": "I missed that one. Could you show it to me again? This doesn't count as a try.",
            "uncertain_letter": "Oops, I missed that handshape. Could you show me the same letter again?",
            "retry": "Ready? Let's try the whole spell again, one handshape at a time.",
        })
        from personality import load_pack
        self.personality_pack = load_pack()
        self.personality_choices = {}
        for cue, lines in self.personality_pack.items():
            for index, line in enumerate(lines):
                self.dialogue[f'persona_{cue}_{index}'] = line
        self._prepare_dialogue()
        if enabled and transport == "rest":
            # Reachy Mini Control owns its camera and signaling stream. REST
            # movement avoids an SDK media session that would release them.
            with urlopen(f"{self.daemon_url}/api/daemon/status", timeout=5) as response:
                json.load(response)
            self.wake()
            self.thread = threading.Thread(target=self._worker, daemon=True)
            self.thread.start()
            threading.Thread(target=self._idle_loop, daemon=True).start()
        elif enabled:
            from reachy_mini import ReachyMini

            self.mini = ReachyMini(media_backend="no_media" if no_media else "default", port=daemon_port, host=host, connection_mode=connection_mode)
            self.mini.__enter__()
            self.wake()
            self.thread = threading.Thread(target=self._worker, daemon=True)
            self.thread.start()
            threading.Thread(target=self._idle_loop, daemon=True).start()
        elif audio_output == 'laptop':
            self.thread = threading.Thread(target=self._worker, daemon=True)
            self.thread.start()

    def close(self):
        self.set_idle(False)
        self.closed.set()
        if self.mini is not None:
            self.mini.__exit__(None, None, None)

    def _prepare_dialogue(self):
        if self.voice_engine in ('openai','silent'):
            return  # Character speech is composed and synthesized at runtime.
        manifest_path = self.sound_dir / ".speech_manifest.json"
        try:
            manifest = json.loads(manifest_path.read_text())
        except (OSError, ValueError):
            manifest = {}
        signatures = {
            cue.replace(":", "_"): hashlib.sha256(
                f"{self.voice_engine}|{self.voice_name}|{self.voice_rate}|{self.voice_speed}|{line}".encode()
            ).hexdigest()
            for cue, line in self.dialogue.items()
        }
        stale = [stem for stem, signature in signatures.items() if manifest.get(stem) != signature or not (self.sound_dir / f"voice_{stem}.wav").exists()]
        if not stale:
            return
        kokoro = None
        sf = None
        if self.voice_engine == "kokoro":
            try:
                import soundfile as sf
                from kokoro_onnx import Kokoro
                model_dir = Path(__file__).parent / ".models"
                import onnxruntime as ort
                options = ort.SessionOptions()
                options.intra_op_num_threads = 2
                options.inter_op_num_threads = 1
                session = ort.InferenceSession(str(model_dir / "kokoro-v1.0.int8.onnx"), options, providers=['CPUExecutionProvider'])
                kokoro = Kokoro.from_session(session, str(model_dir / "voices-v1.0.bin"))
            except Exception as exc:
                self.error = f"Neural voice unavailable: {exc}"
                return
        elif self.voice_engine == "macos":
            if not (shutil.which("say") and shutil.which("afconvert")):
                self.error = "Mac speech tools are unavailable."
                return
        else:
            self.error = f"Unknown voice engine: {self.voice_engine}"
            return
        prepared = {signature: self.sound_dir / f"voice_{stem}.wav"
                    for stem, signature in manifest.items()
                    if (self.sound_dir / f"voice_{stem}.wav").exists()}
        for cue, line in self.dialogue.items():
            stem = cue.replace(":", "_")
            if stem not in stale:
                continue
            wav = self.sound_dir / f"voice_{stem}.wav"
            new_wav = self.sound_dir / f"voice_{stem}.new.wav"
            aiff = self.sound_dir / f"voice_{stem}.aiff"
            try:
                existing = prepared.get(signatures[stem])
                if existing is not None:
                    shutil.copyfile(existing, new_wav)
                elif kokoro is not None:
                    print(f"Preparing speech: {stem}", flush=True)
                    audio, sample_rate = kokoro.create(line, voice=self.voice_name, speed=self.voice_speed, lang="en-us")
                    sf.write(str(new_wav), audio, sample_rate, subtype="PCM_16")
                else:
                    subprocess.run(["say", "-v", self.voice_name, "-r", str(self.voice_rate), "-o", str(aiff), line], check=True, capture_output=True)
                    subprocess.run(["afconvert", "-f", "WAVE", "-d", "LEI16", str(aiff), str(new_wav)], check=True, capture_output=True)
                new_wav.replace(wav)
                manifest[stem] = signatures[stem]
                prepared[signatures[stem]] = wav
                manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
            except Exception as exc:
                self.error = f"Speech clip {stem} could not be prepared: {exc}"
            finally:
                aiff.unlink(missing_ok=True)
                new_wav.unlink(missing_ok=True)
        if kokoro is not None:
            kokoro.voices.close()
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")

    def perform(self, name, word=None, error_count=0):
        if (self.enabled or self.audio_output == "laptop") and name not in ("none", "idle"):
            self.events.put((name, word, error_count))

    def speak(self, path, gesture, valid, on_start=lambda:None):
        if not self.closed.is_set():
            self.events.put({'path':path,'gesture':gesture,'valid':valid,'on_start':on_start})

    def interrupt(self):
        """Stop speech, sounds and gestures immediately and return to neutral."""
        self.interrupt_token += 1
        self.cut.set()
        while True:
            try: event = self.events.get_nowait()
            except queue.Empty: break
            if isinstance(event, dict) and event.get('path'):
                event['path'].unlink(missing_ok=True)
            self.events.task_done()
        player = self.player
        if player is not None and player.poll() is None:
            player.kill()
        if self.enabled and self.transport == 'rest' and self.audio_output == 'robot':
            def stop_robot_sound():
                try:
                    request = Request(f'{self.daemon_url}/api/media/stop_sound', data=b'', method='POST')
                    with urlopen(request, timeout=3): pass
                except Exception:
                    pass
            threading.Thread(target=stop_robot_sound, daemon=True).start()
        if getattr(self, 'thread', None) is not None:
            self.events.put(('reset_pose', None, 0))

    def set_idle(self, enabled):
        """Turn the idle antenna sway on or off (hardware modes only)."""
        enabled = bool(enabled and self.enabled and not self.closed.is_set())
        if enabled and not self.idle_enabled:
            self.idle_since = time.monotonic()
            self.next_idle_step = self.idle_since + .6
        self.idle_enabled = enabled

    @property
    def is_busy(self):
        # Speech and gestures block fresh captures; the antenna sway does not.
        return self.events.unfinished_tasks > 0 or self.gesturing

    def _move(self, yaw=0., pitch=0., roll=0., z=0., antennas=(0., 0.), body=0., duration=.55,
              method='minjerk', timeout=5):
        """Send one head/antenna/body target. Angles in degrees, z in millimetres."""
        if self.transport == 'rest':
            payload = json.dumps({
                'head_pose': {'x': 0., 'y': 0., 'z': z/1000, 'roll': math.radians(roll),
                              'pitch': math.radians(pitch), 'yaw': math.radians(yaw)},
                'antennas': list(antennas), 'body_yaw': math.radians(body),
                'duration': duration, 'interpolation': method}).encode()
            request = Request(f'{self.daemon_url}/api/move/goto', data=payload,
                              headers={'Content-Type': 'application/json'}, method='POST')
            with urlopen(request, timeout=timeout): pass
        else:
            from reachy_mini.utils import create_head_pose
            self.mini.goto_target(head=create_head_pose(z=z, roll=roll, pitch=pitch, yaw=yaw, mm=True),
                                  antennas=list(antennas), body_yaw=math.radians(body),
                                  duration=duration, method=method)

    def wake(self):
        """Raise the head to neutral; after a reboot Reachy rests head-down and the camera sees nothing."""
        try:
            with self.motion_lock:
                self._move(duration=2.)
                if self.transport == 'rest':
                    time.sleep(2.1)
        except Exception as exc:
            self.error = f'Could not raise Reachy\'s head: {exc}'

    def _idle_loop(self):
        while not self.closed.wait(.1):
            self._idle_step()

    def _idle_step(self):
        """Slow antenna sway while no gesture runs; idle never moves the head."""
        now = time.monotonic()
        if (not self.idle_enabled or not self.enabled or self.closed.is_set() or self.gesturing
            or now < self.next_idle_step or now < self.idle_retry_at):
            return
        if not self.motion_lock.acquire(blocking=False):
            return
        try:
            if self.gesturing or not self.idle_enabled: return
            # One slow eight-second sway, mirrored like a gentle ear wiggle.
            sway = .3*math.sin((now-self.idle_since) * 2*math.pi/8)
            # Small steps five times a second keep the direct targets smooth.
            self.next_idle_step = now+.2
            self._move_antennas((sway, -sway))
            self.idle_failed = False
        except Exception:
            # Optional ambience must not flood a failed connection or halt play.
            self.idle_failed = True
            self.idle_retry_at = time.monotonic()+10
        finally:
            self.motion_lock.release()

    def _move_antennas(self, antennas):
        """Set only the antenna targets; the head target is never touched.

        A goto always starts from the head's measured pose, so frequent idle
        gotos (even antenna-only ones) let gravity drag the head down and
        sideways. set_target changes the antennas alone, and the daemon ignores
        it while a gesture trajectory is running."""
        if self.transport == 'rest':
            payload = json.dumps({'target_antennas': list(antennas)}).encode()
            request = Request(f'{self.daemon_url}/api/move/set_target', data=payload,
                              headers={'Content-Type': 'application/json'}, method='POST')
            with urlopen(request, timeout=1): pass
        else:
            self.mini.set_target(antennas=list(antennas))

    def _worker(self):
        def play(path):
            if path is None or not path.exists():
                return
            if self.transport == 'rest' and self.audio_output == 'robot':
                key = hashlib.sha256(path.read_bytes()).hexdigest()[:12] + '_' + path.name
                if key not in self.uploaded_sounds:
                    boundary = 'reachy_wizard_audio'
                    data = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{key}"\r\nContent-Type: audio/wav\r\n\r\n'.encode()
                            + path.read_bytes() + f'\r\n--{boundary}--\r\n'.encode())
                    request = Request(f'{self.daemon_url}/api/media/sounds/upload', data=data,
                        headers={'Content-Type': f'multipart/form-data; boundary={boundary}'}, method='POST')
                    with urlopen(request, timeout=15): pass
                    self.uploaded_sounds.add(key)
                request = Request(f'{self.daemon_url}/api/media/play_sound',
                    data=json.dumps({'file': key}).encode(), headers={'Content-Type':'application/json'}, method='POST')
                with urlopen(request, timeout=10): pass
                with wave.open(str(path)) as audio:
                    self.cut.wait(audio.getnframes()/audio.getframerate())
            elif self.audio_output == "laptop" or self.no_media or self.transport == "rest":
                if shutil.which("afplay"):
                    try:
                        self.player = subprocess.Popen(["afplay", str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                        if self.player.wait() and not self.cut.is_set():
                            self.error = "Laptop sound could not play; robot movement can continue."
                    except OSError:
                        self.error = "Laptop sound could not play; robot movement can continue."
                else:
                    self.error = "Laptop audio player is unavailable. Run this rehearsal on the prepared Mac."
            else:
                self.mini.media.play_sound(str(path))

        cue_files={'ack':'magic_letter.wav','cast':'magic_wand.wav','intro_sound':'magic_intro.wav'}

        def g(yaw=0, pitch=0, roll=0, z=0, ant=(0, 0), body=0, t=.55):
            return dict(yaw=yaw, pitch=pitch, roll=roll, z=z, antennas=ant, body=body, duration=t)
        rest = g(t=.6)
        # Degrees, millimetres and antenna radians. Only gestures move the head;
        # between them the antennas sway slowly.
        gestures = {
            "curious": [g(yaw=14, roll=16, pitch=4, ant=(.8, -.1), t=.6), rest],
            "attentive": [g(pitch=8, z=8, ant=(.7, -.7), t=.5), rest],
            "welcome": [g(yaw=-25, roll=-10, pitch=6, body=-20, ant=(1.0, -.3), t=.7),
                        g(yaw=25, roll=10, pitch=6, body=20, ant=(.3, -1.0), t=.8),
                        g(pitch=12, z=10, ant=(1.1, -1.1), t=.45), rest],
            # Correct letter: a clear double nod. Confirmed incorrect: a head shake.
            "ack": [g(pitch=-14, ant=(.7, -.7), t=.28), g(pitch=6, ant=(.9, -.9), t=.28),
                    g(pitch=-12, ant=(.7, -.7), t=.26), g(t=.35)],
            "letter_retry": [g(yaw=-18, ant=(-.4, -.4), t=.3), g(yaw=18, ant=(-.4, -.4), t=.36),
                             g(yaw=-14, ant=(-.4, -.4), t=.34), g(yaw=10, ant=(-.3, -.3), t=.3), g(t=.4)],
            "intro": [g(pitch=12, z=10, ant=(1.1, -1.1), t=.6),
                      g(yaw=-12, roll=-8, pitch=8, ant=(.9, -.5)), g(t=.8)],
            "cast": [g(yaw=-22, pitch=12, roll=-12, body=-25, ant=(1.2, -.4), t=.6),
                     g(yaw=22, pitch=16, roll=12, body=25, ant=(.4, -1.2), t=.7),
                     g(pitch=18, z=10, ant=(1.2, -1.2), t=.5),
                     g(yaw=-14, pitch=8, roll=-10, body=-12, ant=(1.0, -.6), t=.5),
                     g(yaw=14, pitch=8, roll=10, body=12, ant=(.6, -1.0), t=.5),
                     g(pitch=14, z=8, ant=(1.2, -1.2), t=.45), g(t=.7)],
            "success": [g(yaw=-25, pitch=15, roll=-12, body=-25, ant=(1.2, -1.2), t=.55),
                        g(yaw=25, pitch=15, roll=12, body=25, ant=(-1.2, 1.2), t=.65),
                        g(pitch=18, z=10, ant=(1.2, -1.2), t=.4), g(z=-4, t=.3), g(t=.5)],
            "hint": [g(yaw=-15, pitch=-10, roll=-12, ant=(-.6, -.6), t=.6),
                     g(roll=8, pitch=-4, ant=(-.3, -.3), t=.5), rest],
            "uncertain": [g(yaw=14, roll=16, ant=(.6, -.1), t=.6), g(t=.7)],
            "retry": [g(pitch=10, z=6, ant=(.8, -.8), t=.5), rest],
            "timeout": [g(pitch=-18, z=-10, ant=(-1.0, -1.0), t=.9),
                        g(yaw=-10, pitch=-16, z=-8, ant=(-1.0, -1.0), t=.6),
                        g(yaw=10, pitch=-16, z=-8, ant=(-1.0, -1.0), t=.6), g(t=.9)],
        }
        gestures["finish"] = gestures["timeout"]
        while not self.closed.is_set():
            token = self.interrupt_token
            try: event = self.events.get(timeout=.2)
            except queue.Empty:
                self._idle_step()
                continue
            sound_thread=None
            sound_errors=[]
            try:
                if isinstance(event, tuple) and event[0] == 'reset_pose':
                    self.cut.clear()
                    if self.enabled:
                        with self.motion_lock:
                            self._move(duration=.8)
                        self.idle_since = time.monotonic()
                        self.next_idle_step = self.idle_since + .3
                    continue
                if token != self.interrupt_token:
                    continue  # Fetched just before End session; never start it.
                if isinstance(event, dict):
                    if not event['valid'](): continue
                    event['on_start']()
                    name, word = event['gesture'], None
                    if name in ('success','cast','timeout'): play(self.sound_dir / f'{name}.wav')
                    play(event['path'])
                    if not event['valid'](): continue
                else:
                    name, word, error_count = event
                    special_sound = self.sound_dir / f"{name}_{word}.wav"
                    sound = special_sound if name == "success" and special_sound.exists() else self.sound_dir / f"{name}.wav"
                    if name in cue_files:sound=self.sound_dir/cue_files[name]
                    if name=='cast':
                        def celebrate_audio():
                            try:play(sound)
                            except Exception as exc:sound_errors.append(exc)
                        sound_thread=threading.Thread(target=celebrate_audio,daemon=True)
                        sound_thread.start()
                    else:play(sound)
                    voice_cue = f"{name}:{word}" if name in ("intro", "success", "hint", "timeout", "finish") else name
                    if name == 'hint' and error_count:
                        voice_cue = f'hint_count:{error_count}'
                    if name in self.personality_pack:
                        previous = self.personality_choices.get(name)
                        choices = [i for i in range(3) if i != previous]
                        index = random.choice(choices)
                        candidate = f'persona_{name}_{index}'
                        if (self.sound_dir / f'voice_{candidate}.wav').exists():
                            voice_cue = candidate
                            self.personality_choices[name] = index
                    voice = self.sound_dir / f"voice_{voice_cue.replace(':', '_')}.wav"
                    if self.voice_engine not in ('openai','silent'): play(voice)
                steps = gestures.get(name, []) if self.enabled else []
                if self.enabled and name == "success" and word == "MOON":
                    steps = [g(pitch=16, z=8, ant=(1.0, 1.0)), g(pitch=-6, ant=(-.8, -.8)), rest]
                if token != self.interrupt_token:
                    steps = []
                if steps:
                    self.gesturing = True
                    try:
                        with self.motion_lock:
                            for step in steps:
                                if token != self.interrupt_token: break
                                self._move(**step)
                                if self.transport == "rest":
                                    self.cut.wait(step['duration'] + .05)
                    finally:
                        self.gesturing = False
                        # Gestures end at neutral, so the next sway starts from rest.
                        self.idle_since = time.monotonic()
                        self.next_idle_step = self.idle_since + .3
                if sound_thread:
                    sound_thread.join()
                    if sound_errors:raise sound_errors[0]
            except Exception as exc:
                self.error = str(exc)
            finally:
                if sound_thread and sound_thread.is_alive():sound_thread.join()
                if isinstance(event,dict) and event['path']:
                    event['path'].unlink(missing_ok=True)
                self.events.task_done()
