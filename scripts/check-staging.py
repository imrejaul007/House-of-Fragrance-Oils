"""Check the running loopback server without invoking writes or reading customer details."""
import json
from urllib.request import build_opener, HTTPRedirectHandler, ProxyHandler


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def verify(load):
    checks = {
        '/healthz': b'"ready"',
        '/': b'House of Fragrance Oils',
        '/research/': b'Fragrance research centre',
        '/research/studies/': b'Reviewed research studies',
        '/documents/': b'Technical document finder',
        '/faq/': b'Frequently asked sourcing questions',
        '/international/?q=SG': b'/contact/?country=sg',
        '/market-guides/sg/': b'Singapore Customs',
        '/pilot/': b'Fragrance oil sourcing pilot',
        '/robots.txt': b'Disallow: /',
    }
    for path, marker in checks.items():
        status, robots, body = load(path)
        if status != 200 or 'noindex' not in robots.lower() or marker not in body:
            raise RuntimeError('Unexpected staging response at '+path)
        if path == '/healthz' and json.loads(body).get('ready') is not True:
            raise RuntimeError('Database history is incomplete')
    return len(checks)


def fetch(path):
    opener = build_opener(ProxyHandler({}), NoRedirect())
    with opener.open('http://127.0.0.1:8000'+path, timeout=10) as response:
        return response.status, response.headers.get('X-Robots-Tag',''), response.read()


if __name__ == '__main__':
    print('Private staging checks passed', verify(fetch))
