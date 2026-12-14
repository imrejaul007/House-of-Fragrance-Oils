"""Disposable CI browser verification, not a production endpoint test."""
import os, subprocess, sys, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
assert os.environ.get('PGDATABASE','').endswith('_test'), 'test database only'
root='http://127.0.0.1:8099'
server=subprocess.Popen([sys.executable,'-m','gunicorn','--bind','127.0.0.1:8099','--workers','1','app:app'])
try:
    for _ in range(60):
        try:
            with urllib.request.urlopen(root+'/healthz',timeout=1) as r:
                if r.status==200:break
        except OSError:time.sleep(.5)
    else:raise RuntimeError('Server not ready')
    with sync_playwright() as p:
        browser=p.chromium.launch()
        for width,height in [(1440,900),(390,844)]:
            page=browser.new_page(viewport={'width':width,'height':height})
            errors=[]
            page.on('pageerror',lambda error:errors.append(str(error)))
            for path in ('/','/finder/','/learn/','/tools/batch/','/tools/ifra-check/','/tools/wick-selector/','/l/ar/buying-guide/'):
                r=page.goto(root+path,wait_until='networkidle')
                assert r and r.status==200,(width,path,r.status if r else None)
                assert page.locator('h1').is_visible(),(width,path,'missing heading')
                assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 2'),(width,path,'horizontal overflow')
            page.goto(root+'/tools/batch/')
            page.locator('input[name=mass]').fill('1000')
            page.locator('input[name=load]').fill('5')
            page.locator('#calculator button').click()
            assert '50.00 g' in page.locator('#result').inner_text()
            page.goto(root+'/finder/')
            page.locator('input[name=q]').fill('fixture')
            page.locator('input[name=evidence]').check()
            page.get_by_role('button',name='Apply filters').click()
            page.wait_for_load_state('networkidle')
            assert 'evidence=1' in page.url
            assert not errors,errors
            page.close()
        browser.close()
    print('Desktop and mobile browser smoke checks passed')
finally:
    server.terminate()
    try:server.wait(timeout=10)
    except subprocess.TimeoutExpired:server.kill();server.wait()
