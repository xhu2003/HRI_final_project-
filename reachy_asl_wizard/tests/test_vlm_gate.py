import unittest
from types import SimpleNamespace
from unittest.mock import patch
try:
    import numpy as np
    import cv2
except ImportError:
    np = cv2 = None
from vlm_recognizer import VLMRecognizer


@unittest.skipIf(np is None or cv2 is None, 'Run with .venv_asl for image-gate checks')
class GateTest(unittest.TestCase):
    def recognizer(self, landmarks):
        model = VLMRecognizer.__new__(VLMRecognizer)
        model.process = lambda frame: None
        model.landmarks = landmarks
        model.reset_hold()
        model.model_name = 'test'
        model.attempted = False
        return model

    def test_no_hand_never_calls_api(self):
        model = self.recognizer(None)
        with patch('vlm_recognizer.classify') as api:
            self.assertEqual(model.predict(np.zeros((480,640,3), dtype=np.uint8)), (None,0.,None))
            api.assert_not_called()

    def test_steady_hand_sends_two_crops_after_hold(self):
        points = [SimpleNamespace(x=.35+(i%4)*.06, y=.3+(i//4)*.04) for i in range(21)]
        model = self.recognizer(points)
        frame = np.zeros((480,640,3), dtype=np.uint8)
        now = [10.]
        with patch('vlm_recognizer.time.monotonic', side_effect=lambda:now[0]), patch('vlm_recognizer.classify',return_value='H') as api:
            model.predict(frame)
            now[0] += .3; model.predict(frame)
            api.assert_not_called()
            now[0] += .35
            letter, confidence, _ = model.predict(frame)
            self.assertEqual(letter, 'H')
            self.assertIsNone(confidence)
            self.assertEqual(len(api.call_args.args[0]), 2)
            self.assertTrue(model.attempted)
            for crop in api.call_args.args[0]:
                self.assertLessEqual(max(cv2.imdecode(np.frombuffer(crop,np.uint8),cv2.IMREAD_COLOR).shape),512)

    def test_clipped_hand_never_calls_api(self):
        model = self.recognizer([SimpleNamespace(x=0., y=.3),SimpleNamespace(x=.4,y=.6)])
        with patch('vlm_recognizer.classify') as api:
            for _ in range(10): model.predict(np.zeros((480,640,3), dtype=np.uint8))
            api.assert_not_called()


if __name__ == '__main__': unittest.main()
