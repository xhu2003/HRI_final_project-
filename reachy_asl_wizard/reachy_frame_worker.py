"""Read Reachy frames with the SDK's compatible Python environment."""
import base64
import contextlib
import json
import sys
import signal

protocol = sys.stdout
sys.stdout = sys.stderr

def stop(*args):
    raise SystemExit(0)

signal.signal(signal.SIGTERM, stop)

try:
    with contextlib.redirect_stdout(sys.stderr):
        import gstreamer_libs
        gstreamer_libs.setup_python_environment()
        import cv2
        import time
        from reachy_mini import ReachyMini
        for attempt in range(3):
            try:
                robot = ReachyMini(port=int(sys.argv[1]), host=sys.argv[2], connection_mode=sys.argv[3])
                robot.__enter__()
                break
            except (ConnectionError, TimeoutError):
                if attempt == 2:
                    raise
                time.sleep(1)
except Exception as exc:
    print(json.dumps({'error': f'Reachy video connection failed: {exc}'}), flush=True, file=protocol)
    raise SystemExit(1)
try:
    for line in sys.stdin:
        try:
            import time
            frame = robot.media.get_frame()
            deadline = time.monotonic() + 10
            while frame is None and time.monotonic() < deadline:
                time.sleep(.1)
                frame = robot.media.get_frame()
            if frame is None:
                print(json.dumps({'error': 'Reachy supplied no camera frame.'}), flush=True, file=protocol)
            else:
                # SDK frame format is passed through unchanged to its adapter.
                ok, encoded = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
                if not ok: raise RuntimeError('Could not encode camera frame')
                print(json.dumps({'frame': base64.b64encode(encoded).decode()}), flush=True, file=protocol)
        except Exception as exc:
            print(json.dumps({'error': str(exc)}), flush=True, file=protocol)
finally:
    robot.__exit__(None, None, None)
