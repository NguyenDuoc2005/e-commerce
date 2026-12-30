"""Read-only readiness snapshot, with no credentials or database access."""

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'demo_seed'))
from runtime import PORTS


def check_status():
    def health(item):
        name, port = item
        path = '/health/ready' if name == 'chatbot' else '/actuator/health'
        try:
            with urllib.request.urlopen(f'http://127.0.0.1:{port}{path}', timeout=3) as response:
                status = json.load(response).get('status', 'UNKNOWN')
        except Exception:
            status = 'UNAVAILABLE'
        return {'service': name, 'port': port, 'status': status}
    with ThreadPoolExecutor(max_workers=6) as executor:
        return list(executor.map(health, {**PORTS, 'chatbot': 8092}.items()))


if __name__ == '__main__':
    values = check_status()
    print(json.dumps(values, indent=2))
    sys.exit(0 if all(row['status'] == 'UP' for row in values) else 1)
