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
from sign_feedback import retry_guidance

BASE = Path(__file__).parent
CUES = {
    'intro': ('A team begins a five-minute turn; each completed word earns one point.',
              'Introduce Pip as an enthusiastic forest wizard whose rival Bramble trapped his magic in a tree. Students restore it by signing words and pointing a wand. Explain five minutes, one sign at a time, lowering the hand between signs, and help until each letter matches. At word completion students can point their wand to celebrate.',
              'I’m Pip, a forest wizard! My rival Bramble trapped my magic in this tree. Help me free it! We have five minutes: sign one letter, then briefly lower your hand. Each word earns a point. When it’s complete, point your wand at the tree!', 'welcome'),
    'new_word': ('A new word starts; the same team timer continues.', 'Invite signing the new word naturally; do not reveal letters.', 'Another word to restore my magic. Ready?', 'attentive'),
    'letter_correct': ('The current letter matches its slot.', 'Give varied, warm encouragement as a wizard whose scrambled spells are being repaired; magic stays in the tree until the wand cast. Ask for a brief hand dip; do not name the next letter.', 'Spell repaired! Briefly lower your hand, then continue.', 'voice_only'),
    'team_end': ('The team turn has finished.', 'Thank the team; the operator records results on a whiteboard. Do not invent scores or winners.', 'You helped untangle my magic. Thanks for practising with me!', 'attentive'),
    'no_hand': ('No hand is detected.', 'Ask to bring one signing hand into view.', 'Could you bring your signing hand into the middle of my view?', 'curious'),
    'multiple_hands': ('More than one hand is detected.', 'Ask to keep only one signing hand visible.', 'Let’s try with just your signing hand in view.', 'curious'),
    'too_small': ('The hand occupies too few pixels.', 'Ask to move closer while keeping the whole hand visible.', 'Could you come a little closer, keeping your whole hand in view?', 'curious'),
    'clipped': ('Fingertips touch the camera edge.', 'Ask to center the whole hand.', 'Could you move your hand toward the middle so I can see every fingertip?', 'curious'),
    'moving': ('The hand is moving before a steady hold.', 'Ask to hold the same sign still.', 'Let’s hold that same sign still for a moment.', 'attentive'),
    'unclear': ('The model could not confidently read a visible hand.', 'Ask to separate the hand from the face and keep fingers visible; do not diagnose a wrong shape.', 'Could you hold your hand beside your face so I can see your fingers?', 'curious'),
    'word_ready': ('All letters matched. The student should point the wand at the tree; the operator triggers the celebration.', 'Invite pointing the wand at the tree to release your magic. Do not celebrate a cast yet.', 'Word complete! Point your wand at the tree to free my magic.', 'voice_only'),
    'success': ('The operator confirmed the wand moment and the celebration has started.', 'React with delighted relief and gratitude as magic returns from the tree. Acknowledge their wand. Do not ask them to point again.', 'Your wand freed more magic! Thank you, that felt wonderful!', 'voice_only'),
    'camera_lost': ('Fresh camera video is unavailable; this is a system issue.', 'Ask the operator to reconnect the camera, not the student to change signs.', 'My wizard eyes disconnected. Your operator can help reconnect my camera.', 'voice_only'),
    'waiting': ('Recognition is still working; no letter has been recorded.', 'Ask to keep the same sign steady. Do not claim a match.', 'I’m checking that sign. Could you hold it steady?', 'voice_only'),
    'recorded': ('One reading was recorded but not checked.', 'Acknowledge recording without grading.', 'Reading recorded. Lower your hand briefly.', 'voice_only'),
}
for letter in 'AEHILMORST':
    CUES['letter_retry_'+letter] = (
        f'The operator confirmed the current sign needs another try; this slot needs {letter}.',
        'Use the supplied reference practice tip; do not invent a diagnosis.',
        retry_guidance(letter), 'curious')

VOICE_NAME = 'marin'
VOICE_SPEED = 0.9
VOICE_STYLE = """Accent/Affect: Warm, refined, and gently instructive, reminiscent of a friendly art instructor.
Tone: Calm, encouraging, and articulate, clearly describing each step with patience.
Pacing: Slow and deliberate, pausing often to allow the listener to follow instructions comfortably.
Emotion: Cheerful, supportive, and pleasantly enthusiastic; convey genuine enjoyment and appreciation of learning.
Pronunciation: Clearly articulate letter names and hand-shape terminology with gentle emphasis.
Personality Affect: Friendly and approachable with a hint of sophistication; speak confidently and reassuringly,
guiding students through each signing step patiently and warmly.
Context: You are Pip, a passionate forest wizard. Your mischievous rival Bramble trapped your magic in an old tree. K–12 students help release it through ASL words and their wand. Sound delighted and grateful as the magic returns; never frightened or demanding.
Keep the warm instructor delivery while playing this cheerful wizard, rather than teaching painting.
Use a soft conversational volume. Never sound stern, commanding, impatient, rushed, or disappointed.
Keep pauses natural and brief; celebrate warmly rather than raising your voice."""


def character_line(issue, recent=(), context=None):
    fact, instruction, fallback, _ = CUES[issue]
    context=context or {}
    if issue.startswith('letter_retry_'):
        # Factual hand-shape instructions are grounded in the reference, not invented by an LLM.
        return retry_guidance(issue[-1], context.get('attempt',1))
    result = response_json([{'type':'input_text','text':json.dumps({
        'observation':fact, 'permitted_instruction':instruction,
        'recent_lines':list(recent)[-3:]})}], {
        'type':'object', 'properties':{'line':{'type':'string'}},
        'required':['line'], 'additionalProperties':False},
        instructions=(BASE/'character_prompt.txt').read_text(), timeout=4)
    line = result.get('line', '').strip()
    # Letter comparison and scoring come from the game, not generated text.
    letter_feedback=issue.startswith('letter_retry_')
    allowed={issue[-1]} if letter_feedback else set()
    mentioned=set(re.findall(r'\b[A-HJ-Z]\b',line))
    maximum=55 if issue=='intro' else 14 if issue=='word_ready' else 12 if issue=='success' else 8 if issue in ('new_word','letter_correct') else 18
    forbidden=r'\b(next letter is|answer is|whole word again|firefl(?:y|ies)|moonlight|little eyes|spell maker|spark)\b'
    if issue not in ('intro','word_ready','success') and re.search(r'\bwand\b',line,re.I):return fallback
    if (not 1<=len(line.split())<=maximum or '\n' in line
        or mentioned-allowed or re.search(forbidden,line,re.I)):
        return fallback
    if letter_feedback and not re.search(r'\b'+issue[-1]+r'\b',line):return fallback
    if issue=='intro' and not all(term in line.lower() for term in ('pip','wizard','magic','sign','hand','point','five')):
        return fallback
    if issue=='word_ready' and not all(word in line.lower() for word in ('wand','tree')):return fallback
    if issue=='success' and 'wand' not in line.lower():return fallback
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
        'model':'gpt-4o-mini-tts', 'voice':VOICE_NAME, 'input':line,
        'instructions':VOICE_STYLE, 'speed':VOICE_SPEED, 'response_format':'wav'}).encode(),
        headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'})
    with urlopen(request, timeout=8) as response:
        data = response.read(2_000_001)
    if len(data)>2_000_000: raise RuntimeError('Character speech exceeded the clip limit')
    with wave.open(io.BytesIO(data)) as audio:
        channels,width,rate = audio.getnchannels(),audio.getsampwidth(),audio.getframerate()
        frames = audio.readframes(rate*30+1)
        if not frames or len(frames)/(channels*width*rate)>30:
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
        game_event = issue in ('intro','new_word','letter_correct','word_ready','success','team_end') or issue.startswith('letter_retry_')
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
                line = retry_guidance(issue[-1], (context or {}).get('attempt',1)) if issue.startswith('letter_retry_') else CUES[issue][2]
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
