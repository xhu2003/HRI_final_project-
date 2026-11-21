"""Read Reachy frames with the SDK's compatible Python environment."""
import base64
import contextlib
import json
import sys
import signal

def stop(*args):
    raise SystemExit(0)

signal.signal(signal.SIGTERM, stop)

with contextlib.redirect_stdout(sys.stderr):
    import cv2
    from reachy_mini import ReachyMini
    robot = ReachyMini(port=int(sys.argv[1]), host=sys.argv[2], connection_mode=sys.argv[3])
    robot.__enter__()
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
                print(json.dumps({'error': 'Reachy supplied no camera frame.'}), flush=True)
            else:
                # SDK frame format is passed through unchanged to its adapter.
                ok, encoded = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
                if not ok: raise RuntimeError('Could not encode camera frame')
                print(json.dumps({'frame': base64.b64encode(encoded).decode()}), flush=True)
        except Exception as exc:
            print(json.dumps({'error': str(exc)}), flush=True)
finally:
    robot.__exit__(None, None, None)
