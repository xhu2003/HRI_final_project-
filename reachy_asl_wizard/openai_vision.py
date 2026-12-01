"""Small bounded OpenAI client. No game answer or conversation enters recognition."""
import base64
import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

DEFAULT_MODEL = 'gpt-5.4-2026-03-05'
DIALOGUE_MODEL = 'gpt-5.4-mini-2026-03-17'
ALPHABET = list('AEHILMORST')
PROMPT = '''Identify the static ASL fingerspelling handshape in these consecutive,
unmirrored camera crops of one held sign. Read the actual fingers and thumb,
including their orientation; either hand and palm/back views are possible.
Do not infer a word. Return unclear for motion, an incomplete/occluded hand,
an unsupported letter, or ambiguous shapes. Distinguish M/S/E/A by thumb placement,
and H/R/I/L/T/O by finger configuration. The allowed letters are A,E,H,I,L,M,O,R,S,T.
Return only the requested structured classification. Never guess to fill a slot.'''


def response_json(content, schema, *, model=DIALOGUE_MODEL, instructions=None, max_output_tokens=160, timeout=12):
    key = os.environ.get('OPENAI_API_KEY', '').strip()
    if not key:
        raise RuntimeError('Set OPENAI_API_KEY on this computer before using OpenAI recognition.')
    payload = {'model': model, 'store': False,
               'input': [{'role': 'user', 'content': content}],
               'max_output_tokens': max_output_tokens,
               'text': {'format': {'type': 'json_schema', 'name': 'result',
                                   'strict': True, 'schema': schema}}}
    if model.startswith('gpt-5.4'):
        payload['reasoning'] = {'effort': 'none'}
    if instructions:
        payload['instructions'] = instructions
    request = Request('https://api.openai.com/v1/responses',
                      data=json.dumps(payload).encode(),
                      headers={'Authorization': 'Bearer ' + key,
                               'Content-Type': 'application/json'})
    try:
        with urlopen(request, timeout=timeout) as reply:
            result = json.load(reply)
    except HTTPError as exc:
        # Do not include request headers, image bodies, or API keys in errors/logs.
        if exc.code == 429:
            raise RuntimeError('OpenAI rate/quota limit. Reading paused; check API billing or try later.') from None
        raise RuntimeError(f'OpenAI request failed (HTTP {exc.code}). Check key, model access and API billing.') from None
    except (URLError, TimeoutError):
        raise RuntimeError('OpenAI connection timed out or is unavailable. Reading paused.') from None
    if result.get('status') != 'completed':
        raise RuntimeError('OpenAI returned an incomplete response; no letter recorded.')
    texts = [part['text'] for item in result.get('output', [])
             for part in item.get('content', []) if part.get('type') == 'output_text']
    try:
        return json.loads(''.join(texts))
    except (ValueError, TypeError):
        raise RuntimeError('OpenAI returned no valid classification; no letter recorded.') from None


def classify(jpegs, model=DEFAULT_MODEL):
    content = [{'type': 'input_text', 'text': PROMPT}]
    content += [{'type': 'input_image', 'detail': 'high',
                 'image_url': 'data:image/jpeg;base64,' + base64.b64encode(jpeg).decode()}
                for jpeg in jpegs]
    result = response_json(content, {
        'type': 'object', 'properties': {
            'letter': {'type': 'string', 'enum': ALPHABET + ['unclear']}},
        'required': ['letter'], 'additionalProperties': False}, model=model)
    letter = result.get('letter')
    if letter not in ALPHABET + ['unclear']:
        raise RuntimeError('Invalid recognition label; no letter recorded.')
    return None if letter == 'unclear' else letter
