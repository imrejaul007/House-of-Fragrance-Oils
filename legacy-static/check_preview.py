from playwright.sync_api import sync_playwright
from pathlib import Path
from urllib.parse import urlparse
import mimetypes, os
root=Path(__file__).parent/'site'
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_BIN') or None)
 page=b.new_page(viewport={'width':1440,'height':1000}); errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
 base='https://hfo-preview.test'
 def serve(route):
  u=urlparse(route.request.url);p=root/u.path.lstrip('/');p=p/'index.html' if p.is_dir() else p
  if p.resolve().is_relative_to(root.resolve()) and p.is_file():route.fulfill(status=200,content_type=mimetypes.guess_type(p)[0] or 'application/octet-stream',body=p.read_bytes())
  else:route.fulfill(status=404,body='Not found')
 page.route(base+'/**',serve)
 page.goto(base)
 page.goto(base+'/shop/?q=cedar');assert page.locator('#catalog-results .product').count()==1
 page.goto(base+'/finder/');page.select_option('#family','Floral');assert page.locator('#finder-results .product').count()==1
 page.goto(base+'/products/velvet-rose/');page.fill('#qty','3');page.click('[data-add]');assert 'Added' in page.locator('#added').inner_text()
 page.goto(base+'/quick-order/');page.locator('.orderrow').first.locator('input').fill('2');page.click('#quick-add');assert '1 lines' in page.locator('#quick-status').inner_text()
 page.goto(base+'/cart/');assert 'Qty 5' in page.locator('#basket').inner_text()
 with page.expect_download() as dl:page.click('#export')
 assert dl.value.suggested_filename=='hfo-quote-request.csv'
 page.click('[data-remove]');assert 'empty' in page.locator('#basket').inner_text()
 for path,expected in [('batch','Fragrance: 160 g'),('blend','Component 1: 50 g'),('spray','Total: 1,000 g'),('cost','Target price: 15')]:
  page.goto(base+'/tools/'+path+'/');assert expected in page.locator('#result').inner_text(),(path,page.locator('#result').inner_text())
 page.goto(base+'/tools/blend/');page.fill('#r1','40');page.click('#calculate');assert '100%' in page.locator('#result').inner_text()
 page.goto(base+'/contact/');page.fill('[name=name]','Example');page.fill('[name=email]','demo@example.com');page.fill('[name=country]','India');page.fill('[name=request]','Demo request')
 with page.expect_download() as dl:page.click('#enquiry button')
 assert dl.value.suggested_filename=='hfo-enquiry.json'
 page.set_viewport_size({'width':390,'height':844});page.goto(base);assert page.evaluate('document.documentElement.scrollWidth <= innerWidth');assert not errors,errors
 print('PASS: desktop and mobile homepage, search, finder, PDP, quick order, basket persistence/removal, CSV, all four calculators, invalid blend, enquiry JSON, no JS errors.')
 b.close()
