"""One timed turn per team; unique completed words and persistent scores."""
import json
from pathlib import Path
import time
import uuid


class Competition:
    def __init__(self, seconds=300, *, clock=time.monotonic, store=None):
        self.seconds,self.clock=min(300,max(1,int(seconds))),clock
        self.store=Path(store) if store else None
        self.teams=[self.team('Team 1'),self.team('Team 2')]
        self.active_id=self.teams[0]['id']
        self.deadline=None
        self.load()

    @staticmethod
    def team(name):
        return {'id':uuid.uuid4().hex,'name':name,'words':{},'finished':False,'started':False}

    @property
    def active(self):
        return next(team for team in self.teams if team['id']==self.active_id)

    def remaining(self):
        if self.active['finished']: return 0
        return max(0,int(self.deadline-self.clock())) if self.deadline is not None else self.seconds

    def start(self):
        if self.active['finished']: raise ValueError('This team has finished. Select the next team.')
        if self.deadline is None:
            self.deadline=self.clock()+self.seconds
            self.active['started']=True
            self.save()

    def tick(self):
        if self.deadline is not None and not self.active['finished'] and self.clock()>=self.deadline:
            self.finish();return True
        return False

    def finish(self):
        self.active['finished']=True
        self.save()

    def select(self, team_id):
        if self.deadline is not None and not self.active['finished']:
            raise ValueError('Finish this team’s turn before switching teams.')
        if not any(team['id']==team_id for team in self.teams): raise ValueError('Unknown team')
        self.active_id=team_id;self.deadline=None
        self.save()

    def rename(self, name):
        if self.active['started']: raise ValueError('Rename the team before its turn starts.')
        name=name.strip()
        if not 1<=len(name)<=32: raise ValueError('Use a team name of 1–32 characters.')
        if any(team['id']!=self.active_id and team['name'].casefold()==name.casefold() for team in self.teams):
            raise ValueError('Choose a different name for each team.')
        self.active['name']=name;self.save()

    def add(self, name):
        if len(self.teams)>=12: raise ValueError('At most 12 teams are supported.')
        name=name.strip()
        if not 1<=len(name)<=32: raise ValueError('Use a team name of 1–32 characters.')
        if any(team['name'].casefold()==name.casefold() for team in self.teams):
            raise ValueError('Choose a different name for each team.')
        self.teams.append(self.team(name));self.save()

    def award(self, round_key, word):
        if self.active['finished'] or self.deadline is None or self.clock()>=self.deadline: return False
        if round_key in self.active['words'] or word in self.active['words'].values(): return False
        self.active['words'][round_key]=word;self.save();return True

    def revoke(self, round_key):
        self.active['words'].pop(round_key,None);self.save()

    def reset(self):
        for team in self.teams:team.update(words={},started=False,finished=False)
        self.active_id=self.teams[0]['id'];self.deadline=None;self.save()

    def snapshot(self):
        rows=sorted(self.teams,key=lambda team:-len(team['words']))
        scores=[len(team['words']) for team in rows]
        return {'active_id':self.active_id,'name':self.active['name'],'remaining':self.remaining(),
                'started':self.active['started'],'finished':self.active['finished'],'score':len(self.active['words']),
                'found':list(self.active['words'].values()),
                'leaderboard':[{'id':team['id'],'name':team['name'],'score':len(team['words']),
                                'rank':1+sum(score>len(team['words']) for score in scores),
                                'finished':team['finished'],'started':team['started'],
                                'active':team['id']==self.active_id} for team in rows]}

    def save(self):
        if not self.store:return
        self.store.parent.mkdir(parents=True,exist_ok=True)
        state={'teams':self.teams,'active_id':self.active_id,'duration_seconds':self.seconds,
               'ends_at':time.time()+max(0,self.deadline-self.clock()) if self.deadline is not None else None}
        temporary=self.store.with_suffix('.new.json')
        temporary.write_text(json.dumps(state,indent=2)+'\n');temporary.replace(self.store)

    def load(self):
        if not self.store or not self.store.exists():return
        state=json.loads(self.store.read_text())
        if not state.get('teams') or not any(team['id']==state.get('active_id') for team in state['teams']):
            raise ValueError('Invalid competition save: restore .cache/competition.json before starting.')
        self.teams,self.active_id=state['teams'],state['active_id']
        old_duration=state.get('duration_seconds',330)
        if state.get('ends_at') is not None:
            ends_at=state['ends_at']-max(0,old_duration-self.seconds)
            self.deadline=self.clock()+min(self.seconds,max(0,ends_at-time.time()))
            self.tick()
        if old_duration!=self.seconds:self.save()
