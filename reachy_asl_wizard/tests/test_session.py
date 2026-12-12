import copy
import json
import sys
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from session import Session
from openai_vision import classify, PROMPT

CONFIG = json.loads((Path(__file__).resolve().parents[1] / 'config.json').read_text())


class FakeRobot:
    error = ''
    is_busy = False
    def __init__(self): self.effects = []
    def perform(self, *args): self.effects.append(args)


class SessionTest(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.robot = FakeRobot()
        self.adapter = SimpleNamespace(ready=True, status='Ready', latency_ms=900)
        self.session = Session(copy.deepcopy(CONFIG), self.robot, self.adapter,
                               source='webcam', clock=lambda: self.now)
        self.serial = 0

    def action(self, action, **fields):
        self.serial += 1
        self.session.action({'action': action, 'version': self.session.version,
                             'request_id': str(self.serial), **fields})

    def start(self, word='HEATS'):
        self.action('start', word=word)
        self.now += 3

    def test_draw_shared_idempotent_and_team_clock(self):
        data={'action':'draw','request_id':'draw','version':self.session.version}
        self.session.action(data,student=True)
        version=self.session.version
        self.session.action(data,student=True)
        self.assertEqual(self.session.version,version)
        operator=self.session.snapshot();student=self.session.snapshot(student=True)
        self.assertEqual(operator['word'],student['word'])
        self.assertEqual(operator['competition'],student['competition'])
        self.assertFalse(operator['competition']['started'])

    def test_automatic_accept_without_operator_and_release_gate(self):
        self.start()
        self.adapter.capture_letter = lambda seconds: ('H', None)
        self.session.cycle()
        self.assertEqual(self.session.game.letters, ['H'])
        self.assertTrue(self.session.release)
        self.now += 1
        self.adapter.wait_release = lambda: False
        self.session.cycle()
        self.assertEqual(self.session.game.letters, ['H'])
        self.adapter.wait_release = lambda: True
        self.session.cycle()
        self.assertFalse(self.session.release)
        self.adapter.capture_letter = lambda seconds: ('E', None)
        self.session.cycle()
        self.assertEqual(self.session.game.letters, ['H', 'E'])
        self.assertIn(('ack', 'HEATS'), self.robot.effects)

    def test_review_mode_does_not_record_until_accepted(self):
        self.start()
        self.session.auto_accept = False
        self.adapter.capture_letter = lambda seconds: ('H', .9)
        self.session.cycle()
        self.assertFalse(self.session.game.letters)
        self.action('accept_letter')
        self.assertEqual(self.session.game.letters, ['H'])

    def test_stale_result_discarded_after_manual_intervention(self):
        self.start()
        started, finish = threading.Event(), threading.Event()
        def capture(seconds):
            started.set(); finish.wait(2)
            return 'E', None
        self.adapter.capture_letter = capture
        thread = threading.Thread(target=self.session.cycle)
        thread.start(); self.assertTrue(started.wait(1))
        self.action('letter', letter='H')
        finish.set(); thread.join(2)
        self.assertEqual(self.session.game.letters, ['H'])

    def test_stale_manual_edit_rejected(self):
        self.start()
        version = self.session.version
        self.action('letter', letter='H')
        with self.assertRaises(ValueError):
            self.session.action({'action': 'replace', 'letter': 'E', 'request_id': 'old', 'version': version})
        self.assertEqual(self.session.game.letters, ['H'])

    def test_no_letter_on_unclear_and_pause_on_api_failure(self):
        self.start()
        self.adapter.capture_letter = lambda seconds: (None, None)
        self.session.cycle()
        self.assertFalse(self.session.game.letters)
        self.now += 2
        def fail(seconds): raise RuntimeError('Quota exhausted')
        self.adapter.capture_letter = fail
        self.session.cycle()
        self.assertFalse(self.session.automatic)
        self.assertFalse(self.session.game.letters)
        self.assertIn('Quota', self.session.notice)

    def test_robot_response_and_reveal_gate_capture(self):
        self.action('start', word='HEATS')
        def fail(seconds): self.fail('Capture should be gated')
        self.adapter.capture_letter = fail
        self.session.cycle()

        self.now += 3
        self.robot.is_busy = True
        self.session.cycle()

    def test_startup_camera_error_pauses_instead_of_waiting_forever(self):
        self.adapter.ready = False
        self.adapter.status = 'Recognition error: Camera unavailable'
        state = self.session.snapshot()
        self.assertFalse(state['automatic'])
        self.assertIn('Camera unavailable', state['notice'])

    def test_wrong_letter_stays_in_slot_until_correct(self):
        self.start()
        for letter in 'HEATT':self.action('letter',letter=letter)
        self.assertEqual(''.join(self.session.game.letters),'HEAT')
        self.assertEqual(self.session.game.state,'show_letters')
        self.assertEqual(self.session.competition.snapshot()['score'],0)
        self.action('letter',letter='S')
        self.assertEqual(self.session.game.effect,'success')
        self.assertEqual(self.session.competition.snapshot()['score'],1)

    def test_false_positive_undo_revokes_word_point(self):
        self.start()
        for letter in 'HEATS':self.action('letter',letter=letter)
        self.assertEqual(self.session.competition.snapshot()['score'],1)
        self.action('replace',letter='T')
        self.assertEqual(self.session.competition.snapshot()['score'],0)
        self.assertEqual(''.join(self.session.game.letters),'HEAT')
        self.action('letter',letter='S')
        self.assertEqual(self.session.competition.snapshot()['score'],1)

    def test_all_activity_letters_require_matching_before_advancing(self):
        for word in CONFIG['word_bank']:
            self.session=Session(copy.deepcopy(CONFIG),self.robot,self.adapter,source='webcam',clock=lambda:self.now)
            self.start(word)
            for index,expected in enumerate(word):
                self.action('letter',letter='A' if expected!='A' else 'E')
                self.assertEqual(len(self.session.game.letters),index)
                self.action('letter',letter=expected)
                self.assertEqual(len(self.session.game.letters),index+1)
            self.assertEqual(self.session.competition.snapshot()['score'],1)
            self.assertEqual(self.session.game.error_count,len(word))

    def test_auto_next_word_keeps_team_deadline(self):
        self.start()
        for letter in 'HEATS':self.action('letter',letter=letter)
        deadline=self.session.competition.deadline
        self.action('cast_spell')
        self.now+=7;self.session.tick()
        self.assertEqual(self.session.game.state,'show_letters')
        self.assertNotEqual(self.session.game.word,'HEATS')
        self.assertEqual(self.session.competition.deadline,deadline)
        self.assertEqual(self.session.snapshot()['competition']['score'],1)

    def test_team_timer_expires_between_words_without_extra_points(self):
        self.start()
        for letter in 'HEATS':self.action('letter',letter=letter)
        self.now=self.session.competition.deadline
        snapshot=self.session.snapshot()
        self.assertTrue(snapshot['competition']['finished'])
        self.assertEqual(snapshot['phase'],'team_finished')
        self.assertEqual(snapshot['competition']['score'],1)
        with self.assertRaises(ValueError):self.action('letter',letter='H')

    def test_timeout_during_inflight_capture_discards_it(self):
        self.start()
        def capture(seconds):
            self.now = 500
            return 'H', None
        self.adapter.capture_letter = capture
        self.session.cycle()
        self.assertEqual(self.session.game.state, 'review')
        self.assertFalse(self.session.game.letters)

    def test_student_cannot_correct_or_see_observed_letters(self):
        self.start()
        with self.assertRaises(ValueError):
            self.session.action({'action':'letter','letter':'H','version':self.session.version,'request_id':'student'},student=True)
        self.assertNotIn('letters', self.session.snapshot(student=True))
        self.assertNotIn('pending', self.session.snapshot(student=True))


class VisionTest(unittest.TestCase):
    def test_camera_protocol_ignores_sdk_diagnostics(self):
        from io import StringIO
        from recognition_worker import read_frame_reply
        self.assertEqual(read_frame_reply(StringIO('\nSDK startup message\n{"frame":"data"}\n')), {'frame':'data'})
        with self.assertRaises(RuntimeError):
            read_frame_reply(StringIO('diagnostic without a reply\n'))

    def test_prompt_contains_no_word_bank_or_expected_answer(self):
        for word in CONFIG['word_bank']:
            self.assertNotIn(word, PROMPT)
        with patch('openai_vision.response_json', return_value={'letter': 'H'}) as request:
            self.assertEqual(classify([b'one', b'two']), 'H')
            content = request.call_args.args[0]
            self.assertEqual(len(content), 3)
            self.assertEqual(content[1]['detail'], 'high')

    def test_unclear_and_invalid_labels(self):
        with patch('openai_vision.response_json', return_value={'letter': 'unclear'}):
            self.assertIsNone(classify([b'one']))
        with patch('openai_vision.response_json', return_value={'letter': 'Z'}):
            with self.assertRaises(RuntimeError): classify([b'one'])

    def test_response_payload_and_no_saved_state(self):
        import openai_vision
        body = {'status': 'completed', 'output': [{'content': [{'type': 'output_text', 'text': '{"letter":"H"}'}]}]}
        class Reply:
            def __enter__(self): return self
            def __exit__(self,*args): pass
            def read(self): return json.dumps(body).encode()
        with patch.dict('os.environ', {'OPENAI_API_KEY':'test-only'}), patch('openai_vision.urlopen', return_value=Reply()) as request:
            self.assertEqual(classify([b'one']), 'H')
            payload = json.loads(request.call_args.args[0].data)
            self.assertFalse(payload['store'])
            self.assertNotIn('previous_response_id', payload)
            self.assertEqual(payload['reasoning']['effort'], 'none')


if __name__ == '__main__': unittest.main()
