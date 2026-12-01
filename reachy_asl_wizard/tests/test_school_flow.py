import unittest
from types import SimpleNamespace
from unittest.mock import patch
from session import Session
from character import character_line,CUES
from test_session import CONFIG,FakeRobot
from pathlib import Path

class SchoolFlowTest(unittest.TestCase):
    def setUp(self):
        self.now=0
        self.robot=FakeRobot()
        self.session=Session(CONFIG,self.robot,source='manual',clock=lambda:self.now)
        self.serial=0
    def action(self,name,**fields):
        self.serial+=1
        self.session.action(dict(action=name,request_id=str(self.serial),version=self.session.version,**fields))
    def start(self):
        self.action('start',word='HEATS');self.now=3;self.session.tick()
    def test_shared_five_minute_deadline_on_both_views(self):
        self.start()
        for elapsed in (0,18,299,300):
            self.now=3+elapsed
            operator=self.session.snapshot();student=self.session.snapshot(student=True)
            self.assertEqual(operator['remaining'],max(0,300-elapsed))
            self.assertEqual(operator['remaining'],student['remaining'])
        self.assertTrue(student['competition']['finished'])
    def test_no_haters_and_no_student_leaderboard(self):
        self.assertNotIn('HATERS',CONFIG['word_bank'])
        self.assertEqual(len(CONFIG['word_bank']),9)
        html=(Path(__file__).parents[1]/'web/student.html').read_text()
        self.assertNotIn('id="leaderboard"',html)
        self.assertNotIn('id="student-score"',html)
    def test_wrong_letter_has_specific_tip_until_manual_override(self):
        self.start();self.action('letter',letter='S')
        self.assertEqual(self.session.game.letters,[])
        self.assertIn('index and middle',self.session.caption)
        first=self.session.caption
        self.action('letter',letter='S')
        self.assertNotEqual(first,self.session.caption)
        self.action('letter',letter='H')
        self.assertEqual(self.session.game.letters,['H'])
    def test_feedback_pause_cancels_queued_guidance(self):
        self.start();jobs=[]
        self.session.coach=SimpleNamespace(status='Ready',request=lambda issue,valid,deliver,**kw:jobs.append(valid) or True)
        self.session.offer_coaching('letter_retry_H')
        self.assertTrue(jobs[0]())
        self.action('toggle_feedback')
        self.assertFalse(jobs[0]())
        self.assertFalse(self.session.offer_coaching('letter_retry_H'))
        self.assertFalse(self.session.snapshot()['feedback_enabled'])
        self.action('letter',letter='H')
        self.assertEqual(self.session.game.letters,['H'])
    def test_word_sound_and_wand_celebration_then_next_word_same_clock(self):
        self.start();deadline=self.session.competition.deadline
        for letter in 'HEATS':self.action('letter',letter=letter)
        self.assertIn('Point your wand',self.session.caption)
        self.assertEqual(self.robot.effects.count(('success','HEATS')),1)
        self.assertEqual(self.session.competition.snapshot()['score'],1)
        self.now+=5;self.session.tick()
        self.assertEqual(self.session.snapshot()['phase'],'word_complete')
        self.now+=2;self.session.tick()
        self.assertEqual(self.session.game.state,'show_letters')
        self.assertEqual(self.session.competition.deadline,deadline)
    def test_fantasy_nicknames_rejected(self):
        with patch('character.response_json',return_value={'line':'Nice work, firefly!' }):
            self.assertEqual(character_line('letter_correct'),CUES['letter_correct'][2])
    def test_retry_tip_is_reference_guidance_not_llm_diagnosis(self):
        with patch('character.response_json') as api:
            line=character_line('letter_retry_L',context={'attempt':1})
            self.assertIn('thumb and index',line)
            api.assert_not_called()
