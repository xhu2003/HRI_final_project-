import json
import threading
import unittest
import wave
from pathlib import Path
from unittest.mock import patch
from session import Session
from robot import Robot
from test_session import CONFIG,FakeRobot

BASE=Path(__file__).parents[1]
class MagicCueTest(unittest.TestCase):
    def setUp(self):
        self.now=0;self.serial=0;self.robot=FakeRobot()
        self.s=Session(CONFIG,self.robot,source='manual',clock=lambda:self.now)
    def action(self,name,**fields):
        self.serial+=1;self.s.action(dict(action=name,request_id=str(self.serial),version=self.s.version,**fields))
    def complete(self):
        self.action('start',word='HEATS');self.now=3;self.s.tick()
        for letter in 'HEATS':self.action('letter',letter=letter)
    def test_edited_durations_and_format(self):
        for name,seconds in [('letter',2),('wand',5.88),('intro',3)]:
            with wave.open(str(BASE/'sounds'/('magic_'+name+'.wav'))) as clip:
                self.assertEqual(clip.getnchannels(),1);self.assertEqual(clip.getsampwidth(),2)
                self.assertEqual(clip.getframerate(),24000)
                self.assertAlmostEqual(clip.getnframes()/clip.getframerate(),seconds,places=2)
    def test_no_wand_sound_or_next_word_before_trigger(self):
        self.complete()
        self.assertEqual(self.robot.effects.count(('ack','HEATS')),5)
        self.assertNotIn(('cast','HEATS'),self.robot.effects)
        self.now+=15;self.s.tick()
        self.assertEqual(self.s.snapshot()['phase'],'awaiting_wand')
        deadline=self.s.competition.deadline
        self.action('cast_spell');self.assertIn(('cast','HEATS'),self.robot.effects)
        self.assertEqual(self.s.competition.snapshot()['score'],1)
        self.now+=7;self.s.tick()
        self.assertNotEqual(self.s.game.word,'HEATS');self.assertEqual(self.s.competition.deadline,deadline)
    def test_cannot_cast_twice_or_before_completion(self):
        self.action('start',word='HEATS');self.now=3
        with self.assertRaises(ValueError):self.action('cast_spell')
        for letter in 'HEATS':self.action('letter',letter=letter)
        self.action('cast_spell')
        with self.assertRaises(ValueError):self.action('cast_spell')
        self.assertEqual(self.robot.effects.count(('cast','HEATS')),1)
    def test_undo_cancels_wand_and_retracts_word(self):
        self.complete();self.action('undo')
        self.assertFalse(self.s.awaiting_wand)
        self.assertEqual(self.s.competition.snapshot()['score'],0)
        with self.assertRaises(ValueError):self.action('cast_spell')
    def test_intro_chime_is_only_for_first_word_of_session(self):
        self.complete();self.action('cast_spell');self.now+=7;self.s.tick()
        self.assertEqual(self.robot.effects.count(('intro_sound',)),1)
    def test_wand_movement_starts_before_audio_finishes(self):
        audio_started=threading.Event();movement=threading.Event();release=threading.Event()
        with patch('robot.make_sounds'),patch.object(Robot,'_prepare_dialogue'),patch('robot.threading.Thread.start'):
            robot=Robot(enabled=False,transport='rest',audio_output='laptop')
        robot.enabled=True
        robot.cut.wait=lambda timeout=None:False
        def play(command,**kwargs):
            self.assertEqual(Path(command[-1]).name,'magic_wand.wav')
            audio_started.set()
            player=__import__('unittest').mock.MagicMock()
            player.wait.side_effect=lambda:release.wait(2) and 0
            player.poll.return_value=None
            return player
        def move(*args,**kwargs):movement.set();return __import__('unittest').mock.MagicMock()
        with patch('robot.shutil.which',return_value='/usr/bin/afplay'),patch('robot.subprocess.Popen',side_effect=play),patch('robot.urlopen',side_effect=move),patch('robot.time.sleep'):
            worker=threading.Thread(target=robot._worker,daemon=True);worker.start()
            try:
                robot.perform('cast','HEATS')
                self.assertTrue(audio_started.wait(1));self.assertTrue(movement.wait(1))
                self.assertTrue(robot.is_busy)
            finally:
                release.set();robot.events.join();robot.close();worker.join(2)
