"""Small, deterministic game state machine. Robot effects are handled separately."""

import time


class Game:
    def __init__(self, config, now=None):
        self.config = config
        self.clock = now or time.monotonic
        self.reset()

    def reset(self):
        self.state = "ready"
        self.word = self.config.get("default_word", self.config.get("example_word", next(iter(self.config["word_bank"]))))
        self.letters = []
        self.retry_used = False
        self.error_count = 0
        self.started = None
        self.message = "Choose a spell word and press Start. Letter pairs: EL, MS, RH, OA, IT."
        self.effect = "idle"

    def remaining(self):
        if self.started is None:
            return self.config["round_seconds"]
        return max(0, int(self.config["round_seconds"] - (self.clock() - self.started)))

    def tick(self):
        if self.state not in ("ready", "review", "finished") and self.remaining() <= 0:
            self.state = "review"
            self.message = f"Time is up. The spell was {self.word}. Thank you, wizards! Review the signs and spell the word together."
            self.effect = "timeout"
            return True
        return False

    def start(self, word):
        if self.state != "ready" or word not in self.config["word_bank"]:
            raise ValueError("Reset first, then select a configured word")
        self.word = word
        self.letters = []
        self.started = self.clock()
        self.retry_used = False
        self.error_count = 0
        self.state = "show_letters"
        self.message = self.config["word_bank"][word]["intro"]
        self.effect = "intro"

    def letter(self, letter):
        self.tick()
        if self.state != "show_letters":
            raise ValueError("Letters can be entered only during a spell attempt")
        letter = letter.strip().upper()
        if len(letter) != 1 or not letter.isalpha() or not letter.isascii():
            raise ValueError("Enter one A–Z letter")
        if len(self.letters) >= len(self.word):
            raise ValueError("The planned word already has enough letters; use Undo or Submit")
        self.letters.append(letter)
        self.message = f"Letter {len(self.letters)} of {len(self.word)} received. Keep going silently."
        self.effect = "none"

    def uncertain_letter(self):
        self.tick()
        if self.state != "show_letters":
            raise ValueError("No letter is being shown now")
        self.message = "I could not see that handshape clearly. Please show the same letter again. No try was used."
        self.effect = "uncertain_letter"

    def undo(self):
        if self.state != "show_letters" or not self.letters:
            raise ValueError("There is no letter to undo")
        self.letters.pop()
        self.message = "Last letter removed. Show it again."
        self.effect = "none"

    def submit(self):
        self.tick()
        if self.state != "show_letters":
            raise ValueError("Start or Retry before submitting")
        self.state = "checking"
        self.message = "The wand is pointed. Casting... Guide: choose the observed result."
        self.effect = "cast"

    def result(self, result):
        self.tick()
        if self.state != "checking" or result not in ("correct", "incorrect", "uncertain", "auto"):
            raise ValueError("Submit first, then choose a result")
        if result == "auto":
            result = "correct" if len(self.letters) == len(self.word) and "".join(self.letters) == self.word else "incorrect"
        if result == "correct":
            self.state = "review"
            self.message = self.config["word_bank"][self.word]["success"] + " Review the signs and spell the word together."
            self.effect = "success"
        elif result == "uncertain":
            self.state = "show_letters"
            self.letters = []
            self.message = "The magic was fuzzy. Please show the whole spell again. No try was used."
            self.effect = "uncertain"
        elif not self.retry_used:
            self.state = "retry"
            self.error_count = sum(actual != expected for actual, expected in zip(self.letters, self.word)) + abs(len(self.letters)-len(self.word))
            if self.error_count:
                count = 'One letter needs' if self.error_count == 1 else f'{self.error_count} letters need'
                self.message = f"{count} another try. Let's try the whole spell once more."
            else:
                self.message = self.config["word_bank"][self.word]["hint"]
            self.effect = "hint"
        else:
            self.state = "review"
            self.message = f"Thank you for trying. The spell was {self.word}. Review the signs and spell the word together."
            self.effect = "finish"

    def retry(self):
        self.tick()
        if self.state != "retry":
            raise ValueError("Retry is available only after the first confident error")
        self.retry_used = True
        self.error_count = 0
        self.letters = []
        self.state = "show_letters"
        self.message = "Show the complete spell once more. Take turns, one held handshape at a time."
        self.effect = "retry"
