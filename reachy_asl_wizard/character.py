"""Asynchronous character dialogue grounded in observed camera conditions."""
import io
import json
import os
from pathlib import Path
import queue
import re
import threading
import time
import wave
import uuid
from urllib.request import Request, urlopen
from openai_vision import response_json

BASE = Path(__file__).parent
CUES = {
    'intro': ('A team is beginning its five-minute-thirty-second turn; every completed word earns one point.',
              'Introduce Pip, Reachy’s apprentice familiar. Explain five minutes thirty, one sign at a time, lowering the hand between signs, and help until each letter matches. Completed words earn a point. No wand or cast button is needed.',
              'I’m Pip, Reachy’s apprentice familiar! You have five minutes thirty to collect word spells. Show one sign at a time and lower your hand between signs. Every completed word earns a point!', 'welcome'),
    'new_word': ('The same team has a new word; its original turn timer continues.', 'Briefly welcome the new word using the round theme. Do not read a letter or add rules.', 'A fresh spell! Let’s catch those sparks.', 'attentive'),
    'letter_correct': ('The game confirmed the current letter matches its slot.', 'Give brief varied praise, then invite lowering the hand. Do not reveal the next letter.', 'Spark caught! Lower your hand for the next.', 'voice_only'),
    'team_end': ('The team turn has finished. The leaderboard contains the actual scores.', 'Thank the team and invite looking at the leaderboard. Never invent a score or a winner.', 'Your magic adventure is complete! Let’s see the leaderboard.', 'attentive'),
    'no_hand': ('No single hand is detected.', 'Ask to bring one signing hand into the camera view.',
                'My little eyes lost your hand. Bring one signing hand into view.', 'curious'),
    'multiple_hands': ('More than one hand is visible.', 'Ask to show just one signing hand.',
                       'One hand at a time, spell maker. Keep your other hand out of view.', 'curious'),
    'too_small': ('The detected hand occupies too few pixels.', 'Ask to move the hand a little closer.',
                  'Come a little closer so I can see your whole hand clearly.', 'curious'),
    'clipped': ('Some detected fingertips touch the camera edge.', 'Ask to move the whole hand toward the middle of the view.',
                'Your fingertips slipped outside my view. Bring your whole hand toward the middle.', 'curious'),
    'moving': ('The hand landmarks keep moving before a steady hold.', 'Ask to hold the same sign still for a moment.',
               'Freeze that little spell for a moment. Hold your hand steady for me.', 'attentive'),
    'unclear': ('A whole hand was visible, but the image model abstained.', 'Ask to show the same sign again with the whole hand visible.',
                'I could not read that shape yet. Show the same sign again, with your whole hand visible.', 'curious'),
    'success': ('All letters matched and the game awarded one completed-word point.', 'Celebrate one point in at most eight words. The next word follows automatically; do not ask for casting.', 'Spell sealed! One point for your team!', 'success'),
    'camera_lost': ('The camera stopped supplying fresh video. This is a system issue, not a student error.', 'Briefly say your camera needs reconnecting and ask the guide for help. Do not ask the student to change their sign.',
                    'My camera lost the view. Your guide can help reconnect me.', 'voice_only'),
    'waiting': ('One hand is visible and the recognizer is still working; no letter has been recorded.', 'Briefly say you are looking closely and ask to keep the same hand steady. Do not claim recognition.',
                'I’m looking closely at your little spell. Keep that hand steady for a moment.', 'voice_only'),
    'recorded': ('The game recorded one letter; correctness has not been checked.', 'Acknowledge recording, then ask to lower the hand briefly.',
                 'A spark collected! Lower your hand briefly before the next sign.', 'voice_only'),
}
for letter in 'AEHILMORST':
    CUES['letter_retry_'+letter] = (
        f'The latest recognized letter did not match the current slot, which needs {letter}. The recognizer may have misread the hand.',
        f'Kindly ask for the same slot again, optionally naming {letter}. Own the possibility of a misread. Use a playful fresh phrase, not criticism. Do not invent finger-position instructions or move to the next slot.',
        f'I couldn’t match that to {letter} yet. Lower your hand, then let’s try {letter} again.', 'curious')

VOICE_STYLE = ('Warm, curious, playful witch familiar. Natural conversational English. '
               'Clear and supportive; gentle energy, no exaggerated character voice. '
               'Speak briefly at a natural pace.')


def character_line(issue, recent=(), context=None):
    fact, instruction, fallback, _ = CUES[issue]
    context=context or {}
    theme=context.get('round_theme','moonlight')
    if theme not in ('moonlight','bubbling potions','fireflies','enchanted forest','stardust'):theme='moonlight'
    result = response_json([{'type':'input_text','text':json.dumps({
        'observation':fact, 'permitted_instruction':instruction,
        'recent_lines':list(recent)[-3:], 'round_theme':theme})}], {
        'type':'object', 'properties':{'line':{'type':'string'}},
        'required':['line'], 'additionalProperties':False},
        instructions=(BASE/'character_prompt.txt').read_text(), timeout=4)
    line = result.get('line', '').strip()
    # Letter comparison and scoring come from the game, not generated text.
    letter_feedback=issue.startswith('letter_retry_')
    allowed={issue[-1]} if letter_feedback else set()
    mentioned=set(re.findall(r'\b[A-HJ-Z]\b',line))
    maximum=40 if issue=='intro' else 8 if issue in ('new_word','letter_correct','success') else 18
    forbidden=r'\b(next letter is|answer is|cast|wand|whole word again)\b'
    if (not 1<=len(line.split())<=maximum or '\n' in line
        or mentioned-allowed or re.search(forbidden,line,re.I)):
        return fallback
    if letter_feedback and not re.search(r'\b'+issue[-1]+r'\b',line):return fallback
    if issue=='intro' and not all(term in line.lower() for term in ('pip','sign','hand','point','five','thirty')):
        return fallback
    if issue=='success' and re.search(r'\b([2-9][0-9]*|two|three|four|five|six|seven|eight|nine|ten)\b',line,re.I):return fallback
    if issue=='team_end' and re.search(r'\b(won|winner|wins|first place)\b',line,re.I):return fallback
    if issue not in ('letter_correct','success') and re.search(r'\b(correct|incorrect|perfect|wrong)\b',line,re.I):
        return fallback
    return line



def speech_clip(line, folder=None):
    folder = folder or BASE/'.cache/character'
    folder.mkdir(parents=True, exist_ok=True)
    signature = uuid.uuid4().hex
    path = folder/(signature+'.wav')
    key = os.environ.get('OPENAI_API_KEY', '').strip()
    if not key: return None
    request = Request('https://api.openai.com/v1/audio/speech', data=json.dumps({
        'model':'gpt-4o-mini-tts', 'voice':'coral', 'input':line,
        'instructions':VOICE_STYLE, 'response_format':'wav'}).encode(),
        headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'})
    with urlopen(request, timeout=8) as response:
        data = response.read(2_000_001)
    if len(data)>2_000_000: raise RuntimeError('Character speech exceeded the clip limit')
    with wave.open(io.BytesIO(data)) as audio:
        channels,width,rate = audio.getnchannels(),audio.getsampwidth(),audio.getframerate()
        frames = audio.readframes(rate*15+1)
        if not frames or len(frames)/(channels*width*rate)>15:
            raise RuntimeError('Invalid character speech clip')
    # Streaming WAV responses can have placeholder sizes. Canonicalize so
    # the robot's playback duration uses actual samples, not the placeholder.
    temporary = path.with_suffix('.new.wav')
    with wave.open(str(temporary),'wb') as audio:
        audio.setnchannels(channels);audio.setsampwidth(width);audio.setframerate(rate)
        audio.writeframes(frames)
    temporary.replace(path)
    return path


class CharacterCoach:
    name = 'Pip'

    def __init__(self, *, use_llm=True, clock=time.monotonic):
        self.clock = clock
        self.use_llm = use_llm
        self.status = 'Character ready'
        self.closed = threading.Event()
        self.jobs = queue.Queue(maxsize=1)
        self.recent = []
        self.last_issue = {}
        self.last_request = -100.
        self.backoff_until = 0
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def request(self, issue, valid, deliver, context=None):
        if issue not in CUES or self.closed.is_set(): return False
        now = self.clock()
        game_event = issue in ('intro','new_word','letter_correct','success','team_end') or issue.startswith('letter_retry_')
        if not game_event:
            if now < self.backoff_until: return False
            if now-self.last_request < (2 if issue=='recorded' else 8): return False
            if now-self.last_issue.get(issue,-100) < (2 if issue=='recorded' else 15): return False
        if self.jobs.full():
            if not game_event: return False
            try: self.jobs.get_nowait();self.jobs.task_done()
            except queue.Empty: pass
        self.last_request = now
        self.last_issue[issue] = now
        self.jobs.put_nowait((issue,valid,deliver,now,context))
        return True

    def close(self):
        self.closed.set()

    def run(self):
        while not self.closed.is_set():
            try:
                issue,valid,deliver,requested,*extra = self.jobs.get(timeout=.2)
                context=extra[0] if extra else None
            except queue.Empty: continue
            try:
                if not valid(): continue
                self.status = 'Preparing Pip’s live response'
                line = CUES[issue][2]
                if self.use_llm and self.clock() >= self.backoff_until:
                    try: line = character_line(issue,self.recent,context)
                    except Exception:
                        self.status = 'Using brief fallback guidance'
                        self.backoff_until = self.clock()+30
                # Stale dialogue must never interrupt a changed round or sign.
                if not valid() or (requested is not None and self.clock()-requested > 6): continue
                path = None
                if self.use_llm and self.clock() >= self.backoff_until:
                    try: path = speech_clip(line)
                    except Exception:
                        self.status = 'Speech unavailable; guidance shown on screen'
                        self.backoff_until = self.clock()+30
                if not valid() or (requested is not None and self.clock()-requested > 10):
                    if path: path.unlink(missing_ok=True)
                    continue
                deliver(line,path,CUES[issue][3])
                self.recent = (self.recent+[line])[-3:]
                self.status = 'Character ready' if path else 'On-screen guidance'
            finally:
                self.jobs.task_done()
