"""Per-letter checking. Only matching letters advance the word."""
import time


class Game:
    def __init__(self,config,now=None):
        self.config=config;self.clock=now or time.monotonic;self.reset()

    def reset(self):
        self.state='ready';self.word=self.config.get('default_word',next(iter(self.config['word_bank'])))
        self.letters=[];self.started=None;self.deadline=None;self.error_count=0;self.last_attempt=None
        self.message='Open the spell chest to help restore Pip’s magic.'
        self.effect='idle'

    def remaining(self):
        deadline=self.deadline if self.deadline is not None else (self.started+self.config['round_seconds'] if self.started is not None else None)
        return self.config['round_seconds'] if deadline is None else max(0,int(deadline-self.clock()))

    def tick(self):
        if self.state=='show_letters' and self.remaining()<=0:
            self.state='review';self.effect='timeout';self.message='Time is up. Thank you, spell makers!'
            return True
        return False

    def start(self,word,deadline=None):
        if self.state!='ready' or word not in self.config['word_bank']:
            raise ValueError('Finish the current word before drawing another.')
        self.word=word;self.letters=[];self.started=self.clock();self.deadline=deadline
        self.error_count=0;self.last_attempt=None;self.state='show_letters';self.effect='intro'
        self.message='Show the signs in order. Pip will help with each letter.'

    def letter(self,letter):
        self.tick()
        if self.state!='show_letters':raise ValueError('There is no open letter slot.')
        letter=letter.strip().upper()
        if len(letter)!=1 or letter not in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ':raise ValueError('Enter one A–Z letter.')
        position=len(self.letters);expected=self.word[position];correct=letter==expected
        self.last_attempt={'letter':letter,'expected':expected,'correct':correct,'position':position}
        if not correct:
            self.error_count+=1;self.effect='letter_retry'
            self.message=f'I read {letter}; this slot needs {expected}. Lower your hand, then try this letter again.'
            return False
        self.letters.append(letter)
        if len(self.letters)==len(self.word):
            self.state='review';self.effect='success';self.message='Word complete! One point for your team.'
        else:
            self.effect='letter_correct'
            praise=('That repaired my spell!', 'Another spell piece ready!', 'The spell is taking shape!')[position % 3]
            self.message=praise+' Briefly lower your hand, then continue.'
        return True

    def uncertain_letter(self):
        if self.state!='show_letters':raise ValueError('There is no open letter slot.')
        self.message='I could not read that clearly. Show the same sign again.';self.effect='uncertain_letter'

    def undo(self):
        if not self.letters or not (self.state=='show_letters' or self.state=='review' and self.effect=='success'):
            raise ValueError('There is no accepted letter to undo.')
        self.letters.pop();self.state='show_letters';self.effect='none';self.last_attempt=None
        self.message='Last accepted letter removed. Show that sign again.'
