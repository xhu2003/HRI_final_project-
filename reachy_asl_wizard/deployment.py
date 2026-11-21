"""Connection settings and read-only physical robot preflight."""
import json
from urllib.request import urlopen


def check_physical(host, port):
    with urlopen(f'http://{host}:{port}/api/daemon/status', timeout=5) as response:
        status = json.load(response)
    if 'simulation_enabled' not in status or 'mockup_sim_enabled' not in status:
        raise ValueError('Daemon does not report simulation status; physical connection cannot be verified.')
    if status['simulation_enabled'] or status['mockup_sim_enabled']:
        raise ValueError('Deployment requires a physical Reachy. This daemon is running a simulator.')
    if status.get('state') != 'running':
        raise ValueError(f"Robot daemon is not running: {status.get('state')}")
    return status
