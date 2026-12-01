"""Optional ASL camera adapter. No camera or model import is required for manual play."""

import time


class RecognitionUnavailable(RuntimeError):
    pass


class SignspellAdapter:
    def __init__(self, source="webcam", robot=None, camera_index=0, threshold=0.75, recognizer_factory=None):
        try:
            import cv2
            if recognizer_factory is None:
                from asl_alphabet import Recognizer
            else:
                Recognizer = recognizer_factory
        except ImportError as exc:
            raise RecognitionUnavailable(
                "Install the optional camera packages in Python 3.9–3.12: pip install signspell opencv-python"
            ) from exc
        self.cv2 = cv2
        self.Recognizer = Recognizer
        try:
            self.recognizer = Recognizer(threshold=threshold)
        except Exception as exc:
            raise RecognitionUnavailable(f"The recognition model could not load: {exc}") from exc
        self.robot = robot
        self.source = source
        self.threshold = threshold
        self.cap = None
        self.stream_stop = None
        if source == "webcam":
            self.cap = cv2.VideoCapture(camera_index)
            self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            if not self.cap.isOpened():
                self.recognizer.close()
                raise RecognitionUnavailable(f"Could not open webcam {camera_index}. Allow camera access in macOS System Settings > Privacy & Security > Camera, then press Reconnect camera.")
        elif source != "reachy":
            raise ValueError("Camera source must be webcam or reachy")
        elif robot is None:
            raise RecognitionUnavailable("Reachy camera needs a connected robot")

    def start_stream(self):
        import threading
        self.stream_stop = threading.Event()
        self.frame_condition = threading.Condition()
        self.latest_frame = None
        self.frame_number = 0
        self.last_consumed = 0
        self.stream_error = ''
        def pump():
            last_preview = 0
            while not self.stream_stop.is_set():
                try:
                    if self.source == 'webcam':
                        ok, frame = self.cap.read()
                        if not ok: raise RecognitionUnavailable('Camera stopped providing frames')
                    else:
                        frame = self.robot.media.get_frame()
                        if frame is None: raise RecognitionUnavailable('Reachy supplied no camera frame')
                    with self.frame_condition:
                        self.latest_frame = frame
                        self.frame_number += 1
                        self.frame_condition.notify_all()
                    if hasattr(self, 'preview_callback') and time.monotonic()-last_preview >= .2:
                        import base64
                        h, w = frame.shape[:2]
                        scale = min(1., 640/w, 480/h)
                        small = self.cv2.resize(frame, (round(w*scale), round(h*scale))) if scale < 1 else frame
                        ok, jpeg = self.cv2.imencode('.jpg', small, [self.cv2.IMWRITE_JPEG_QUALITY, 70])
                        if ok: self.preview_callback(base64.b64encode(jpeg).decode())
                        last_preview = time.monotonic()
                except Exception as exc:
                    with self.frame_condition:
                        self.stream_error = str(exc)
                        self.frame_condition.notify_all()
                    break
        self.stream_thread = threading.Thread(target=pump, daemon=True)
        self.stream_thread.start()

    def close(self):
        if self.stream_stop is not None:
            self.stream_stop.set()
            self.stream_thread.join(timeout=2)
        self.recognizer.close()
        if self.cap is not None:
            self.cap.release()

    def read_frame(self):
        if self.stream_stop is None: self.start_stream()
        with self.frame_condition:
            available = self.frame_condition.wait_for(
                lambda: self.frame_number > self.last_consumed or bool(self.stream_error), timeout=12)
            if self.stream_error: raise RecognitionUnavailable(self.stream_error)
            if not available: raise RecognitionUnavailable('No fresh camera frames for 12 seconds; reconnect Reachy video')
            self.last_consumed = self.frame_number
            return self.latest_frame.copy()

    def wait_release(self):
        deadline = time.monotonic() + 3
        clear = 0
        clear_since = None
        while time.monotonic() < deadline:
            results = self.recognizer.process(self.read_frame())
            visible = getattr(self.recognizer, 'hand_count', bool(results.right_hand_landmarks))
            clear = clear + 1 if not visible else 0
            if clear and clear_since is None: clear_since = time.monotonic()
            if not clear: clear_since = None
            if clear >= 2 and time.monotonic()-clear_since >= .10:
                self.recognizer._sequence.clear()
                return True
        return False

    def capture_letter(self, hold_seconds=1.2):
        """Return (letter, confidence), or (None, 0) if the hold is uncertain.

        Signspell and the Reachy SDK both supply OpenCV BGR frames.
        Clear the rolling buffer between letters without reloading the model.
        """
        self.recognizer._sequence.clear()
        if getattr(self.recognizer, 'vlm', False):
            self.recognizer.reset_hold()
            self.recognizer.attempted = False
            self.recognizer.progress_callback = getattr(self, 'progress_callback', lambda message: None)
            self.recognizer.guidance_callback = getattr(self, 'guidance_callback', lambda issue: None)
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                letter, confidence, _ = self.recognizer.predict(self.read_frame())
                if self.recognizer.attempted:
                    return letter, confidence
            return None, None
        stable = []
        frames = 0
        hands = 0
        started = time.monotonic()
        last_progress = 0
        deadline = time.monotonic() + max(hold_seconds, 1.2)
        hard_deadline = time.monotonic() + 8
        consecutive = []
        while time.monotonic() < hard_deadline and (time.monotonic() < deadline or frames < (3 if getattr(self.recognizer, "single_frame", False) else 35)):
            frame = self.read_frame()
            letter, confidence, _ = self.recognizer.predict(frame)
            frames += 1
            results = self.recognizer.last_results
            hands += bool(results.right_hand_landmarks)
            if hasattr(self, 'progress_callback') and time.monotonic() - last_progress > .5:
                self.progress_callback(f"Reading {time.monotonic()-started:.1f}s · {frames} frames · " +
                    ('hand detected' if results.right_hand_landmarks else 'no single hand detected — keep one signing hand in view'))
                last_progress = time.monotonic()
            if not results.right_hand_landmarks:
                self.recognizer._sequence.clear()
                stable.clear()
                consecutive.clear()
                continue
            required = min(self.threshold, .5) if getattr(self.recognizer, 'single_frame', False) else self.threshold
            if letter and confidence >= required:
                stable.append((letter.upper(), float(confidence)))
                if getattr(self.recognizer, 'single_frame', False):
                    consecutive = consecutive + [(letter.upper(), float(confidence))] if not consecutive or consecutive[-1][0] == letter.upper() else [(letter.upper(), float(confidence))]
                    if len(consecutive) >= 3 and time.monotonic() - started >= .25:
                        return letter.upper(), sum(c for _, c in consecutive) / len(consecutive)
            else:
                consecutive.clear()
            time.sleep(0.01)
        if getattr(self.recognizer, 'single_frame', False): return None, 0.0
        if not stable:
            return None, 0.0
        counts = {}
        for letter, confidence in stable:
            counts.setdefault(letter, []).append(confidence)
        winner = max(counts, key=lambda letter: len(counts[letter]))
        # Require several agreeing predictions; a lone high score is not enough.
        if len(counts[winner]) < 3 or len(counts[winner]) < len(stable) * 0.7:
            return None, 0.0
        return winner, sum(counts[winner]) / len(counts[winner])


class IsolatedCamera:
    """Run the optional model in its own Python environment with bounded waits."""
    def __init__(self, source='webcam', camera_index=0, daemon_port=8000, threshold=0.75, host="127.0.0.1", connection_mode="localhost_only", recognizer='local'):
        import json
        import os
        import subprocess
        import threading
        import queue
        from pathlib import Path
        self.json = json
        self.messages = queue.Queue()
        self.status = 'Starting camera and recognition model…'
        self.ready = False
        self.confidence = None
        self.latency_ms = None
        self.observation = None
        self.observation_time = 0
        self.preview = None
        self.preview_time = 0
        base = Path(__file__).parent
        python = base / '.venv_asl/bin/python'
        self.log = (base / 'recognition.log').open('w')
        env = os.environ.copy()
        # GStreamer injects the robot environment into PYTHONPATH.
        # Remove it so TensorFlow loads its own compatible dependencies.
        env.pop('PYTHONPATH', None)
        env.pop('PYTHONHOME', None)
        cache = base / '.cache'
        cache.mkdir(exist_ok=True)
        env['MPLCONFIGDIR'] = str(cache / 'matplotlib')
        env['XDG_CACHE_HOME'] = str(cache)
        self.process = subprocess.Popen(
            [str(python), '-u', str(base / 'recognition_worker.py'), '--source', source,
             '--camera-index', str(camera_index), '--daemon-port', str(daemon_port), '--threshold', str(threshold), '--host', host, '--connection-mode', connection_mode, '--recognizer', recognizer],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.log, text=True, env=env)
        def receive():
            for line in self.process.stdout:
                try: data = json.loads(line)
                except ValueError: continue
                if 'preview' in data:
                    import base64
                    self.preview = base64.b64decode(data['preview'])
                    self.preview_time = time.monotonic()
                    continue
                if 'observation' in data:
                    self.observation = data['observation']
                    self.observation_time = time.monotonic()
                    continue
                if 'progress' in data:
                    self.status = data['progress']
                    continue
                if 'ready' in data:
                    self.ready = True
                    self.status = f'{source.capitalize()} camera ready.'
                elif 'error' in data:
                    self.status = 'Recognition error: ' + data['error']
                    self.messages.put(data)
                else:
                    self.messages.put(data)
            self.ready = False
            if not self.status.startswith('Recognition error:'):
                self.status = 'Recognition stopped. See recognition.log.'
        threading.Thread(target=receive, daemon=True).start()
        def startup_timeout():
            if not self.ready and self.process.poll() is None:
                self.status = 'Recognition error: startup timed out. See recognition.log.'
                self.close()
        timer = threading.Timer(240, startup_timeout)
        timer.daemon = True
        timer.start()

    def capture_letter(self, hold_seconds=2):
        import queue
        if not self.ready: raise RecognitionUnavailable(self.status)
        self.status = 'Reading handshape…'
        self.process.stdin.write(self.json.dumps({'hold_seconds': hold_seconds}) + '\n')
        self.process.stdin.flush()
        try: result = self.messages.get(timeout=30)
        except queue.Empty:
            self.close()
            raise RecognitionUnavailable('Recognition timed out. Restart the app to reconnect.')
        if 'error' in result: raise RecognitionUnavailable(result['error'])
        self.confidence = result['confidence']
        self.latency_ms = result.get('latency_ms')
        score = f' ({self.confidence:.0%})' if self.confidence is not None else ''
        self.status = (f"Camera read {result['letter']}{score}." if result['letter']
                       else 'Unclear: hold the same sign steady. No letter added.')
        return result['letter'], self.confidence

    def wait_release(self):
        import queue
        if not self.ready: raise RecognitionUnavailable(self.status)
        self.process.stdin.write(self.json.dumps({'action': 'release'}) + '\n')
        self.process.stdin.flush()
        try: result = self.messages.get(timeout=15)
        except queue.Empty: raise RecognitionUnavailable('Camera release check timed out')
        if 'error' in result: raise RecognitionUnavailable(result['error'])
        return result.get('released', False)

    def close(self):
        self.ready = False
        self.process.terminate()
        try: self.process.wait(timeout=3)
        except Exception: self.process.kill()
        self.log.close()
