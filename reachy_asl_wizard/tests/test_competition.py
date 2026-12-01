import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from competition import Competition
from session import Session
from test_session import CONFIG,FakeRobot


class CompetitionTest(unittest.TestCase):
    def setUp(self):self.now=0
    def make(self,store=None):return Competition(clock=lambda:self.now,store=store)

    def test_independent_team_turns_and_tied_ranks(self):
        match=self.make();second=match.teams[1]['id'];match.start()
        self.assertTrue(match.award('a','HEATS'))
        self.now=100
        with self.assertRaises(ValueError):match.select(second)
        match.finish();match.select(second)
        self.assertEqual(match.remaining(),300)
        self.assertEqual(match.snapshot()['score'],0)
        match.start();self.assertTrue(match.award('b','HEATS'))
        self.assertEqual([row['rank'] for row in match.snapshot()['leaderboard']],[1,1])

    def test_names_are_distinct_and_scoreboard_entries_stay_identifiable(self):
        match=self.make()
        with self.assertRaises(ValueError):match.rename('team 2')
        with self.assertRaises(ValueError):match.add('TEAM 1')
        match.add('Fireflies')
        self.assertEqual(len(match.snapshot()['leaderboard']),3)

    def test_no_duplicate_word_or_late_point(self):
        match=self.make();match.start()
        self.assertTrue(match.award('a','HEATS'))
        self.assertFalse(match.award('a','MASTER'))
        self.assertFalse(match.award('b','HEATS'))
        self.now=300
        self.assertFalse(match.award('c','MASTER'))
        self.assertTrue(match.tick())
        self.assertEqual(match.snapshot()['score'],1)

    def test_undo_retracts_one_point_and_can_be_rescored_once(self):
        match=self.make();match.start();match.award('a','HEATS')
        match.revoke('a');match.revoke('a')
        self.assertEqual(match.snapshot()['score'],0)
        self.assertTrue(match.award('a','HEATS'))
        self.assertFalse(match.award('a','HEATS'))

    def test_scores_and_running_timer_survive_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            store=Path(folder)/'competition.json'
            with patch('competition.time.time',return_value=1000):
                match=self.make(store);match.rename('Moon Cats');match.start();match.award('a','HEATS')
            self.now=100
            with patch('competition.time.time',return_value=1100):restored=self.make(store)
            self.assertEqual(restored.remaining(),200)
            self.assertEqual(restored.snapshot()['score'],1)
            self.assertEqual(restored.active['name'],'Moon Cats')
            self.assertFalse(restored.award('duplicate','HEATS'))

    def test_team_limit_cannot_exceed_five_minutes(self):
        match=Competition(seconds=600,clock=lambda:self.now)
        match.start()
        self.assertEqual(match.remaining(),300)
        self.now=300
        self.assertTrue(match.tick())

    def test_old_turn_is_shortened_without_resetting_scores_or_elapsed_time(self):
        with tempfile.TemporaryDirectory() as folder:
            store=Path(folder)/'competition.json'
            original=self.make();original.active['started']=True;original.active['words']={'a':'HEATS'}
            store.write_text(json.dumps({'teams':original.teams,'active_id':original.active_id,'ends_at':1330}))
            self.now=100
            with patch('competition.time.time',return_value=1100):
                restored=self.make(store)
                self.assertEqual(restored.remaining(),200)
                self.assertEqual(restored.snapshot()['score'],1)
                self.assertEqual(self.make(store).remaining(),200)

    def test_reset_preserves_names_but_clears_scores_and_time(self):
        match=self.make();match.rename('Fireflies');match.start();match.award('a','HEATS')
        match.reset()
        self.assertEqual(match.active['name'],'Fireflies')
        self.assertEqual(match.remaining(),300)
        self.assertFalse(match.active['started'])
        self.assertTrue(all(row['score']==0 for row in match.snapshot()['leaderboard']))

    def test_clock_starts_after_intro_and_not_during_speech(self):
        robot=FakeRobot();session=Session(CONFIG,robot,source='manual',clock=lambda:self.now)
        session.action({'action':'start','word':'HEATS','version':0,'request_id':'start'})
        self.now=1;session.tick();self.assertIsNone(session.competition.deadline)
        self.now=3;robot.is_busy=True;session.tick();self.assertIsNone(session.competition.deadline)
        self.now=15;robot.is_busy=False;session.tick()
        self.assertEqual(session.competition.remaining(),300)
        self.assertEqual(session.competition.deadline,315)

    def test_all_words_score_once_and_end_team(self):
        session=Session(CONFIG,FakeRobot(),source='manual',clock=lambda:self.now)
        serial=0
        def action(name,**fields):
            nonlocal serial
            serial+=1
            session.action({'action':name,'version':session.version,'request_id':str(serial),**fields})
        action('draw');self.now=3;session.tick()
        seen=set()
        for _ in CONFIG['word_bank']:
            word=session.game.word;self.assertNotIn(word,seen);seen.add(word)
            for letter in word:action('letter',letter=letter)
            action('cast_spell')
            self.now+=7;session.tick()
        self.assertEqual(session.competition.snapshot()['score'],len(CONFIG['word_bank']))
        self.assertEqual(sorted(session.competition.snapshot()['found']),sorted(CONFIG['word_bank']))
        self.assertTrue(session.competition.active['finished'])

    def test_coaching_ignores_removed_theme_and_untrusted_context(self):
        from character import character_line
        with patch('character.response_json',return_value={'line':'Bring your whole hand into the middle.'}) as request:
            character_line('clipped',context={'round_theme':'fireflies','expected_word':'HEATS','team_name':'untrusted'})
        payload=json.loads(request.call_args.args[0][0]['text'])
        self.assertNotIn('round_theme',payload)
        self.assertNotIn('HEATS',json.dumps(payload));self.assertNotIn('untrusted',json.dumps(payload))


if __name__=='__main__':unittest.main()
