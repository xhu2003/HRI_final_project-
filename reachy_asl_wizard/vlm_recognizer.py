"""Hand presence/stability locally; one VLM call per held sign, not per frame."""
import os
import time
from pathlib import Path
from types import SimpleNamespace
from static_recognizer import StaticRecognizer
from openai_vision import classify, DEFAULT_MODEL


class VLMRecognizer(StaticRecognizer):
    single_frame = True
    vlm = True

    def __init__(self, threshold=.75):
        if not os.environ.get('OPENAI_API_KEY', '').strip():
            raise RuntimeError('OPENAI_API_KEY is missing. Set it locally, or select --recognizer local.')
        import mediapipe as mp
        self.mp = mp
        vision = mp.tasks.vision
        self.detector = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_path=str(
                Path(__file__).parent / '.models/hand_landmarker.task')),
            running_mode=vision.RunningMode.VIDEO, num_hands=2))
        self.timestamp = 0
        self.landmarks = None
        self.last_results = SimpleNamespace(right_hand_landmarks=None)
        self._sequence = []
        self.reset_hold()
        self.model_name = os.environ.get('REACHY_OPENAI_MODEL', DEFAULT_MODEL)
        self.last_progress = 0

    def reset_hold(self):
        self.previous = None
        self.held_since = None
        self.crops = []

    def observe(self, issue):
        changed = getattr(self,'observation',None) != issue
        self.observation = issue
        now = time.monotonic()
        if hasattr(self, 'guidance_callback') and (changed or now-getattr(self,'observation_sent',0)>.5):
            self.guidance_callback(issue)
            self.observation_sent = now

    def idle_observation(self, frame):
        import numpy as np
        self.process(frame)
        if not self.landmarks:
            self.observe('multiple_hands' if getattr(self,'hand_count',0)>1 else 'no_hand')
            return
        h,w = frame.shape[:2]
        points = np.array([(p.x,p.y) for p in self.landmarks])
        xs,ys = points[:,0]*w,points[:,1]*h
        if max(float(np.ptp(xs)),float(np.ptp(ys)))*1.6 < 75:
            issue = 'too_small'
        elif xs.min()<5 or ys.min()<5 or xs.max()>w-5 or ys.max()>h-5:
            issue = 'clipped'
        else:
            previous = getattr(self,'idle_previous',None)
            movement = (float(np.max(np.linalg.norm(points-previous,axis=1))) /
                        max(float(np.ptp(points[:,0])),float(np.ptp(points[:,1])),.05)) if previous is not None else 0
            issue = 'moving' if movement>.12 else 'steady'
        self.idle_previous = points
        self.observe(issue)

    def predict(self, frame):
        import cv2
        import numpy as np
        self.process(frame)
        if hasattr(self, 'progress_callback') and time.monotonic()-self.last_progress >= .5:
            self.progress_callback('Hand detected · hold the sign steady…' if self.landmarks
                                   else 'Keep exactly one whole signing hand in the camera view.')
            self.last_progress = time.monotonic()
        if not self.landmarks:
            self.observe('multiple_hands' if getattr(self,'hand_count',0)>1 else 'no_hand')
            self.reset_hold()
            return None, 0., None
        h, w = frame.shape[:2]
        points = np.array([(p.x, p.y) for p in self.landmarks])
        span = max(float(np.ptp(points[:, 0])), float(np.ptp(points[:, 1])))
        movement = (float(np.max(np.linalg.norm(points-self.previous, axis=1))) / max(span, .05)
                    if self.previous is not None else 1.)
        self.previous = points
        self.observe('moving' if movement > .12 else 'steady')
        if movement > .12 or self.held_since is None:
            self.held_since = time.monotonic()
            self.crops = []
        xs, ys = points[:, 0]*w, points[:, 1]*h
        side = max(float(np.ptp(xs)), float(np.ptp(ys))) * 1.6
        cx, cy = (xs.max()+xs.min())/2, (ys.max()+ys.min())/2
        # Never ask the cloud to interpret a hand clipped by the sensor edge.
        if side < 75 or xs.min() < 5 or ys.min() < 5 or xs.max() > w-5 or ys.max() > h-5:
            self.observe('too_small' if side < 75 else 'clipped')
            self.reset_hold()
            return None, 0., None
        crop = frame[max(0, int(cy-side/2)):min(h, int(cy+side/2)),
                     max(0, int(cx-side/2)):min(w, int(cx+side/2))]
        if not crop.size:
            return None, 0., None
        scale = min(1., 512/max(crop.shape[:2]))
        crop = cv2.resize(crop, (round(crop.shape[1]*scale), round(crop.shape[0]*scale)))
        ok, jpeg = cv2.imencode('.jpg', crop, [cv2.IMWRITE_JPEG_QUALITY, 90])
        if not ok:
            return None, 0., None
        now = time.monotonic()
        if not self.crops or now-self.crops[-1][0] >= .25:
            self.crops.append((now, jpeg.tobytes()))
            self.crops = self.crops[-2:]
        if now-self.held_since < .6 or len(self.crops) < 2:
            return None, 0., None
        if hasattr(self, 'progress_callback'):
            self.progress_callback('Hand steady · OpenAI is reading two fresh hand crops…')
        self.observe('reading')
        self.attempted = True
        started = time.monotonic()
        letter = classify([jpeg for _, jpeg in self.crops], self.model_name)
        self.inference_ms = round((time.monotonic()-started)*1000)
        self.observe('recognized' if letter else 'unclear')
        self.reset_hold()
        # No fabricated confidence: the VLM returns a label or abstains.
        return letter, None, None
