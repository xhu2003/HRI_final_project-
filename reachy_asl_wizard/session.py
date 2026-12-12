"""Shared round controller for both screens; model output never scores itself."""
import random
import threading
import time
import uuid
from competition import Competition
from collections import deque
from game import Game
from sign_feedback import retry_guidance
from openai_vision import DEFAULT_MODEL


class Session:
    def __init__(self, config, robot, adapter=None, *, source='manual', recognizer='local',
                 auto_accept=True, clock=time.monotonic, adapter_factory=None, competition=None, recognition_model=None):
        self.game = Game(config, now=clock)
        self.robot, self.adapter = robot, adapter
        self.source, self.recognizer = source, recognizer
        self.recognition_model = recognition_model or DEFAULT_MODEL
        self.adapter_factory = adapter_factory
        self.reconnecting = False
        self.clock = clock
        self.competition = competition or Competition(config["round_seconds"],clock=clock)
        self.word_key = None
        self.auto_next_at = None
        self.awaiting_wand = False
        self.letter_coach_issue = None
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
        self.caption = 'I’m Pip, a wizard with scrambled magic. Will you help me restore it?'
        self.notice = ''
        self.reveal_until = 0
        self.ack_until = 0
        self.next_capture = 0
        self.used_words = set()
        self.requests = deque(maxlen=256)
        self.events = deque(maxlen=100)
        self.event_id = 0
        self.coach = None
        self.coach_wait_until = 0
        self.last_coach_line = ''
        self.character_enabled = True
        self.capture_epoch = 0
        self.last_listening_sound = self.clock()
        self.observation_since = self.clock()
        self.previous_observation = None

    def event(self, name, **data):
        self.event_id += 1
        self.events.append({'id': self.event_id, 'name': name, **data})

    def offer_coaching(self, issue):
        if not self.coach or not self.character_enabled or self.pending:
            return False
        token = self.version
        expected_state = self.game.state
        game_event = issue in ('intro','new_word','success','letter_correct','word_ready','team_end','timeout','finish','camera_lost') or str(issue).startswith('letter_retry_')
        def valid():
            with self.lock:
                if self.pending or not self.character_enabled or self.stop.is_set() or token != self.version or (self.busy and issue in ('recorded','complete')):
                    return False
                if self.game.state != expected_state: return False
                if not game_event and self.game.state != 'show_letters': return False
                if not game_event and issue not in ('recorded','complete'):
                    if not self.automatic or self.release or not self.adapter or not self.adapter.ready:
                        return False
                    current = getattr(self.adapter,'observation',None)
                    if self.clock()-getattr(self.adapter,'observation_time',0)>6: return False
                    if issue=='waiting':
                        if current not in ('steady','reading'): return False
                    elif current != issue and not (issue=='unclear' and current=='steady'): return False
                return True
        def deliver(line,path,gesture):
            def started():
                with self.lock:
                    if valid():
                        self.coach_wait_until = 0
                        self.capture_epoch += 1
                        self.caption = line
                        self.last_coach_line = line
                        self.event('coach')
            with self.lock:
                if not valid(): return
                self.caption = line
                self.last_coach_line = line
                self.robot.speak(path,'voice_only' if self.busy else gesture,valid,started)
        if not valid(): return False
        accepted = self.coach.request(issue,valid,deliver,context={'attempt':self.game.error_count,'round_number':self.round_id})
        if accepted:
            self.coach_wait_until = self.clock()+(10 if game_event else 3.5)
        return accepted

    def effect(self):
        if self.game.effect=='intro' and not self.competition.active['started']:
            self.robot.perform('intro_sound')
        if self.coach and self.coach.use_llm and self.character_enabled:
            cue = {'success':'success','timeout':'team_end','finish':'team_end',
                   'uncertain':'unclear','uncertain_letter':'unclear'}.get(self.game.effect)
            if self.game.effect=='intro':cue='new_word' if self.competition.active['started'] else 'intro'
            if cue and self.offer_coaching(cue):return
        self.robot.perform(self.game.effect,self.game.word,self.game.error_count)

    def start_word(self, word=None):
        if self.competition.active['finished']:raise ValueError('Select the next team to begin another turn.')
        available=[w for w in self.game.config['word_bank'] if w not in self.competition.active['words'].values()]
        if not available:
            self.finish_team();return
        word=word or random.choice(available)
        if word not in available:raise ValueError('That word has already scored for this team.')
        self.version+=1;self.round_id+=1;self.word_key=uuid.uuid4().hex
        self.game.reset();self.game.start(word,self.competition.deadline)
        self.auto_next_at=None;self.awaiting_wand=False;self.pending=None;self.release=False;self.last_detection=None
        self.automatic=self.source!='manual';self.next_capture=0;self.reveal_until=self.clock()+2
        self.caption='Another word to restore my magic. We’ll work through it together.'
        self.feedback='The word is shared on both screens. Only matching letters advance.'
        self.letter_coach_issue=None
        self.effect();self.event('draw',intro=not self.competition.active['started'])

    def finish_team(self):
        self.competition.finish();self.auto_next_at=None;self.awaiting_wand=False;self.pending=None;self.automatic=False
        self.game.state='review';self.game.effect='timeout';self.version+=1
        self.caption='Session complete!'
        self.feedback='Team turn complete. Select the next team in Team setup.'
        self.offer_coaching('team_end');self.event('team_finished')

    def end_session(self):
        """Operator ends everything at once: no closing line, straight back to the start."""
        self.version+=1;self.round_id+=1  # Invalidates queued or still-generating speech.
        if hasattr(self.robot,'interrupt'):self.robot.interrupt()
        self.competition.reset();self.game.reset()
        self.pending=None;self.release=False;self.auto_next_at=None;self.awaiting_wand=False
        self.last_detection=None;self.letter_coach_issue=None
        self.coach_wait_until=self.reveal_until=self.ack_until=self.next_capture=0
        self.automatic=self.source!='manual';self.notice=''
        self.feedback='Open the student screen to draw a spell.'
        self.caption='I’m Pip, a wizard with scrambled magic. Will you help me restore it?'
        self.event('reset')

    def tick(self):
        if (self.adapter and not self.adapter.ready and self.automatic
            and any(term in self.adapter.status.lower() for term in ('error:','stopped'))):
            self.automatic=False;self.version+=1;self.notice=self.adapter.status
            self.feedback='Reading paused. Check the camera/model, then Reconnect camera.'
            if self.game.state=='show_letters':self.offer_coaching('camera_lost')
        if self.competition.tick():
            self.auto_next_at=None;self.awaiting_wand=False;self.pending=None;self.automatic=False
            self.game.state='review';self.game.effect='timeout';self.version+=1
            self.caption='Time is up!'
            self.feedback='Team turn finished. Select the next team.'
            self.offer_coaching('team_end');self.event('team_finished')
            return
        if (self.game.state=='show_letters' and self.competition.deadline is None
            and not self.competition.active['finished'] and self.clock()>=max(self.reveal_until,self.coach_wait_until)
            and not getattr(self.robot,'is_busy',False)
            and (self.source=='manual' or self.adapter and self.adapter.ready)):
            self.competition.start();self.game.deadline=self.competition.deadline
            self.event('team_started')
        if (self.auto_next_at is not None and self.clock()>=max(self.auto_next_at,self.coach_wait_until)
            and not self.competition.active['finished'] and not getattr(self.robot,'is_busy',False)):
            self.start_word()

    def record(self, letter, origin, confidence=None):
        self.tick()
        if self.competition.active['finished']:raise ValueError('This team’s time has ended.')
        if self.competition.deadline is None:
            if self.clock()<max(self.reveal_until,self.coach_wait_until) or getattr(self.robot,'is_busy',False):
                raise ValueError('Wait for Pip to finish the introduction.')
            self.competition.start();self.game.deadline=self.competition.deadline
        accepted=self.game.letter(letter)
        self.version+=1;self.pending=None;self.release=self.source!='manual'
        self.last_detection={'letter':letter,'origin':origin,'confidence':confidence,'accepted':accepted,
                             'latency_ms':getattr(self.adapter,'latency_ms',None)}
        self.ack_until=self.clock()+.5
        self.feedback=self.caption=self.game.message
        if not accepted:
            self.letter_coach_issue='letter_retry_'+self.game.last_attempt['expected']
            self.feedback=self.caption=retry_guidance(self.game.last_attempt['expected'],self.game.error_count)
            self.robot.perform('letter_retry');self.event('letter_retry',position=len(self.game.letters))
        elif self.game.state=='review':
            self.robot.perform('ack',self.game.word);self.event('letter',count=len(self.game.letters))
            if self.competition.award(self.word_key,self.game.word):
                self.awaiting_wand=True;self.auto_next_at=None
                self.caption=self.feedback='The word is ready! Point your wand at the tree to release my magic.'
                if self.coach and self.character_enabled:self.offer_coaching('word_ready')
                self.event('word_ready')
            else:self.finish_team()
            self.letter_coach_issue=None
        else:
            self.letter_coach_issue='letter_correct'
            self.robot.perform('ack',self.game.word);self.event('letter',count=len(self.game.letters))

    def undo_letter(self):
        if self.competition.active['finished']:raise ValueError('This team’s turn has ended.')
        self.game.undo();self.competition.revoke(self.word_key);self.auto_next_at=None;self.awaiting_wand=False
        self.pending=None;self.release=self.source!='manual';self.letter_coach_issue=None;self.last_detection=None
        self.caption=self.feedback=self.game.message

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
            if student and action not in ('draw',):
                raise ValueError('Use the operator screen for this control.')
            self.version += 1
            if action in ('draw','start'):
                if self.game.state!='ready':raise ValueError('The team’s words advance automatically.')
                self.start_word(data.get('word') if action=='start' else None)
            elif action == 'cast_spell':
                if not self.awaiting_wand or self.competition.active['finished']:
                    raise ValueError('Complete the word before casting its spell.')
                self.awaiting_wand=False;self.auto_next_at=self.clock()+6
                self.caption=self.feedback='Your wand is releasing the tree’s magic! Thank you for helping me!'
                self.robot.perform('cast',self.game.word)
                if self.coach and self.character_enabled:self.offer_coaching('success')
                self.event('success')
            elif action == 'override_correct':
                if self.game.state!='show_letters' or len(self.game.letters)>=len(self.game.word):
                    raise ValueError('There is no current sign to override.')
                self.record(self.game.word[len(self.game.letters)],'operator override')
            elif action == 'letter':
                self.record(data.get('letter', '').strip().upper(), 'manual')
            elif action == 'confirm_incorrect':
                if not self.pending or self.pending.get('kind')!='mismatch':
                    raise ValueError('No suspected mismatch is waiting for review.')
                self.record(self.pending['letter'],'operator-confirmed mismatch',self.pending['confidence'])
            elif action == 'rescan':
                if not self.pending:raise ValueError('No reading is waiting for review.')
                self.pending=None;self.letter_coach_issue=None;self.coach_wait_until=0
                self.next_capture=0;self.ack_until=0;self.release=False
                self.caption='Let’s take another look at that sign.'
                self.feedback='Reading again. No mistake recorded.'
            elif action == 'accept_letter':
                if not self.pending:
                    raise ValueError('No letter is waiting for confirmation.')
                if self.pending.get('kind')=='mismatch':
                    raise ValueError('Confirm the mismatch explicitly or mark the student’s sign correct.')
                self.record(self.pending['letter'], self.recognizer, self.pending['confidence'])
            elif action == 'replace':
                letter=data.get('letter','').strip().upper()
                if len(letter)!=1 or letter not in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ':raise ValueError('Enter one A–Z letter.')
                self.undo_letter();self.record(letter,'manual correction')
            elif action=='undo':self.undo_letter()
            elif action == 'toggle_auto':
                self.automatic = not self.automatic
                self.feedback = 'Reading resumed.' if self.automatic else 'Reading paused. You can correct the sequence.'
            elif action == 'toggle_feedback':
                self.character_enabled=not self.character_enabled
                self.coach_wait_until=0
                self.feedback='Spoken guidance resumed.' if self.character_enabled else 'Spoken guidance paused. Manual correction remains available.'
            elif action == 'toggle_review':
                self.auto_accept = not self.auto_accept
                if self.auto_accept and self.pending and self.pending.get('kind')!='mismatch':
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
            elif action=='select_team':
                if self.game.state!='ready' and not self.competition.active['finished']:raise ValueError('End this team’s turn before switching.')
                self.competition.select(data.get('team_id'))
                self.game.reset();self.pending=None;self.release=False;self.auto_next_at=None
                self.caption='Your team is ready. Open the chest when everyone is ready.'
                self.feedback='Team selected. The timer starts after Pip’s introduction.'
                self.last_detection=None;self.coach_wait_until=0;self.event('team_selected')
            elif action=='rename_team':
                if self.game.state!='ready':raise ValueError('Rename the team before opening the chest.')
                self.competition.rename(data.get('name',''))
            elif action=='add_team':self.competition.add(data.get('name',''))
            elif action=='end_team':self.end_session()
            elif action=='reset_match':
                self.competition.reset();self.game.reset();self.pending=None;self.release=False
                self.auto_next_at=None;self.awaiting_wand=False;self.last_detection=None;self.coach_wait_until=0
                self.caption='I’m Pip, a wizard with scrambled magic. Will you help me restore it?'
                self.feedback='All team scores and timers reset.';self.event('reset')
            else:
                raise ValueError('Unknown control.')
            self.notice = ''
            self.requests.append(request_id)
            if action in ('letter','override_correct','confirm_incorrect','accept_letter','replace','toggle_review') and self.letter_coach_issue:
                self.offer_coaching(self.letter_coach_issue)

    def snapshot(self, *, student=False):
        with self.lock:
            self.tick()
            game = self.game
            competition = self.competition.snapshot()
            complete = game.state == 'show_letters' and len(game.letters) == len(game.word)
            reveal = self.clock() < self.reveal_until
            speaking = bool(getattr(self.robot, 'is_busy', False))
            if competition['finished']:phase='team_finished'
            elif self.awaiting_wand:phase='awaiting_wand'
            elif self.auto_next_at is not None:phase='word_complete'
            elif game.state == 'ready': phase = 'ready'
            elif reveal: phase = 'revealing'
            elif game.state != 'show_letters': phase = game.state
            elif complete: phase = 'cast'
            elif not self.automatic and self.source!='manual': phase = 'paused'
            elif self.pending: phase = 'confirm'
            elif self.release: phase = 'lower_hand'
            elif speaking: phase = 'speaking'
            elif self.clock() < self.coach_wait_until: phase = 'thinking'
            elif self.clock() < self.ack_until: phase = 'acknowledging'
            elif self.source!='manual' and (not self.adapter or not self.adapter.ready): phase = 'connecting'
            else: phase = 'watching'
            result = {'version': self.version, 'round_id': self.round_id, 'state': game.state,
                      'phase': phase, 'word': '' if game.state == 'ready' else game.word,
                      'count': len(game.letters), 'total': len(game.word), 'remaining': competition['remaining'], 'competition':competition,
                      'last_attempt':game.last_attempt, 'error_count':game.error_count,
                      'caption': self.caption, 'character_name': 'Pip', 'event_id': self.event_id,
                      'events': list(self.events)[-10:], 'success': game.effect == 'success'}
            if not student:
                result.update(letters=''.join(game.letters), pending=self.pending,
                              last_detection=self.last_detection, feedback=self.feedback,
                              automatic=self.automatic, auto_accept=self.auto_accept, feedback_enabled=self.character_enabled,
                              camera_status=self.adapter.status if self.adapter else 'Camera recognition is off.',
                              camera_ready=bool(self.adapter and self.adapter.ready),
                              recognizer=self.recognizer, source=self.source, recognition_model=self.recognition_model if self.recognizer=='openai' else None,
                              deployment=getattr(self.robot, 'deployment_label', 'Rehearsal'),
                              audio=getattr(self.robot, 'audio_output', 'laptop'),
                              notice=self.notice or self.robot.error,
                              reconnecting=self.reconnecting,
                              character_name='Pip', coach_status=self.coach.status if self.coach else 'Character off',
                              coach_line=self.last_coach_line, observation=getattr(self.adapter,'observation',None),
                              words=list(game.config['word_bank']))
            return result

    def cycle(self):
        """One capture/release in flight. Operator changes invalidate its token."""
        with self.lock:
            self.tick()
            if (self.busy or not self.automatic or not self.adapter or not self.adapter.ready
                or self.game.state != 'show_letters' or self.pending
                or len(self.game.letters) >= len(self.game.word)
                or (not self.release and (self.clock() < max(self.reveal_until, self.ack_until)
                or self.clock() < max(self.next_capture,self.coach_wait_until)
                or getattr(self.robot, 'is_busy', False)))):
                return
            self.busy = True
            token, adapter, releasing = self.version, self.adapter, self.release
            capture_epoch = self.capture_epoch
            self.feedback = 'Lower the hand briefly.' if releasing else 'Watching for one steady hand…'
        try:
            result = adapter.wait_release() if releasing else adapter.capture_letter(self.game.config['hold_seconds'])
            with self.lock:
                self.tick()
                if token != self.version or (not releasing and capture_epoch != self.capture_epoch):
                    return
                if releasing:
                    if result:
                        self.release = False
                        self.feedback = 'Ready. Show the sign for the current slot.'
                else:
                    letter, confidence = result
                    if letter:
                        expected=self.game.word[len(self.game.letters)]
                        if self.auto_accept and letter==expected:
                            self.record(letter,self.recognizer,confidence)
                        else:
                            self.pending={'letter':letter,'confidence':confidence,
                                          'kind':'mismatch' if letter!=expected else 'reading',
                                          'expected':expected}
                            self.version+=1;self.letter_coach_issue=None;self.coach_wait_until=0
                            self.feedback='Check the student’s sign before any corrective feedback.'
                            self.caption='My spell book needs a quick check. One moment.'
                            self.event('operator_review')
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
                if (token == self.version and not releasing and self.automatic
                    and self.game.state == 'show_letters' and not self.release
                    and not self.pending and self.adapter and self.adapter.ready):
                    issue = getattr(self.adapter,'observation',None)
                    if self.clock()-getattr(self.adapter,'observation_time',0) <= 3:
                        self.offer_coaching(issue)
                elif token != self.version and self.release and self.game.state=='show_letters' and self.letter_coach_issue:
                    self.offer_coaching(self.letter_coach_issue)

    def interaction_loop(self):
        while not self.stop.wait(.25):
            with self.lock:
                self.tick()
                if hasattr(self.robot,'set_idle'):
                    self.robot.set_idle(True)  # Idle antenna sway never stops; gestures pre-empt it.
                if (not self.coach or not self.automatic or not self.adapter or not self.adapter.ready
                    or self.game.state!='show_letters' or self.pending or self.release
                    or len(self.game.letters)>=len(self.game.word)
                    or self.clock()<max(self.reveal_until,self.ack_until)
                    or getattr(self.robot,'is_busy',False)):
                    continue
                now=self.clock()
                issue=getattr(self.adapter,'observation',None)
                if issue != self.previous_observation:
                    self.previous_observation=issue
                    self.observation_since=now
                fresh=now-getattr(self.adapter,'observation_time',0)<=6
                if not fresh: continue
                if now-self.last_listening_sound>=5:
                    self.robot.perform('listening')
                    self.event('listening')
                    self.last_listening_sound=now
                if now-self.observation_since>=2:
                    if issue in ('no_hand','multiple_hands','too_small','clipped','moving','unclear'):
                        self.offer_coaching(issue)
                    elif now-self.observation_since>=4 and issue in ('steady','reading'):
                        self.offer_coaching('waiting')

    def run(self):
        while not self.stop.wait(.1):
            self.cycle()
