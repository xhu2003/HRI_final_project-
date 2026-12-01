import io
import json
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from test_session import CONFIG,FakeRobot
from session import Session
from character import CharacterCoach,CUES,character_line,speech_clip


class CharacterTest(unittest.TestCase):
    def test_prompt_uses_only_observation_and_no_game_answer(self):
        with patch('character.response_json',return_value={'line':'Bring your whole hand toward the middle of my view.'}) as request:
            line=character_line('clipped',['One spark collected.'])
            self.assertIn('hand',line)
            payload=json.loads(request.call_args.args[0][0]['text'])
            self.assertEqual(set(payload),{'observation','permitted_instruction','recent_lines'})
            for word in CONFIG['word_bank']:self.assertNotIn(word,json.dumps(payload))

    def test_recording_is_never_called_correct(self):
        with patch('character.response_json',return_value={'line':'Perfect, that was the correct sign!' }):
            self.assertEqual(character_line('waiting'),CUES['waiting'][2])

    def test_letter_retry_cannot_name_a_different_target(self):
        with patch('character.response_json',return_value={'line':'Try B again, spell maker.'}):
            line=character_line('letter_retry_A')
            self.assertEqual(line,CUES['letter_retry_A'][2])
            self.assertIn('A',line)

    def test_word_celebration_cannot_invent_extra_points(self):
        with patch('character.response_json',return_value={'line':'Two points for your magic!'}):
            self.assertEqual(character_line('success'),CUES['success'][2])

    def test_intro_contains_character_and_signing_flow(self):
        with patch('character.response_json',return_value={'line':'Hello!'}):
            line=character_line('intro')
        for word in ('Pip','sign','hand','point'):self.assertIn(word,line)

    def coach_without_thread(self):
        with patch('character.threading.Thread.start'):
            coach=CharacterCoach(use_llm=False,clock=lambda:self.now)
        return coach

    def test_coaching_is_rate_limited(self):
        self.now=0
        coach=self.coach_without_thread()
        self.assertTrue(coach.request('no_hand',lambda:True,lambda *args:None))
        coach.jobs.get_nowait();coach.jobs.task_done()
        self.now=5
        self.assertFalse(coach.request('no_hand',lambda:True,lambda *args:None))
        self.now=16
        self.assertTrue(coach.request('no_hand',lambda:True,lambda *args:None))
        coach.close()

    def test_changed_observation_cancels_guidance(self):
        self.now=10
        robot=FakeRobot();spoken=[]
        robot.speak=lambda *args:spoken.append(args)
        adapter=SimpleNamespace(ready=True,status='Ready',observation='clipped',observation_time=10)
        session=Session(CONFIG,robot,adapter,source='reachy',clock=lambda:self.now)
        session.game.start('HEATS')
        jobs=[]
        session.coach=SimpleNamespace(request=lambda *args,**kwargs:jobs.append(args) or True)
        self.assertTrue(session.offer_coaching('clipped'))
        issue,valid,deliver=jobs[0]
        self.assertTrue(valid())
        adapter.observation='steady'
        self.assertFalse(valid())
        deliver('Move your hand.',None,'curious')
        self.assertFalse(spoken)

    def test_no_reposition_hint_during_intentional_hand_release(self):
        self.now=10
        adapter=SimpleNamespace(ready=True,status='Ready',observation='no_hand',observation_time=10)
        session=Session(CONFIG,FakeRobot(),adapter,source='reachy',clock=lambda:self.now)
        session.game.start('HEATS');session.release=True
        jobs=[]
        session.coach=SimpleNamespace(request=lambda *args,**kwargs:jobs.append(args) or True)
        self.assertFalse(session.offer_coaching('no_hand'))
        self.assertFalse(jobs)

    def test_stale_model_reply_is_not_spoken(self):
        self.now=0
        coach=self.coach_without_thread();coach.use_llm=True
        deliveries=[]
        coach.jobs.put(('clipped',lambda:not coach.closed.is_set(),lambda *args:deliveries.append(args),0))
        def reply(*args):coach.close();return 'Bring your hand toward the middle.'
        with patch('character.character_line',side_effect=reply),patch('character.speech_clip') as speech:
            coach.run()
            speech.assert_not_called()
        self.assertFalse(deliveries)

    def test_inflight_detection_is_discarded_when_guidance_starts(self):
        self.now=10
        robot=FakeRobot()
        adapter=SimpleNamespace(ready=True,status='Ready',observation='clipped',observation_time=10)
        session=Session(CONFIG,robot,adapter,source='reachy',clock=lambda:self.now)
        session.game.start('HEATS')
        robot.speak=lambda path,gesture,valid,started:started()
        def request(issue,valid,deliver,**kwargs):
            deliver('Bring your whole hand into view.',None,'curious')
            return True
        session.coach=SimpleNamespace(request=request)
        def capture(seconds):
            session.offer_coaching('clipped')
            return 'H',None
        adapter.capture_letter=capture
        session.cycle()
        self.assertFalse(session.game.letters)
        self.assertGreater(session.capture_epoch,0)

    def test_live_dialogue_follows_immediate_letter_checks(self):
        robot=FakeRobot();now=[10]
        session=Session(CONFIG,robot,source='manual',clock=lambda:now[0])
        events=[]
        session.coach=SimpleNamespace(use_llm=True,status='Ready',request=lambda issue,*args,**kwargs:events.append(issue) or True)
        serial=[0]
        def action(name,**fields):
            serial[0]+=1
            session.action({'action':name,'version':session.version,'request_id':str(serial[0]),**fields})
        action('start',word='HEATS');now[0]+=12
        action('letter',letter='S')
        self.assertEqual(events[-1],'letter_retry_H')
        self.assertEqual(len(session.game.letters),0)
        action('letter',letter='H')
        self.assertEqual(events[-1],'letter_correct')
        for letter in 'EATS':action('letter',letter=letter)
        self.assertEqual(events[-1],'word_ready')
        action('cast_spell')
        self.assertEqual(events[-1],'success')
        self.assertEqual(session.competition.snapshot()['score'],1)

    def test_listening_cue_does_not_record_a_letter(self):
        robot=FakeRobot()
        adapter=SimpleNamespace(ready=True,status='Reading',observation='no_hand',observation_time=10)
        session=Session(CONFIG,robot,adapter,source='reachy',clock=lambda:10)
        session.game.start('HEATS');session.last_listening_sound=0
        session.previous_observation='no_hand';session.observation_since=0
        session.coach=SimpleNamespace(request=lambda *args,**kwargs:True)
        waits=iter([False,True])
        session.stop=SimpleNamespace(wait=lambda seconds:next(waits),is_set=lambda:False)
        session.interaction_loop()
        self.assertIn(('listening',),robot.effects)
        self.assertFalse(session.game.letters)

    def test_live_voice_does_not_play_a_prerecorded_line(self):
        import copy
        import robot as presentation
        config=copy.deepcopy(CONFIG);config['voice']={'engine':'openai','name':'coral'}
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'live-response.wav'
            with wave.open(str(path),'wb') as audio:
                audio.setnchannels(1);audio.setsampwidth(2);audio.setframerate(24000)
                audio.writeframes(b'\0\0'*2400)
            with patch('robot.make_sounds'),patch('robot.shutil.which',return_value='/usr/bin/afplay'),patch('robot.subprocess.Popen') as playback:
                playback.return_value.wait.return_value=0
                speaker=presentation.Robot(enabled=False,config=config)
                try:
                    speaker.speak(path,'voice_only',lambda:True)
                    speaker.events.join()
                    self.assertEqual(playback.call_args.args[0],['afplay',str(path)])
                    self.assertFalse(path.exists())
                finally:speaker.close()

    def test_streaming_wav_is_normalized_before_playback(self):
        buffer=io.BytesIO()
        with wave.open(buffer,'wb') as audio:
            audio.setnchannels(1);audio.setsampwidth(2);audio.setframerate(24000)
            audio.writeframes(b'\0\0'*24000)
        data=bytearray(buffer.getvalue());data[4:8]=b'\xff'*4;data[40:44]=b'\xff'*4
        class Reply:
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def read(self,*args):return bytes(data)
        with tempfile.TemporaryDirectory() as folder,patch.dict('os.environ',{'OPENAI_API_KEY':'test-only'}),patch('character.urlopen',return_value=Reply()) as request:
            path=speech_clip('We can try this together.',Path(folder))
            payload=json.loads(request.call_args.args[0].data)
            self.assertEqual(payload['voice'],'marin')
            self.assertEqual(payload['speed'],1.0)
            self.assertIn('animated cartoon wizard',payload['instructions'])
            self.assertIn('Never frightening',payload['instructions'])
            with wave.open(str(path)) as audio:
                self.assertEqual(audio.getnframes()/audio.getframerate(),1)


if __name__=='__main__':unittest.main()
