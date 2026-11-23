"""JSON protocol worker; keeps TensorFlow separate from the robot environment."""
import argparse
import contextlib
import json
import sys


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', choices=['webcam', 'reachy'], default='webcam')
    parser.add_argument('--camera-index', type=int, default=0)
    parser.add_argument('--daemon-port', type=int, default=8000)
    parser.add_argument('--threshold', type=float, default=0.75)
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--connection-mode', choices=['localhost_only','network'], default='localhost_only')
    args = parser.parse_args()
    import signal
    def stop(*args): raise SystemExit(0)
    signal.signal(signal.SIGTERM, stop)
    robot = None
    camera = None
    import threading
    output_lock = threading.Lock()
    def reply(data):
        with output_lock: print(json.dumps(data), flush=True, file=sys.__stdout__)
    try:
        with contextlib.redirect_stdout(sys.stderr):
            # MediaPipe imports plotting helpers, whose Mac font scan can hang.
            # Bound that optional scan; bundled plotting fonts remain available.
            import subprocess
            original = subprocess.check_output
            def bounded_scan(command, *a, **kw):
                if isinstance(command, list) and command and command[0] in ('system_profiler', 'fc-list'):
                    kw['timeout'] = 5
                    try: return original(command, *a, **kw)
                    except subprocess.TimeoutExpired: return b''
                return original(command, *a, **kw)
            subprocess.check_output = bounded_scan
            try:
                import matplotlib.font_manager
            finally:
                subprocess.check_output = original
            import google.protobuf
            print("protobuf", google.protobuf.__version__, google.protobuf.__file__, file=sys.stderr)
            from recognition import SignspellAdapter
            from image_recognizer import ImageRecognizer
            if args.source == 'reachy':
                import base64
                from pathlib import Path
                import cv2
                import numpy as np
                base = Path(__file__).parent
                class FrameClient:
                    def __init__(self):
                        self.media = self
                        self.child = subprocess.Popen([str(base / '.venv312/bin/python'),
                            str(base / 'reachy_frame_worker.py'), str(args.daemon_port), args.host, args.connection_mode],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=sys.stderr, text=True)
                    def get_frame(self):
                        self.child.stdin.write('frame\n'); self.child.stdin.flush()
                        # Native GStreamer code can write to stdout directly,
                        # bypassing redirect_stdout; skip lines that are not JSON.
                        while True:
                            line = self.child.stdout.readline()
                            if not line: raise RuntimeError('Reachy camera connection closed')
                            if line.lstrip().startswith('{'): break
                            print(f'[frame worker stdout] {line.rstrip()}', file=sys.stderr)
                        result = json.loads(line)
                        if 'error' in result: raise RuntimeError(result['error'])
                        return cv2.imdecode(np.frombuffer(base64.b64decode(result['frame']), np.uint8), cv2.IMREAD_COLOR)
                    def close(self):
                        self.child.terminate()
                        try: self.child.wait(timeout=5)
                        except subprocess.TimeoutExpired:
                            self.child.kill()
                            self.child.wait()
                robot = FrameClient()
                if robot.get_frame() is None: raise RuntimeError("Reachy supplied no camera frame")
            camera = SignspellAdapter(args.source, robot, args.camera_index, args.threshold, recognizer_factory=ImageRecognizer)
        camera.preview_callback = lambda data: reply({'preview': data})
        camera.progress_callback = lambda message: reply({'progress': message})
        camera.start_stream()
        camera.read_frame()
        reply({'ready': True, 'source': args.source})
        import queue
        import threading
        requests = queue.Queue()
        def receive_requests():
            for line in sys.stdin: requests.put(line)
            requests.put(None)
        threading.Thread(target=receive_requests, daemon=True).start()
        while True:
            try:
                try: line = requests.get(timeout=0.15)
                except queue.Empty:
                    try:
                        with contextlib.redirect_stdout(sys.stderr): camera.read_frame()
                    except Exception as exc:
                        reply({'error': str(exc)})
                        break
                    continue
                if line is None: break
                request = json.loads(line)
                if request.get('action') == 'release':
                    with contextlib.redirect_stdout(sys.stderr): released = camera.wait_release()
                    reply({'released': released})
                    continue
                with contextlib.redirect_stdout(sys.stderr):
                    letter, confidence = camera.capture_letter(request.get('hold_seconds', 2))
                reply({'letter': letter, 'confidence': confidence})
            except Exception as exc:
                reply({'error': str(exc)})
    except Exception as exc:
        import traceback
        traceback.print_exc(file=sys.stderr)
        reply({'error': str(exc)})
    finally:
        if camera: camera.close()
        if robot: robot.close()


if __name__ == '__main__':
    main()
