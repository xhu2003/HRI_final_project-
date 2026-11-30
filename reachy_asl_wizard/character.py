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
    'intro': ('A new spelling round has begun; no signs judged yet.', 'Introduce yourself as Pip, Reachy’s apprentice familiar. Explain: show the word’s signs one at a time, lower the hand between signs, then point the wand and cast to restore magic.',
              'I’m Pip, Reachy’s apprentice familiar! Let’s bring back the magic. Show one sign at a time, lower your hand between signs, then point your wand and cast.', 'welcome'),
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
    'complete': ('All letter slots have been recorded; the word has not been judged.', 'Say the letters are collected and invite the wand cue and casting, without grading.',
                 'All sparks gathered! Point your wand, then cast your spell.', 'attentive'),
    'success': ('The game has judged the whole word correct.', 'Celebrate restoring the magic and thank the student, without inventing rewards.', 'It worked! You brought the magic back. Thank you, spell maker!', 'success'),
    'retry': ('The student has one whole-word retry after an incorrect attempt.', 'Invite the entire spell again, one held sign at a time.', 'Let’s gather the whole spell once more, one sign at a time.', 'attentive'),
    'timeout': ('The round timer has expired; the game is now in review.', 'Thank the student and invite reviewing the signs together. Do not offer extra attempts.', 'Thank you for trying your magic with me. Let’s review the signs together.', 'curious'),
    'finish': ('The game has ended the second attempt and entered review.', 'Thank the student and invite reviewing the signs. Do not offer another attempt.', 'Thank you, spell maker. Let’s review those signs together.', 'curious'),
    'camera_lost': ('The camera stopped supplying fresh video. This is a system issue, not a student error.', 'Briefly say your camera needs reconnecting and ask the guide for help. Do not ask the student to change their sign.',
                    'My camera lost the view. Your guide can help reconnect me.', 'voice_only'),
    'waiting': ('One hand is visible and the recognizer is still working; no letter has been recorded.', 'Briefly say you are looking closely and ask to keep the same hand steady. Do not claim recognition.',
                'I’m looking closely at your little spell. Keep that hand steady for a moment.', 'voice_only'),
    'recorded': ('The game recorded one letter; correctness has not been checked.', 'Acknowledge recording, then ask to lower the hand briefly.',
                 'A spark collected! Lower your hand briefly before the next sign.', 'voice_only'),
}
for count in range(1,9):
    prefix = 'One letter needs another try.' if count==1 else f'{count} letters need another try.'
    CUES[f'hint_{count}'] = (f'The first whole-word attempt has exactly {count} mismatching positions.',
        f'Begin with exactly: {prefix} Then gently invite the one whole-word retry. Never reveal which positions.',
        prefix+' Let’s try the whole spell once more.', 'curious')

VOICE_STYLE = ('Warm, curious, playful witch familiar. Natural conversational English. '
               'Clear and supportive; gentle energy, no exaggerated character voice. '
               'Speak briefly at a natural pace.')


def character_line(issue, recent=()):
    fact, instruction, fallback, _ = CUES[issue]
    result = response_json([{'type':'input_text','text':json.dumps({
        'observation':fact, 'permitted_instruction':instruction,
        'recent_lines':list(recent)[-3:]})}], {
        'type':'object', 'properties':{'line':{'type':'string'}},
        'required':['line'], 'additionalProperties':False},
        instructions=(BASE/'character_prompt.txt').read_text(), timeout=4)
    line = result.get('line', '').strip()
    # Reject grading, answer hints, and lengthy monologues at the application boundary.
    forbidden = r'\b(next letter is|answer is)\b' if issue=='success' else r'\b(correct|incorrect|perfect|wrong|right|next letter is|answer is)\b'
    if (not 1 <= len(line.split()) <= (40 if issue=='intro' else 24 if issue.startswith('hint_') else 18) or '\n' in line
        or re.search(forbidden, line, re.I)
        or re.search(r'\b[A-HJ-Z]\b', line)):
        return fallback
    if issue=='intro' and not all(term in line.lower() for term in ('pip','sign','hand','cast')):
        return fallback
    if issue.startswith('hint_'):
        count=int(issue.split('_')[1])
        prefix='One letter needs another try.' if count==1 else f'{count} letters need another try.'
        if not line.startswith(prefix): return fallback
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

    def request(self, issue, valid, deliver):
        if issue not in CUES or self.closed.is_set(): return False
        now = self.clock()
        game_event = issue in ('intro','success','retry','timeout','finish','complete') or issue.startswith('hint_')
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
        self.jobs.put_nowait((issue,valid,deliver,now))
        return True

    def close(self):
        self.closed.set()

    def run(self):
        while not self.closed.is_set():
            try: issue,valid,deliver,requested = self.jobs.get(timeout=.2)
            except queue.Empty: continue
            try:
                if not valid(): continue
                self.status = 'Preparing Pip’s live response'
                line = CUES[issue][2]
                if self.use_llm and self.clock() >= self.backoff_until:
                    try: line = character_line(issue,self.recent)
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
