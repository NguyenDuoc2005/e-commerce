"""Read-only local smoke. Never seeds, reindexes, places orders or restarts services."""

from pathlib import Path
import sys
import urllib.request

tools = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(tools / 'local'))
sys.path.insert(0, str(tools / 'demo_seed'))
from status import check_status
from search import request, verify_history
from sql import SeedError


def main():
    health = check_status()
    if any(value['status'] != 'UP' for value in health):
        raise SeedError('Some services are unavailable; run dev.ps1 status')
    print(f'PASS {len(health)} services ready')
    products = request('/api/v1/permitall/products/search?page=0&size=20')
    if products.get('totalElements', 0) < 4:
        raise SeedError('Expected demo products in search; run seed verification')
    print('PASS demo products searchable')
    verify_history()
    for path in ('/trang-chu', '/san-pham', '/admin/login'):
        with urllib.request.urlopen('http://127.0.0.1:6688' + path, timeout=5) as response:
            if response.status != 200:
                raise SeedError('Frontend route unavailable')
    print('PASS frontend routes; smoke complete (no business writes)')


if __name__ == '__main__':
    try:
        main()
    except (SeedError, OSError, ValueError, KeyError) as error:
        print('smoke: ' + str(error), file=sys.stderr)
        sys.exit(1)
