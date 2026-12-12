"""Local SigLIP ASL image classifier, gated by visible-hand detection."""
import time
from pathlib import Path
from types import SimpleNamespace
from static_recognizer import StaticRecognizer


class ImageRecognizer(StaticRecognizer):
    single_frame = True

    def __init__(self, threshold=.75):
        import os
        os.environ['USE_TF'] = '0'
        import mediapipe as mp
        import torch
        from transformers import SiglipForImageClassification, SiglipImageProcessor
        self.mp = mp
        self.torch = torch
        self.threshold = threshold
        base = Path(__file__).parent / '.models'
        self.processor = SiglipImageProcessor.from_pretrained(base / 'siglip-asl', local_files_only=True)
        self.model = SiglipForImageClassification.from_pretrained(
            base / 'siglip-asl', local_files_only=True, use_safetensors=True).eval()
        self.device = 'mps' if torch.backends.mps.is_available() else 'cpu'
        self.model.to(self.device)
        # Compile/warm the device before reporting Ready, not on the first sign.
        with torch.inference_mode():
            self.model(pixel_values=torch.zeros(1, 3, 224, 224, device=self.device)).logits.cpu()
        self.labels = [self.model.config.id2label[i] for i in range(self.model.config.num_labels)]
        if self.labels != list('ABCDEFGHIJKLMNOPQRSTUVWXYZ'):
            raise ValueError('Unexpected SigLIP label mapping')
        vision = mp.tasks.vision
        self.detector = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_path=str(base / 'hand_landmarker.task')),
            running_mode=vision.RunningMode.VIDEO, num_hands=2))
        self.timestamp = 0
        self.last_results = SimpleNamespace(right_hand_landmarks=None)
        self._sequence = []
        self.inference_ms = None

    def predict(self, frame):
        import cv2
        import numpy as np
        from PIL import Image
        self.process(frame)
        if not self.landmarks: return None, 0., None
        height, width = frame.shape[:2]
        xs = [p.x * width for p in self.landmarks]
        ys = [p.y * height for p in self.landmarks]
        # Isolate the visible hand from the room, with padding around fingers.
        side = max(max(xs)-min(xs), max(ys)-min(ys)) * 1.6
        if side < 32: return None, 0., None
        cx, cy = (max(xs)+min(xs))/2, (max(ys)+min(ys))/2
        x0, y0 = max(0, int(cx-side/2)), max(0, int(cy-side/2))
        x1, y1 = min(width, int(cx+side/2)), min(height, int(cy+side/2))
        crop = frame[y0:y1, x0:x1]
        if not crop.size: return None, 0., None
        image = Image.fromarray(cv2.cvtColor(crop, cv2.COLOR_BGR2RGB))
        inputs = self.processor(images=image, return_tensors='pt')
        inputs = {key: value.to(self.device) for key, value in inputs.items()}
        started = time.monotonic()
        with self.torch.inference_mode():
            logits = self.model(**inputs).logits
            probabilities = logits.softmax(dim=-1)[0].float().cpu().numpy()
        self.inference_ms = (time.monotonic()-started)*1000
        index = int(np.argmax(probabilities))
        confidence = float(probabilities[index])
        return (self.labels[index] if confidence >= self.threshold else None), confidence, probabilities
