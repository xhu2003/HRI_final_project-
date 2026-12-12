"""Generate a reusable character voice pack ahead of play, with no runtime LLM wait."""
import json
from pathlib import Path
from openai_vision import response_json

BASE = Path(__file__).parent
PACK = BASE / '.models/personality.json'


def load_pack():
    try:
        return validate(json.loads(PACK.read_text()))
    except (OSError, ValueError, TypeError):
        return {}


def validate(pack):
    if not isinstance(pack, dict) or set(pack) != {'intro', 'success', 'retry'}:
        raise ValueError('Personality pack needs intro, success, and retry lines.')
    for lines in pack.values():
        if not isinstance(lines, list) or len(lines) != 3:
            raise ValueError('Provide three variants per event.')
        if any(not isinstance(line, str) or not 1 <= len(line.split()) <= 32 for line in lines):
            raise ValueError('Personality lines must contain 1–32 words.')
    return pack


def main():
    from configure_openai import load_key
    load_key()
    prompt = (BASE / 'personality_prompt.txt').read_text()
    schema = {'type': 'object', 'properties': {
        cue: {'type': 'array', 'items': {'type': 'string'}, 'minItems': 3, 'maxItems': 3}
        for cue in ('intro', 'success', 'retry')},
        'required': ['intro', 'success', 'retry'], 'additionalProperties': False}
    pack = validate(response_json([{'type': 'input_text', 'text': prompt}], schema,
                                  max_output_tokens=900))
    PACK.parent.mkdir(exist_ok=True)
    temporary = PACK.with_suffix('.new.json')
    temporary.write_text(json.dumps(pack, indent=2)+'\n')
    temporary.replace(PACK)
    print('Character lines prepared. Restart the app to prepare their local voice clips.')


if __name__ == '__main__':
    main()
