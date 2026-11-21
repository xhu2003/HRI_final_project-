"""Download the pinned local model assets; existing files are reused."""
from pathlib import Path
import shutil
from urllib.request import urlopen

BASE = Path(__file__).parent / '.models'
REVISION = '84e5004b2603413b02d673faa30874fee132384a'
FILES = {
    'siglip-asl/config.json': f'https://huggingface.co/prithivMLmods/Alphabet-Sign-Language-Detection/resolve/{REVISION}/config.json',
    'siglip-asl/preprocessor_config.json': f'https://huggingface.co/prithivMLmods/Alphabet-Sign-Language-Detection/resolve/{REVISION}/preprocessor_config.json',
    'siglip-asl/model.safetensors': f'https://huggingface.co/prithivMLmods/Alphabet-Sign-Language-Detection/resolve/{REVISION}/model.safetensors',
    'hand_landmarker.task': 'https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task',
    'kokoro-v1.0.int8.onnx': 'https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/kokoro-v1.0.int8.onnx',
    'voices-v1.0.bin': 'https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/voices-v1.0.bin',
}

def main():
    for name, url in FILES.items():
        target = BASE / name
        if target.exists() and target.stat().st_size: continue
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(target.name + '.download')
        print(f'Downloading {name}', flush=True)
        try:
            with urlopen(url, timeout=120) as response, temporary.open('wb') as output:
                shutil.copyfileobj(response, output)
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)
    print('Model assets ready.')

if __name__ == '__main__': main()
