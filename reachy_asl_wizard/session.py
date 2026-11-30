"""Shared round controller for both screens; model output never scores itself."""
import random
import threading
import time
from collections import deque
from game import Game


class Session:
    def __init__(self, config, robot, adapter=None, *, source='manual', recognizer='local',
                 auto_accept=True, clock=time.monotonic, adapter_factory=None):
        self.game = Game(config, now=clock)
        self.robot, self.adapter = robot, adapter
        self.source, self.recognizer = source, recognizer
        self.adapter_factory = adapter_factory
        self.reconnecting = False
        self.clock = clock
        self.lock = threading.RLock()
        self.stop = threading.Event()
        self.version = 0
        self.round_id = 0
        self.automatic = source != 'manual'
        self.auto_accept = auto_accept
        self.release = False
        self.busy = False
        self.pending = None
        self.last_detection = None
        self.feedback = 'Open the student screen to draw a spell.'
        self.caption = 'A little magic is waiting inside…'
        self.notice = ''
        self.reveal_until = 0
        self.ack_until = 0
        self.next_capture = 0
        self.used_words = set()
        self.requests = deque(maxlen=256)
        self.events = deque(maxlen=100)
        self.event_id = 0

    def event(self, name, **data):
        self.event_id += 1
        self.events.append({'id': self.event_id, 'name': name, **data})

    def effect(self):
        self.robot.perform(self.game.effect, self.game.word, self.game.error_count)

    def tick(self):
        if (self.adapter and not self.adapter.ready and self.automatic
            and any(term in self.adapter.status.lower() for term in ('error:', 'stopped'))):
            self.automatic = False
            self.version += 1
            self.notice = self.adapter.status
            self.feedback = 'Reading paused. Check the camera/model, then Reconnect camera.'
        if self.game.tick():
            self.version += 1
            self.pending = None
            self.effect()
            self.caption = self.game.message
            self.event('timeout')

    def record(self, letter, origin, confidence=None):
        self.game.letter(letter)
        self.version += 1
        self.pending = None
        self.release = self.source != 'manual'
        self.last_detection = {'letter': letter, 'origin': origin, 'confidence': confidence,
                               'latency_ms': getattr(self.adapter, 'latency_ms', None)}
        self.ack_until = self.clock()+.7
        self.feedback = f'{letter} recorded. Lower the hand briefly before the next sign.'
        self.caption = ('All letters gathered. Ready to cast your spell?' if len(self.game.letters) == len(self.game.word)
                        else ['A spark for your spell!', 'The magic is taking shape.', 'Another spark collected.'][len(self.game.letters) % 3])
        self.robot.perform('ack', self.game.word)
        self.event('letter', count=len(self.game.letters))

    def action(self, data, *, student=False):
        with self.lock:
            self.tick()
            request_id = data.get('request_id')
            if not isinstance(request_id, str) or not 1 <= len(request_id) <= 100:
                raise ValueError('Missing request ID. Refresh this screen.')
            if request_id in self.requests:
                return
            if data.get('version') != self.version:
                raise ValueError('The round changed. Check the latest letters and try again.')
            action = data.get('action')
            if student and action not in ('draw', 'submit', 'retry'):
                raise ValueError('Use the operator screen for this control.')
            if action in ('draw', 'start'):
                if self.game.state != 'ready':
                    raise ValueError('A round is already in progress.')
                if action == 'draw':
                    available = [word for word in self.game.config['word_bank'] if word not in self.used_words]
                    if not available:
                        self.used_words.clear()
                        available = list(self.game.config['word_bank'])
                    word = random.choice(available)
                else:
                    word = data.get('word')
                self.game.start(word)
                self.used_words.add(word)
                self.round_id += 1
                self.release, self.pending = False, None
                self.automatic = self.source != 'manual'
                self.last_detection = None
                self.next_capture = 0
                self.reveal_until = self.clock()+2
                self.caption = 'Your spell has arrived! Show one sign at a time.'
                self.feedback = 'Word drawn on both screens. Waiting for the reveal and Reachy to finish.'
                self.effect()
                self.event('draw')
            elif action == 'letter':
                self.record(data.get('letter', '').strip().upper(), 'manual')
            elif action == 'accept_letter':
                if not self.pending:
                    raise ValueError('No letter is waiting for confirmation.')
                self.record(self.pending['letter'], self.recognizer, self.pending['confidence'])
            elif action == 'replace':
                if self.game.state != 'show_letters' or not self.game.letters:
                    raise ValueError('There is no recorded letter to correct.')
                letter = data.get('letter', '').strip().upper()
                if len(letter) != 1 or letter not in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ':
                    raise ValueError('Enter one A–Z letter.')
                self.game.letters[-1] = letter
                self.pending = None
                self.release = self.source != 'manual'
                self.feedback = f'Last letter corrected to {letter}. Lower the hand before continuing.'
                self.last_detection = {'letter': letter, 'origin': 'manual correction', 'confidence': None, 'latency_ms': None}
                self.event('corrected')
            elif action == 'undo':
                self.game.undo()
                self.pending = None
                self.release = self.source != 'manual'
                self.feedback = 'Last letter removed. Lower the hand, then show that sign again.'
            elif action == 'toggle_auto':
                self.automatic = not self.automatic
                self.feedback = 'Reading resumed.' if self.automatic else 'Reading paused. You can correct the sequence.'
            elif action == 'toggle_review':
                self.auto_accept = not self.auto_accept
                if self.auto_accept and self.pending:
                    self.record(self.pending['letter'], self.recognizer, self.pending['confidence'])
            elif action == 'reconnect':
                if not self.adapter_factory or self.reconnecting:
                    raise ValueError('Camera reconnect is unavailable or already running.')
                old_adapter = self.adapter
                self.adapter = None
                self.reconnecting = True
                self.pending = None
                self.feedback = 'Reconnecting camera and recognition…'
                def restart():
                    try:
                        if old_adapter: old_adapter.close()
                        current = self.adapter_factory()
                        with self.lock:
                            if self.stop.is_set():
                                current.close()
                            else:
                                self.adapter = current
                                self.automatic = True
                                self.notice = ''
                                self.version += 1
                    except Exception as exc:
                        with self.lock: self.notice = str(exc)
                    finally:
                        with self.lock: self.reconnecting = False
                threading.Thread(target=restart, daemon=True).start()
            elif action == 'submit':
                if len(self.game.letters) != len(self.game.word) or self.pending:
                    raise ValueError('Record all letters before casting.')
                self.game.submit()
                self.robot.perform('cast', self.game.word)
                self.game.result('auto')
                self.caption = self.game.message
                self.effect()
                self.event('success' if self.game.effect == 'success' else 'hint')
            elif action == 'retry':
                self.game.retry()
                self.pending, self.release = None, False
                self.automatic = self.source != 'manual'
                self.caption = 'Let’s gather the letters once more.'
                self.feedback = 'Retry started. Show the entire word again.'
                self.effect()
                self.event('retry')
            elif action == 'reset':
                self.game.reset()
                self.pending, self.release, self.last_detection = None, False, None
                self.caption = 'A little magic is waiting inside…'
                self.feedback = 'Ready for a new word draw.'
                self.event('reset')
            else:
                raise ValueError('Unknown control.')
            self.version += 1
            self.notice = ''
            self.requests.append(request_id)

    def snapshot(self, *, student=False):
        with self.lock:
            self.tick()
            game = self.game
            complete = game.state == 'show_letters' and len(game.letters) == len(game.word)
            reveal = self.clock() < self.reveal_until
            speaking = bool(getattr(self.robot, 'is_busy', False))
            if game.state == 'ready': phase = 'ready'
            elif reveal: phase = 'revealing'
            elif game.state != 'show_letters': phase = game.state
            elif complete: phase = 'cast'
            elif not self.automatic: phase = 'paused'
            elif self.pending: phase = 'confirm'
            elif self.release: phase = 'lower_hand'
            elif speaking or self.clock() < self.ack_until: phase = 'acknowledging'
            elif not self.adapter or not self.adapter.ready: phase = 'connecting'
            else: phase = 'watching'
            result = {'version': self.version, 'round_id': self.round_id, 'state': game.state,
                      'phase': phase, 'word': '' if game.state == 'ready' else game.word,
                      'count': len(game.letters), 'total': len(game.word), 'remaining': game.remaining(),
                      'retry_used': game.retry_used, 'error_count': game.error_count,
                      'caption': self.caption, 'event_id': self.event_id,
                      'events': list(self.events)[-10:], 'success': game.effect == 'success'}
            if not student:
                result.update(letters=''.join(game.letters), pending=self.pending,
                              last_detection=self.last_detection, feedback=self.feedback,
                              automatic=self.automatic, auto_accept=self.auto_accept,
                              camera_status=self.adapter.status if self.adapter else 'Camera recognition is off.',
                              camera_ready=bool(self.adapter and self.adapter.ready),
                              recognizer=self.recognizer, source=self.source,
                              deployment=getattr(self.robot, 'deployment_label', 'Rehearsal'),
                              audio=getattr(self.robot, 'audio_output', 'laptop'),
                              notice=self.notice or self.robot.error,
                              reconnecting=self.reconnecting,
                              words=list(game.config['word_bank']))
            return result

    def cycle(self):
        """One capture/release in flight. Operator changes invalidate its token."""
        with self.lock:
            self.tick()
            if (self.busy or not self.automatic or not self.adapter or not self.adapter.ready
                or self.game.state != 'show_letters' or self.pending
                or len(self.game.letters) >= len(self.game.word)
                or self.clock() < max(self.reveal_until, self.ack_until)
                or self.clock() < self.next_capture
                or getattr(self.robot, 'is_busy', False)):
                return
            self.busy = True
            token, adapter, releasing = self.version, self.adapter, self.release
            self.feedback = 'Lower the hand briefly.' if releasing else 'Watching for one steady hand…'
        try:
            result = adapter.wait_release() if releasing else adapter.capture_letter(self.game.config['hold_seconds'])
            with self.lock:
                self.tick()
                if token != self.version:
                    return
                if releasing:
                    if result:
                        self.release = False
                        self.feedback = 'Ready. Show the next sign.'
                else:
                    letter, confidence = result
                    if letter:
                        if letter not in ''.join(self.game.config['letter_pairs']):
                            self.feedback = 'That is outside the activity alphabet. Please show the sign again.'
                        elif self.auto_accept:
                            self.record(letter, self.recognizer, confidence)
                        else:
                            self.pending = {'letter': letter, 'confidence': confidence}
                            self.version += 1
                            self.feedback = 'Check this proposal, or enter the actual letter.'
                    else:
                        self.feedback = 'No clear sign yet. Keep one whole hand visible and hold still.'
                        self.next_capture = self.clock()+1
        except Exception as exc:
            with self.lock:
                if token == self.version:
                    self.automatic = False
                    self.version += 1
                    self.notice = str(exc)
                    self.feedback = 'Reading paused. Check the connection, then Resume or use manual entry.'
        finally:
            with self.lock:
                self.busy = False

    def run(self):
        while not self.stop.wait(.1):
            self.cycle()
