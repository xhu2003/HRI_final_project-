import json
import math
import threading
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
        self.robot.cut.wait=lambda timeout=None:False  # Gesture pauses are instant in tests.
    def tearDown(self):self.robot.close()
    def test_idle_sway_moves_only_antennas_slowly(self):
        targets=[]
        with patch('robot.time.monotonic',side_effect=lambda:self.now),patch('robot.urlopen') as request:
            self.robot.set_idle(True)
            for moment in (2.,4.,6.,8.):
                self.now=moment;self.robot._idle_step()
                targets.append(json.loads(request.call_args.args[0].data))
            self.assertAlmostEqual(targets[0]['target_antennas'][0],.3)
            self.assertAlmostEqual(targets[2]['target_antennas'][0],-.3)
            self.assertTrue(request.call_args.args[0].full_url.endswith('/api/move/set_target'))
            for target in targets:
                # Idle sends antenna targets only, so it can never move the head.
                self.assertEqual(set(target),{'target_antennas'})
                self.assertAlmostEqual(target['target_antennas'][0],-target['target_antennas'][1])
                self.assertLessEqual(max(map(abs,target['target_antennas'])),.3+1e-9)
    def test_idle_sway_continues_during_speech_but_yields_to_gestures(self):
        with patch('robot.time.monotonic',side_effect=lambda:self.now),patch('robot.urlopen') as request:
            self.robot.set_idle(True);self.now=1
            self.robot.events.put({'path':None,'gesture':'voice_only','valid':lambda:True,'on_start':lambda:None})
            self.robot._idle_step();self.assertEqual(request.call_count,1)
            self.robot.events.get_nowait();self.robot.events.task_done()
            self.robot.gesturing=True;self.now=2;self.robot._idle_step()
            self.assertEqual(request.call_count,1)
            self.robot.gesturing=False
            with self.robot.motion_lock:
                self.robot._idle_step()
            self.assertEqual(request.call_count,1)
            self.robot.set_idle(False);self.now=3;self.robot._idle_step()
            self.assertEqual(request.call_count,1)
    def test_idle_sway_does_not_block_camera_capture(self):
        with patch('robot.time.monotonic',side_effect=lambda:self.now),patch('robot.urlopen'):
            self.robot.set_idle(True);self.now=1;self.robot._idle_step()
            self.assertFalse(self.robot.is_busy)
            self.robot.gesturing=True;self.assertTrue(self.robot.is_busy)
    def test_motion_failure_backs_off_instead_of_flooding(self):
        with patch('robot.time.monotonic',side_effect=lambda:self.now),patch('robot.urlopen',side_effect=OSError('offline')) as request:
            self.robot.set_idle(True);self.now=1;self.robot._idle_step()
            self.assertTrue(self.robot.idle_failed)
            for moment in (2,5,8,10.9):
                self.now=moment;self.robot._idle_step()
            self.assertEqual(request.call_count,1)
            self.now=11.1;self.robot._idle_step()
            self.assertEqual(request.call_count,2)
    def test_manual_rehearsal_never_moves_hardware(self):
        self.robot.enabled=False
        with patch('robot.urlopen') as request:
            self.robot.set_idle(True);self.robot._idle_step()
            self.assertFalse(self.robot.idle_enabled);request.assert_not_called()
    def test_gestures_are_larger_than_idle_and_return_to_neutral(self):
        sent=[]
        self.robot.set_idle(True)
        self.robot.events.put(('success','HEATS',0));self.robot.closed.clear()
        def stop_after(request,timeout):
            sent.append(json.loads(request.data))
            class R:
                def __enter__(s):return s
                def __exit__(s,*a):self.robot.closed.set()if len(sent)>=5 else None
            return R()
        with patch('robot.urlopen',side_effect=stop_after),patch('robot.time.sleep'),patch.object(Robot,'_idle_step'):
            self.robot.audio_output='laptop'
            with patch('robot.subprocess.Popen'):self.robot._worker()
        heads=[t['head_pose'] for t in sent]
        self.assertGreaterEqual(max(abs(h['yaw']) for h in heads),math.radians(20))
        self.assertGreaterEqual(max(h['pitch'] for h in heads),math.radians(10))
        self.assertTrue(all(v==0 for v in sent[-1]['head_pose'].values()))
        self.assertEqual(sent[-1]['body_yaw'],0)
        self.assertFalse(self.robot.gesturing)
    def test_session_keeps_idle_sway_on_through_play(self):
        robot=FakeRobot();calls=[];robot.set_idle=calls.append
        s=Session(CONFIG,robot,source='manual',clock=lambda:10)
        def once():
            waits=iter([False,True])
            s.stop=SimpleNamespace(wait=lambda seconds:next(waits))
            s.interaction_loop()
        once();self.assertTrue(calls[-1])
        s.start_word('HEATS');once();self.assertTrue(calls[-1])
        self.assertNotIn(False,calls)
    def run_gesture(self,name,steps):
        sent=[]
        self.robot.events.put((name,'HEATS',0));self.robot.closed.clear()
        def stop_after(request,timeout):
            sent.append(json.loads(request.data))
            class R:
                def __enter__(s):return s
                def __exit__(s,*a):self.robot.closed.set()if len(sent)>=steps else None
            return R()
        with patch('robot.urlopen',side_effect=stop_after),patch('robot.time.sleep'),patch.object(Robot,'_idle_step'),patch('robot.subprocess.Popen'):
            self.robot.audio_output='laptop';self.robot._worker()
        return [t['head_pose'] for t in sent]
    def test_correct_letter_nods_and_confirmed_mistake_shakes(self):
        nod=self.run_gesture('ack',4)
        self.assertTrue(all(h['yaw']==0 for h in nod))
        self.assertGreaterEqual(max(abs(h['pitch']) for h in nod),math.radians(12))
        shake=self.run_gesture('letter_retry',5)
        self.assertTrue(all(h['pitch']==0 for h in shake))
        yaws=[h['yaw'] for h in shake[:4]]
        self.assertTrue(all(a*b<0 for a,b in zip(yaws,yaws[1:])))
        self.assertTrue(all(v==0 for v in shake[-1].values()))
    def test_wake_raises_head_to_neutral(self):
        with patch('robot.urlopen') as request,patch('robot.time.sleep'):
            self.robot.wake()
        target=json.loads(request.call_args.args[0].data)
        self.assertTrue(all(v==0 for v in target['head_pose'].values()))
        self.assertEqual(target['duration'],2.)
    def test_interrupt_drops_queued_speech_and_resets_pose(self):
        self.robot.thread=object()
        stale=[]
        class Path:
            def unlink(s,missing_ok=False):stale.append(True)
        self.robot.events.put({'path':Path(),'gesture':'voice_only','valid':lambda:True,'on_start':lambda:None})
        self.robot.events.put(('success','HEATS',0))
        self.robot.interrupt()
        self.assertTrue(self.robot.cut.is_set());self.assertEqual(stale,[True])
        self.assertEqual(self.robot.events.get_nowait(),('reset_pose',None,0))
        self.robot.events.task_done()
        self.assertEqual(self.robot.events.unfinished_tasks,0)
    def test_end_session_resets_everything_without_closing_speech(self):
        robot=FakeRobot();interrupts=[];robot.interrupt=lambda:interrupts.append(True)
        now=[10];s=Session(CONFIG,robot,source='manual',clock=lambda:now[0])
        s.action({'action':'draw','version':0,'request_id':'draw'})
        now[0]=30;s.tick()
        s.action({'action':'letter','letter':s.game.word[0],'version':s.version,'request_id':'l'})
        version=s.version;robot.effects.clear()
        s.action({'action':'end_team','version':s.version,'request_id':'end'})
        self.assertEqual(interrupts,[True]);self.assertGreater(s.version,version)
        self.assertEqual(s.game.state,'ready')
        snap=s.snapshot()
        self.assertEqual(snap['phase'],'ready');self.assertEqual(snap['competition']['remaining'],300)
        self.assertFalse(snap['competition']['finished']);self.assertEqual(snap['competition']['score'],0)
        self.assertNotIn('team_finished',[e['name'] for e in s.events])
        self.assertEqual(robot.effects,[])
