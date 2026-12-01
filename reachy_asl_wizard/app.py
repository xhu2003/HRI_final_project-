"""Two synchronized screens; JSON updates keep operator controls and scroll stable."""
import argparse
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from recognition import IsolatedCamera
from robot import Robot
from session import Session
from deployment import check_physical

BASE = Path(__file__).parent


def make_server(session, port):
    assets = {'/': ('operator.html', 'text/html'), '/operator': ('operator.html', 'text/html'),
              '/student': ('student.html', 'text/html'), '/ui.css': ('ui.css', 'text/css'),
              '/ui.js': ('ui.js', 'text/javascript'), '/student.css': ('student.css', 'text/css'),
              '/lettering.js': ('lettering.js', 'text/javascript'), '/charms.js': ('charms.js', 'text/javascript')}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, body, kind='application/json', status=200):
            if isinstance(body, dict): body = json.dumps(body).encode()
            self.send_response(status)
            self.send_header('Content-Type', kind + ('; charset=utf-8' if kind.startswith('text/') else ''))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            try: self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError): pass

        def do_GET(self):
            path = urlsplit(self.path).path
            if path == '/api/state':
                return self.reply(session.snapshot())
            if path == '/api/student-state':
                return self.reply(session.snapshot(student=True))
            if path == '/preview.jpg':
                current = session.adapter
                if not current or not current.preview or time.monotonic()-current.preview_time > 3:
                    return self.reply({'error': 'No fresh camera frame'}, status=503)
                return self.reply(current.preview, 'image/jpeg')
            magic_sounds={'/sounds/letter.wav':'magic_letter.wav','/sounds/wand.wav':'magic_wand.wav','/sounds/intro.wav':'magic_intro.wav'}
            if path in magic_sounds:
                return self.reply((BASE/'sounds'/magic_sounds[path]).read_bytes(),'audio/wav')
            sign = path[len('/signs/'):-len('.png')] if path.startswith('/signs/') and path.endswith('.png') else ''
            if len(sign) == 1 and sign.isascii() and sign.isupper() and (BASE/'web'/'signs'/f'{sign}.png').exists():
                return self.reply((BASE/'web'/'signs'/f'{sign}.png').read_bytes(), 'image/png')
            charm = path[len('/charms/'):-len('.webp')] if path.startswith('/charms/') and path.endswith('.webp') else ''
            if charm.isascii() and charm.isalpha() and charm.islower() and (BASE/'web'/'charms'/f'{charm}.webp').exists():
                return self.reply((BASE/'web'/'charms'/f'{charm}.webp').read_bytes(), 'image/webp')
            if path in assets:
                name, kind = assets[path]
                return self.reply((BASE / 'web' / name).read_bytes(), kind)
            self.reply({'error': 'Not found'}, status=404)

        def do_POST(self):
            if urlsplit(self.path).path not in ('/api/action', '/api/student-action'):
                return self.reply({'error': 'Not found'}, status=404)
            # Only same-origin browser requests may mutate this local controller.
            origin = self.headers.get('Origin')
            if origin and origin != 'http://' + self.headers.get('Host', ''):
                return self.reply({'error': 'Origin mismatch'}, status=403)
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= 4096: raise ValueError('Invalid request size')
                data = json.loads(self.rfile.read(length))
                if not isinstance(data, dict): raise ValueError('Expected an action object')
                student = urlsplit(self.path).path == '/api/student-action'
                session.action(data, student=student)
                self.reply(session.snapshot(student=student))
            except (ValueError, KeyError, TypeError) as exc:
                self.reply({'error': str(exc)}, status=409)

    class Server(ThreadingHTTPServer):
        # The default backlog of 5 resets connections when the operator page
        # loads several handshape images alongside its polling requests.
        request_queue_size = 64
        daemon_threads = True

    return Server(('127.0.0.1', port), Handler)


def main():
    from configure_openai import load_key
    load_key()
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
    parser.add_argument('--recognizer', choices=['local','openai'], default='local')
    parser.add_argument('--openai-model', default=None, help='Override the pinned OpenAI vision model')
    parser.add_argument('--no-character', action='store_true', help='Disable Pip’s generated guidance')
    parser.add_argument('--review-detections', action='store_true', help='Require operator approval for each proposal')
    preliminary, _ = parser.parse_known_args()
    if preliminary.settings:
        settings = json.loads(preliminary.settings.read_text())
        allowed = {'robot','camera','robot_host','connection_mode','daemon_port','audio_output','recognizer','review_detections'}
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
    if args.openai_model:
        os.environ['REACHY_OPENAI_MODEL'] = args.openai_model
    if args.recognizer == 'openai' and not os.environ.get('OPENAI_API_KEY'):
        parser.error('Set OPENAI_API_KEY locally before selecting OpenAI. Use --recognizer local for offline rehearsal.')
    config = json.loads((BASE / "config.json").read_text())
    if not args.no_character and os.environ.get('OPENAI_API_KEY'):
        from character import VOICE_NAME
        config['voice'] = {'engine':'openai','name':VOICE_NAME}
    else:
        config['voice'] = {'engine':'silent'}
    try:
        robot = Robot(enabled=args.robot != "manual", config=config, daemon_port=args.daemon_port, no_media=args.no_media, transport="rest" if args.robot in ("control", "physical") else "sdk", host=args.robot_host, connection_mode=args.connection_mode, audio_output=args.audio_output)
    except Exception as exc:
        raise SystemExit(
            f"Could not connect to Reachy at {args.robot_host}:{args.daemon_port}: {exc}. "
            "Check that the selected robot daemon is running, "
            "or use --robot manual for a panel-only rehearsal."
        ) from exc
    robot.deployment_label = (f'Physical Reachy · {args.robot_host}' if args.robot == 'physical' else 'Rehearsal mode')
    adapter = None
    def connect_camera():
        return IsolatedCamera(args.camera, args.camera_index, args.daemon_port,
                                 config['confidence_threshold'], host=args.robot_host,
                                 connection_mode=args.connection_mode, recognizer=args.recognizer)
    if args.camera != 'manual':
        adapter = connect_camera()
    from competition import Competition
    competition = Competition(config['round_seconds'],store=BASE/'.cache/competition.json')
    session = Session(config, robot, adapter, source=args.camera,competition=competition,
                      recognizer=args.recognizer, auto_accept=not args.review_detections,
                      adapter_factory=connect_camera if args.camera != 'manual' else None,
                      recognition_model=os.environ.get('REACHY_OPENAI_MODEL'))
    from character import CharacterCoach
    coach = None if args.no_character else CharacterCoach(use_llm=bool(os.environ.get('OPENAI_API_KEY')))
    session.coach = coach
    threading.Thread(target=session.run, daemon=True).start()
    threading.Thread(target=session.interaction_loop, daemon=True).start()
    print(f'Operator: http://localhost:{args.port}/ | Student: http://localhost:{args.port}/student', flush=True)
    try:
        with make_server(session, args.port) as server:
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        session.stop.set()
        if coach: coach.close()
        if session.adapter: session.adapter.close()
        robot.close()


if __name__ == '__main__':
    main()
