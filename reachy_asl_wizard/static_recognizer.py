"""AmimulBmeIU static classifier with its author's raw-landmark input format."""
import json
import time
from pathlib import Path
from types import SimpleNamespace


class StaticRecognizer:
    single_frame = True
    def __init__(self, threshold=.75):
        import keras
        import mediapipe as mp
        self.mp = mp
        self.threshold = threshold
        base = Path(__file__).parent / '.models'
        self.labels = json.loads((base / 'asl-static-labels.json').read_text())
        self.model = keras.models.load_model(base / 'asl-static.keras', compile=False, safe_mode=True)
        if self.model.input_shape[-1] != 63 or self.model.output_shape[-1] != len(self.labels):
            raise ValueError('Classifier shape does not match the landmark and label files')
        vision = mp.tasks.vision
        self.detector = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_path=str(base / 'hand_landmarker.task')),
            running_mode=vision.RunningMode.VIDEO, num_hands=1))
        self.timestamp = 0
        self.last_results = SimpleNamespace(right_hand_landmarks=None)
        self._sequence = []  # Shared adapter reset hook; this model has no temporal buffer.

    def process(self, frame):
        import cv2
        self.timestamp = max(self.timestamp + 1, int(time.monotonic() * 1000))
        # Bound landmark processing cost while preserving aspect ratio.
        height, width = frame.shape[:2]
        scale = min(1.0, 640 / width, 480 / height)
        if scale < 1:
            frame = cv2.resize(frame, (round(width * scale), round(height * scale)))
        result = self.detector.detect_for_video(self.mp.Image(
            image_format=self.mp.ImageFormat.SRGB, data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)), self.timestamp)
        self.hand_count = len(result.hand_landmarks)
        self.landmarks = result.hand_landmarks[0] if len(result.hand_landmarks) == 1 else None
        self.last_results = SimpleNamespace(right_hand_landmarks=self.landmarks)
        return self.last_results

    def predict(self, frame):
        import numpy as np
        self.process(frame)
        if not self.landmarks: return None, 0., None
        features = np.asarray([[v for p in self.landmarks for v in (p.x, p.y, p.z)]], dtype=np.float32)
        probs = self.model(features, training=False).numpy()[0]
        index = int(probs.argmax())
        confidence = float(probs[index])
        return (self.labels[index] if confidence >= min(self.threshold, .5) else None), confidence, probs

    def close(self):
        self.detector.close()
