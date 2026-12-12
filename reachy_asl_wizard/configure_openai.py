"""Enter the API key locally without echoing it or putting it in shell history."""
import getpass
import os
from pathlib import Path

KEY_FILE = Path(__file__).parent / '.openai-key'


def load_key():
    if not os.environ.get('OPENAI_API_KEY') and KEY_FILE.exists():
        os.environ['OPENAI_API_KEY'] = KEY_FILE.read_text().strip()


if __name__ == '__main__':
    key = getpass.getpass('OpenAI API key (hidden): ').strip()
    if not key or any(c.isspace() for c in key):
        raise SystemExit('No valid key entered. Nothing saved.')
    # Restrictive permissions apply from creation, including when replacing a key.
    fd = os.open(KEY_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.fchmod(fd, 0o600)
    with os.fdopen(fd, 'w') as output:
        output.write(key+'\n')
    print('Key saved locally in the ignored .openai-key file. Never share that file.')
