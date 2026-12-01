import unittest
from types import SimpleNamespace
from unittest.mock import patch
from test_session import CONFIG,FakeRobot
from session import Session
from recognition import SignspellAdapter

class MismatchReviewTest(unittest.TestCase):
    def setUp(self):
        self.now=0;self.serial=0;self.robot=FakeRobot()
        self.adapter=SimpleNamespace(ready=True,status='Ready',latency_ms=100,
                                     capture_letter=lambda seconds:('S',None))
        self.s=Session(CONFIG,self.robot,self.adapter,source='reachy',recognizer='openai',clock=lambda:self.now)
        self.action('start',word='HEATS');self.now=3
    def action(self,name,**fields):
        self.serial+=1
        self.s.action(dict(action=name,version=self.s.version,request_id=str(self.serial),**fields))
    def suspect(self):
        self.s.cycle()
        self.assertEqual(self.s.pending['kind'],'mismatch')
    def test_suspected_mismatch_has_no_grade_sound_or_correction(self):
        self.suspect()
        self.assertFalse(self.s.game.letters);self.assertEqual(self.s.game.error_count,0)
        self.assertIsNone(self.s.game.last_attempt)
        self.assertNotIn(('letter_retry',),self.robot.effects)
        self.assertNotIn('index',self.s.snapshot(student=True)['caption'])
        self.assertNotIn('pending',self.s.snapshot(student=True))
        self.assertEqual(self.s.snapshot()['phase'],'confirm')
        self.assertFalse(self.s.offer_coaching('letter_retry_H'))
        self.s.cycle();self.assertEqual(self.s.game.error_count,0)
    def test_operator_confirmed_incorrect_teaches_and_keeps_slot(self):
        self.suspect();self.action('confirm_incorrect')
        self.assertEqual(self.s.game.error_count,1);self.assertFalse(self.s.game.letters)
        self.assertIn('index and middle',self.s.caption)
        self.assertEqual(self.s.letter_coach_issue,'letter_retry_H')
        self.assertIn(('letter_retry',),self.robot.effects)
    def test_operator_correct_override_has_no_negative_feedback(self):
        self.suspect();self.action('override_correct')
        self.assertEqual(self.s.game.letters,['H']);self.assertEqual(self.s.game.error_count,0)
        self.assertEqual(self.s.letter_coach_issue,'letter_correct')
        self.assertNotIn(('letter_retry',),self.robot.effects)
    def test_matching_sign_advances_without_review(self):
        self.adapter.capture_letter=lambda seconds:('H',None)
        self.s.cycle()
        self.assertEqual(self.s.game.letters,['H']);self.assertIsNone(self.s.pending)
        self.assertEqual(self.s.letter_coach_issue,'letter_correct')
    def test_rescan_and_mode_toggle_cannot_silently_grade_a_mismatch(self):
        self.suspect();self.action('toggle_review');self.action('toggle_review')
        self.assertIsNotNone(self.s.pending);self.assertEqual(self.s.game.error_count,0)
        with self.assertRaises(ValueError):self.action('accept_letter')
        self.action('rescan');self.assertIsNone(self.s.pending)
        self.assertEqual(self.s.game.error_count,0)
        self.adapter.capture_letter=lambda seconds:('H',None)
        self.s.cycle();self.assertEqual(self.s.game.letters,['H'])
    def test_review_cancels_queued_coaching(self):
        jobs=[]
        self.s.coach=SimpleNamespace(request=lambda issue,valid,deliver,**kw:jobs.append(valid) or True)
        self.s.offer_coaching('letter_correct');self.assertTrue(jobs[0]())
        self.s.coach_wait_until=0;self.suspect()
        self.assertFalse(jobs[0]())
    def test_release_runs_during_praise_but_new_detection_waits(self):
        self.action('letter',letter='H');self.robot.is_busy=True
        def release():self.s.capture_epoch+=1;return True
        self.adapter.wait_release=release
        self.adapter.capture_letter=lambda seconds:self.fail('New recognition must wait for speech')
        self.s.cycle();self.assertFalse(self.s.release)
        self.s.cycle();self.assertEqual(self.s.game.letters,['H'])
    def test_expiry_during_operator_review_does_not_count_error(self):
        self.suspect();self.now=400;self.s.tick()
        self.assertIsNone(self.s.pending)
        self.assertEqual(self.s.game.error_count,0)
        with self.assertRaises(ValueError):self.action('confirm_incorrect')
    def test_student_cannot_confirm_a_mismatch(self):
        self.suspect()
        with self.assertRaises(ValueError):
            self.s.action(dict(action='confirm_incorrect',version=self.s.version,request_id='student'),student=True)
        self.assertEqual(self.s.game.error_count,0)

class ReleaseTest(unittest.TestCase):
    def test_brief_clear_interval_releases_before_old_quarter_second(self):
        adapter=SignspellAdapter.__new__(SignspellAdapter);now=[0]
        adapter.recognizer=SimpleNamespace(hand_count=0,_sequence=['old'],process=lambda frame:SimpleNamespace(right_hand_landmarks=None))
        def frame():now[0]+=.06;return None
        adapter.read_frame=frame
        with patch('recognition.time.monotonic',side_effect=lambda:now[0]):
            self.assertTrue(adapter.wait_release())
        self.assertLess(now[0],.25)
        self.assertGreaterEqual(now[0],.10)
        self.assertFalse(adapter.recognizer._sequence)
