"""Check legacy route coverage without serving or importing example inventory."""
from pathlib import Path
import json
import sys

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root.parent))
from app import app

routes = json.loads((root / 'site/route-manifest.json').read_text())
adapter = app.url_map.bind('localhost')
examples = set()
for path in routes:
    source = root / 'site' / path.strip('/') / 'index.html'
    if not source.is_file() or 'noindex' not in source.read_text():
        raise RuntimeError('Unprotected or missing prototype route ' + path)
    if path.startswith('/products/'):
        examples.add(path)
        continue
    endpoint, args = adapter.match(path)
    if endpoint == 'info' and args['info'] != 'cart':
        from content_library import BUSINESS_CONTENT
        if args['info'] not in BUSINESS_CONTENT:
            raise RuntimeError('Missing storefront page ' + path)
if len(set(routes)) != 123 or len(examples) != 21:
    raise RuntimeError('Prototype inventory changed')
print(f'{len(routes)-len(examples)} shared routes, {len(examples)} excluded demo products')
