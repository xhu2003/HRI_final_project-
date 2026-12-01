import json
import math
import unittest
from unittest.mock import patch
from robot import Robot
from session import Session
from test_session import CONFIG,FakeRobot
from types import SimpleNamespace

class IdleMotionTest(unittest.TestCase):
    def setUp(self):
        self.now=0
        with patch('robot.make_sounds'),patch.object(Robot,'_prepare_dialogue'),patch('robot.threading.Thread.start'):
            self.robot=Robot(enabled=False,transport='rest')
        self.robot.enabled=True
    def tearDown(self):self.robot.close()
    def test_small_smooth_six_second_cycle_without_queued_events(self):
        targets=[]
        with patch('robot.time.monotonic',side_effect=lambda:self.now),patch('robot.urlopen') as request:
            self.robot.set_idle(True)
            for moment in (1.5,3.,4.5,6.):
                self.now=moment;self.robot._idle_step()
                targets.append(json.loads(request.call_args.args[0].data))
            self.assertAlmostEqual(targets[1]['head_pose']['pitch'],math.radians(1.5))
            self.assertAlmostEqual(targets[-1]['head_pose']['pitch'],0)
            for target in targets:
                self.assertLessEqual(abs(target['head_pose']['pitch']),math.radians(1.5))
                self.assertLessEqual(max(map(abs,target['antennas'])),.05)
                self.assertEqual(target['duration'],.5)
            self.assertEqual(self.robot.events.unfinished_tasks,0)
    def test_queued_speech_and_disabled_idle_prevent_motion(self):
        with patch('robot.time.monotonic',side_effect=lambda:self.now),patch('robot.urlopen') as request:
            self.robot.set_idle(True);self.now=1
            self.robot.events.put(('ack',None,0));self.robot._idle_step()
            request.assert_not_called()
            self.robot.events.get_nowait();self.robot.events.task_done()
            self.robot.set_idle(False);self.robot._idle_step();request.assert_not_called()
    def test_last_target_settles_before_camera_can_start(self):
        with patch('robot.time.monotonic',side_effect=lambda:self.now),patch('robot.urlopen'):
            self.robot.set_idle(True);self.now=1;self.robot._idle_step()
            self.robot.set_idle(False)
            self.assertTrue(self.robot.is_busy)
            self.now=1.6;self.assertFalse(self.robot.is_busy)
    def test_motion_failure_disables_breathing_without_repeated_requests(self):
        with patch('robot.time.monotonic',side_effect=lambda:self.now),patch('robot.urlopen',side_effect=OSError('offline')) as request:
            self.robot.set_idle(True);self.now=1;self.robot._idle_step()
            self.assertTrue(self.robot.idle_failed)
            self.now=3;self.robot.set_idle(True);self.robot._idle_step()
            self.assertEqual(request.call_count,1)
            self.assertFalse(self.robot.idle_enabled)
    def test_manual_rehearsal_never_moves_hardware(self):
        self.robot.enabled=False
        with patch('robot.urlopen') as request:
            self.robot.set_idle(True);self.robot._idle_step()
            self.assertFalse(self.robot.idle_enabled);request.assert_not_called()
    def test_session_enables_only_at_rest_and_stops_on_word_start(self):
        robot=FakeRobot();calls=[];robot.set_idle=calls.append
        s=Session(CONFIG,robot,source='manual',clock=lambda:10)
        def once():
            waits=iter([False,True])
            s.stop=SimpleNamespace(wait=lambda seconds:next(waits))
            s.interaction_loop()
        once();self.assertTrue(calls[-1])
        s.start_word('HEATS');self.assertFalse(calls[-1])
        once();self.assertFalse(calls[-1])
        s.competition.finish();once();self.assertTrue(calls[-1])
