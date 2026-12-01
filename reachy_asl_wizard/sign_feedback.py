"""Reference practice tips, not diagnoses of a student's unseen hand.
ASL University alphabet: https://www.lifeprint.com/asl101/fingerspelling/abc.htm
Natural signing variants exist; the operator can override a model misreading.
"""
HANDSHAPE_TIPS = {'A': ('Make a fist with your thumb resting alongside your fingers.', 'Keep your thumb beside the fist rather than across the front.'), 'E': ('Curl your fingers down above your thumb.', 'Bring your curled fingertips toward your thumb.'), 'H': ('Extend your index and middle fingers together, pointing sideways.', 'Fold your other fingers down and keep the two extended fingers together.'), 'I': ('Extend your pinky and fold the other fingers down.', 'Keep your pinky up while your thumb holds the other fingers folded.'), 'L': ('Extend your thumb and index finger to form an L.', 'Fold your middle, ring, and pinky fingers down.'), 'M': ('For the practice shape, tuck your thumb under three fingers: index, middle, and ring.', 'Keep those three fingers over your thumb, with your pinky folded.'), 'O': ('Curve your fingers and thumb together into a rounded O.', 'Bring your fingertips toward your thumb while keeping the shape rounded.'), 'R': ('Cross your index and middle fingers, folding the other fingers down.', 'Keep the two crossed fingers extended and your other fingers folded.'), 'S': ('Make a fist with your thumb across the front of your fingers.', 'Keep your thumb across the fist rather than beside it.'), 'T': ('Make a fist with your thumb tucked between your index and middle fingers.', 'Let the tip of your thumb show between your index and middle fingers.')}

def retry_guidance(letter, attempt=1):
    tips = HANDSHAPE_TIPS[letter]
    tip = tips[(max(1, int(attempt))-1) % len(tips)]
    openings = ("Let’s tune this spell", "A small adjustment for our spell", "We can work this magic together")
    opening = openings[(max(1,int(attempt))-1) % len(openings)]
    return f"{opening}. For {letter}: {tip} Try again when you’re ready."
