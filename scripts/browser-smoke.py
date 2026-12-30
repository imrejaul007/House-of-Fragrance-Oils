"""Disposable CI browser verification, not a production endpoint test."""
import os, subprocess, sys, time, urllib.request, uuid
import psycopg
from pathlib import Path
from playwright.sync_api import sync_playwright
assert os.environ.get('PGDATABASE','').endswith('_test'), 'test database only'
root='http://127.0.0.1:8099'
pack_fixture='browser-packs-'+uuid.uuid4().hex
with psycopg.connect() as conn:
    pid=conn.execute("""INSERT INTO products(slug,name,description,state,collection_id)
        VALUES(%s,'ZZZ pack selection fixture','Disposable browser fixture','approved',
            (SELECT id FROM collections WHERE slug='candle-and-wax-melt-oils' LIMIT 1))
        RETURNING id""",(pack_fixture,)).fetchone()[0]
    for j in (1,2):
        conn.execute("""INSERT INTO variants(product_id,sku,pack_label,weight_g,active,available_qty)
            VALUES(%s,%s,%s,%s,true,0)""",(pid,pack_fixture+'-'+str(j),str((100,250)[j-1])+' ml',100*j))
server=subprocess.Popen([sys.executable,'-m','gunicorn','--bind','127.0.0.1:8099','--workers','1','app:app'])
try:
    for _ in range(60):
        try:
            with urllib.request.urlopen(root+'/healthz',timeout=1) as r:
                if r.status==200:break
        except OSError:time.sleep(.5)
    else:raise RuntimeError('Server not ready')
    with sync_playwright() as p:
        for width,height in [(1440,900),(390,844),(768,1024),(360,800)]:
            browser=p.chromium.launch()
            errors=[]
            def fresh_page():
                page=browser.new_page(viewport={'width':width,'height':height})
                page.on('pageerror',lambda error:errors.append(str(error)))
                return page
            page=fresh_page()
            for index,path in enumerate(('/','/research/','/documents/','/faq/','/international/','/market-guides/sg/','/pilot/','/samples/','/wholesale/','/projects/','/projects/candles/','/cookies/','/privacy/','/compare/','/finder/','/learn/','/tools/batch/','/tools/ifra-check/','/tools/wick-selector/','/l/ar/buying-guide/','/basket/','/account/','/quick-order/','/languages/','/l/fr/shop/','/market-guides/','/contact/','/collections/fragrance-oils/floral/','/market-guides/ae/')):
                if index and index%7==0:
                    page.close()
                    page=fresh_page()
                r=page.goto(root+path,wait_until='load')
                assert r and r.status==200,(width,path,r.status if r else None)
                assert page.locator('h1').is_visible(),(width,path,'missing heading')
                assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 2'),(width,path,'horizontal overflow')
            page.close()
            page=fresh_page()
            page.goto(root+'/international/')
            page.locator('.resources input[name=q]').fill('SG')
            page.locator('.resource-search button').click()
            assert page.locator('.place-grid article').count()==1
            page.locator('.place-grid a[href="/market-guides/sg/"]').click()
            page.locator('main a[href="/contact/?country=sg"]').first.click()
            assert page.locator('input[name=country]').input_value()=='Singapore'
            page.goto(root+'/faq/?topic=Wax')
            assert page.locator('.answer-row').count()==7
            answer_key=page.locator('.answer-row').first.get_attribute('id')
            page.locator('.answer-row a').first.click()
            page.wait_for_url(root+'/faq/#'+answer_key)
            page.locator('.answer-row:target').wait_for(state='visible')
            assert page.locator('.answer-row:target').get_attribute('id')==answer_key
            for brand_path in ('/', '/l/ar/buying-guide/', '/basket/'):
                page.goto(root+brand_path)
                assert page.locator('link[href="/static/brand/tokens.css"]').count()==1
                assert page.evaluate("getComputedStyle(document.body).getPropertyValue('--hfo-forest').trim()") == '#492033', (width,brand_path,'brand tokens missing')
                assert page.evaluate("getComputedStyle(document.body).getPropertyValue('--brand').trim()") == '#492033'
            page.goto(root+'/')
            if width<=760:page.locator('.mobile-nav-toggle').click()
            menu=page.locator('.department-menu').first
            menu.locator('summary').click()
            assert menu.locator('.mega-panel').is_visible()
            assert menu.get_by_role('link',name='All fragrance oils',exact=True).is_visible()
            page.keyboard.press('Escape')
            assert not menu.locator('.mega-panel').is_visible()
            assert page.locator('.department-tile').count()==7
            assert page.locator('#families a').count()==9
            assert page.locator('.essence a[href="/finder/"]').is_visible()
            assert page.locator('.essence a[href="/collections/fragrance-oils/"]').is_visible()
            assert page.get_by_role('link',name='Full catalog →',exact=True).is_visible()
            assert page.locator('main a[href="/shop/"]').count() >= 1
            assert page.locator('.application-discovery-card').count()==6
            query=page.locator('#global-q')
            query.fill('candle')
            panel=page.locator('#search-suggestions')
            panel.locator('a').first.wait_for(state='visible',timeout=10000)
            assert panel.locator('a').count()<=11
            assert panel.get_by_role('link',name='Search the full catalog',exact=True).is_visible()
            query.press('ArrowDown')
            assert panel.locator('a').first.evaluate('(a)=>document.activeElement===a')
            page.keyboard.press('End')
            assert panel.locator('a').last.evaluate('(a)=>document.activeElement===a')
            page.keyboard.press('Home')
            page.keyboard.press('ArrowUp')
            assert query.evaluate('(input)=>document.activeElement===input')
            query.press('ArrowDown')
            page.keyboard.press('Escape')
            assert not panel.is_visible()
            assert query.evaluate('(input)=>document.activeElement===input')
            query.fill('candles')
            panel.locator('a').first.wait_for(state='visible',timeout=10000)
            query.press('Enter')
            page.wait_for_url('**/shop/?q=candles')
            if width==390:
                nojs=browser.new_page(viewport={'width':width,'height':height},java_script_enabled=False)
                nojs.goto(root+'/')
                nojs.locator('#global-q').fill('candle')
                nojs.locator('.global-search button').click()
                nojs.wait_for_url('**/shop/?q=candle')
                assert not nojs.locator('#search-suggestions').is_visible()
                nojs.close()
            page.goto(root+'/')
            assert page.locator('.essence img').evaluate('(img)=>img.complete && img.naturalWidth > 0')
            assert page.evaluate('''() => {
                const logo = document.querySelector('.shop-header .house-name').getBoundingClientRect();
                const search = document.querySelector('.global-search').getBoundingClientRect();
                return logo.right <= search.left || logo.bottom <= search.top;
            }'''),(width,'search obscures wordmark')
            source=page.locator('.essence img').evaluate('img => img.currentSrc')
            assert source.startswith(root+'/static/brand/essence')
            response=page.request.get(source)
            assert response.ok and response.headers['content-type'].startswith('image/webp')
            size=len(response.body())
            print('Selected WebP bytes',width,size)
            assert 0<size<245760
            for purpose,phrase in [('samples','paid evaluation'),('wholesale','quote wholesale')]:
                page.goto(root+'/'+purpose+'/')
                page.locator(f'main a[href="/contact/?purpose={purpose}"]').first.click()
                assert phrase in page.locator('textarea[name=request]').input_value()
            page.close()
            page=fresh_page()
            page.goto(root+'/pilot/candle/')
            members=page.locator('.choose-trials input[name=member]')
            assert members.count()==12
            members.first.focus()
            page.keyboard.press('Space')
            members.nth(2).check()
            page.locator('.choose-trials button').click()
            message=page.locator('textarea[name=request]').input_value()
            assert 'TRIAL-01' in message and 'TRIAL-03' in message and 'TRIAL-02' not in message
            assert not page.locator('input[name=sku]').input_value()
            scope='/collections/fragrance-oils/floral/'
            page.goto(root+scope)
            panel=page.locator('.filter-panel')
            assert not panel.locator('input[name=q]').is_visible()
            panel.locator('summary').click()
            assert panel.get_by_role('group',name='Pack size').count()==1
            assert panel.get_by_role('group',name='Document type').count()==1
            assert not panel.locator('select[name=department]').count()
            assert panel.get_by_role('group',name='Recorded origin').count()==1
            assert panel.locator('select[name=sort] option').count()==5
            page.goto(root+scope+'?origin=AE&origin=FR')
            assert panel.locator('input[name=origin]:checked').count()==2
            assert page.locator('.active-filters a').count()==2
            page.get_by_role('link',name='Remove Recorded origin: AE',exact=True).click()
            assert panel.locator('input[name=origin]:checked').count()==1
            assert panel.locator('input[name=origin][value=FR]').is_checked()
            panel.locator('input[name=origin][value=FR]').focus()
            page.keyboard.press('Space')
            panel.get_by_role('button',name='Apply filters').click()
            assert not page.locator('.active-filters').count()
            page.goto(root+scope)
            assert not panel.locator('input[name=q]').is_visible()
            panel.locator('summary').click()
            assert panel.locator('input[name=q]').is_visible()
            panel.locator('summary').click()
            assert not panel.locator('input[name=q]').is_visible()
            panel.locator('summary').click()
            if not panel.locator('input[name=q]').is_visible():
                panel.locator('summary').click()
            panel.locator('input[name=q]').fill('missing-test-scent')
            panel.locator('button').click()
            page.wait_for_url('**/floral/?**')
            assert page.locator('.empty-catalog').is_visible()
            assert page.locator('.result-count').get_attribute('data-total')=='0'
            assert page.locator('.active-filters a').count()==1
            page.get_by_role('link',name='Remove Search: missing-test-scent',exact=True).click()
            assert not page.locator('.active-filters').count()
            if not panel.locator('input[name=q]').is_visible():
                panel.locator('summary').click()
            panel.locator('input[name=q]').fill('missing-test-scent')
            panel.locator('button').click()
            page.wait_for_url('**/floral/?**')
            panel.get_by_text('Clear filters',exact=True).click()
            page.wait_for_url(root+scope)
            page.locator('.folio .store-btn').click()
            assert 'Floral' in page.locator('textarea[name=request]').input_value()
            page.close()
            page=fresh_page()
            page.goto(root+'/tools/batch/')
            page.locator('input[name=mass]').fill('1000')
            page.locator('input[name=load]').fill('5')
            page.locator('#calculator button').click()
            assert '50.00 g' in page.locator('#result').inner_text()
            for key,values,expected in [
                ('density',{'amount':'90','density':'0.9'},'100.00 ml'),
                ('pack-planner',{'need':'2.3','pack':'0.5'},'Packs: 5'),
                ('retail-margin',{'unitcost':'8','selling':'12'},'33.33%'),
                ('evaporation',{'initialmass':'240','currentmass':'230','days':'5'},'2.00 g/day'),
                ('mixed-strength',{"massa":"100","strengtha":"20","massb":"100","strengthb":"10"},'15.00%'),
                ('break-even',{"fixed":"1200","variable":"8","revenue":"12"},'break even: 300'),
                ('landed-cost',{"goods":"300","freight":"50","clearance":"35","tax":"15","other":"0","saleable":"10"},'40.00'),
                ('stock-planner',{"perbatch":"100","batches":"10","buffer":"10","stock":"600","pack":"250"},'packs to order: 2'),
                ('fill-yield',{"availablemass":"1000","loss":"5","fillmass":"50"},'whole units: 19'),
                ('pack-cost-comparison',{"qtya":"0.5","pricea":"50","qtyb":"1","priceb":"90"},'second: 90.0000'),
                ('reorder-point',{"daily":"100","lead":"8","buffer":"200","stock":"800"},'1000.00'),
                ('carton-planner',{"units":"110","capacity":"48"},'unused slots: 34'),
                ('sample-kit-planner',{"kits":"10","scents":"6","size":"12","buffer":"10"},'792.00 ml'),
                ('component-cost',{"mass":"300","price":"80","units":"100"},'0.2400'),
                ('labor-cost',{"workers":"2","minutes":"90","rate":"20","units":"60"},'1.0000'),
                ('weighted-unit-cost',{"qtya":"10","costa":"5","qtyb":"30","costb":"7"},'6.5000'),
                ('repeatability-summary',{"first":"9","second":"10","third":"11"},'20.00%')]:
                page.goto(root+'/tools/'+key+'/')
                for name,value in values.items():page.locator('input[name='+name+']').fill(value)
                page.locator('#calculator button').click()
                assert expected in page.locator('#result').inner_text(),key
            page.goto(root+'/finder/')
            page.locator('.filter-panel summary').click()
            page.locator('.filter-panel input[name=q]').fill('fixture')
            page.locator('input[name=evidence]').check()
            page.get_by_role('button',name='Apply filters').click()
            page.wait_for_load_state('networkidle')
            assert 'evidence=1' in page.url
            page.goto(root+'/market-guides/ae/')
            page.locator('main a[href="/contact/?country=ae"]').first.click()
            assert page.locator('input[name="country"]').input_value()=='United Arab Emirates'
            page.close()
            page=fresh_page()
            page.goto(root+'/shop/')
            page.goto(root+'/contact/?lang=ar')
            assert page.locator('.sourcing-form').get_attribute('dir') == 'rtl'
            assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 2')
            page.goto(root+'/shop/')
            card=page.locator('.shop-product-card .product-card-media').first
            assert card.count(), 'Expected the isolated test catalog fixtures'
            quick=page.locator('.card-quote-form').first
            assert quick.count(), 'Expected an active fixture pack'
            quick_sku=quick.locator('input[name=variant_id]').input_value()
            quick.locator('button').click()
            page.wait_for_url(root+'/basket/')
            assert page.locator('input[name=variant_id][value="'+quick_sku+'"]').count()
            page.goto(root+'/shop/')
            if page.locator('.compare-form').count():
                page.locator('.compare-form input[name=p]').first.check()
                selected=page.locator('.compare-form input[name=p]:checked').first.input_value()
                page.goto(root+'/finder/?q=no-such-scent')
                page.goto(root+'/shop/')
                assert page.locator('.compare-form input[name=p]:checked').first.input_value()==selected
                choices=page.locator('.compare-form input[type=checkbox][name=p]')
                count=min(4,choices.count())
                assert count>=2
                for i in range(1,count):choices.nth(i).check()
                page.get_by_role('button',name='Compare selected materials').click()
                assert page.locator('main .card').count()
                packs=page.locator('.pack-comparison select[name=variant_id]')
                assert packs.count()==count
                with_options=page.locator('.pack-comparison select:has(option[value]:not([value=""]))')
                assert with_options.count()
                with_options.first.select_option(index=1)
                assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 2'),(width,'compare overflow')
                if os.environ.get('CI'):
                    Path('ui-screenshots').mkdir(exist_ok=True)
                    page.screenshot(path=f'ui-screenshots/comparison-{width}.png',full_page=True)
                page.locator('.pack-comparison button').click()
                page.wait_for_url(root+'/basket/')
                with page.expect_download() as pending:
                    page.locator('a[download]').first.click()
                assert pending.value.suggested_filename=='house-quote-request.csv'
                page.goto(root+'/basket/?lang=ar')
                assert page.locator('.basket-controls button').first.inner_text()=='تحديث'
                assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 2')
                page.locator('.basket-summary .store-btn').click()
                assert page.locator('.sourcing-form').get_attribute('dir')=='rtl'
                assert page.locator('input[name=snapshot]').count()==1
                page.goto(root+'/shop/')
                page.locator('.clear-compare').click()
                assert not page.locator('.compare-form input[name=p]:checked').count()
            card.click()
            assert page.locator('.product-buy h1').is_visible()
            assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 2'),(width,'product overflow')
            if os.environ.get('CI'):
                page.screenshot(path=f'ui-screenshots/product-{width}.png',full_page=True)
            if page.locator('.pack-question').count():
                page.locator('.variant-row input[name=quantity]').first.fill('7')
                page.locator('.pack-question').first.click()
                assert page.locator('input[name=quantity]').input_value()=='7'
                assert 'csrf' not in page.url
                page.go_back()
            page.get_by_role('link',name='Request quotation',exact=True).first.click()
            assert page.locator('input[name=product]').input_value()
            gallery=fresh_page()
            gallery.goto(root+'/products/'+pack_fixture+'/')
            choices=gallery.locator('.pack-previews a[data-pack]')
            assert choices.count()==2
            choices.first.press('End')
            assert choices.nth(1).get_attribute('aria-current')=='true'
            choices.nth(1).press('Home')
            assert choices.first.get_attribute('aria-current')=='true'
            choices.nth(1).click()
            assert choices.nth(1).get_attribute('aria-current')=='true'
            assert gallery.locator('.gallery-primary img').evaluate('(img)=>img.src')==choices.nth(1).evaluate('(a)=>a.href')
            gallery.locator('.gallery-primary img').evaluate('(img)=>img.decode()')
            assert gallery.locator('.variant-row.previewed').get_attribute('data-pack')==choices.nth(1).get_attribute('data-pack')
            assert not gallery.locator('form[action*="checkout"]').count()
            assert gallery.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 2')
            gallery.close()
            # Native multi-pack submission tested with JS disabled in a fresh context.
            planner=browser.new_page(viewport={'width':width,'height':height},java_script_enabled=False)
            planner.goto(root+'/products/'+pack_fixture+'/')
            assert planner.locator('.product-buying-checklist').count()==1
            details=planner.locator('.product-pack-planner')
            details.locator('summary').focus()
            planner.keyboard.press('Enter')
            form=details.locator('form')
            assert form.is_visible()
            inputs=form.locator('input[name=quantity]')
            assert inputs.count()==2
            inputs.nth(0).fill('2')
            inputs.nth(1).fill('3')
            assert planner.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 2'),(width,'multi-pack overflow')
            if os.environ.get('CI'):
                Path('ui-screenshots').mkdir(exist_ok=True)
                planner.screenshot(path=f'ui-screenshots/product-packs-{width}.png',full_page=True)
            form.get_by_role('button',name='Add selected packs to quote basket').click()
            planner.wait_for_url(root+'/basket/')
            assert planner.locator('.basket-line').count()==2
            assert planner.locator('.basket-line input[name=quantity]').evaluate_all('(inputs) => inputs.map(i => i.value)')==['2','3']
            planner.close()
            assert not errors,errors
            if os.environ.get('CI'):
                Path('ui-screenshots').mkdir(exist_ok=True)
                page.goto(root+'/')
                page.screenshot(path=f'ui-screenshots/home-{width}.png',full_page=True)
                for route in ('basket','account','quick-order','finder','pilot'):
                    page.goto(root+'/'+route+'/')
                    page.screenshot(path=f'ui-screenshots/{route}-{width}.png',full_page=True)
                page.goto(root+'/collections/fragrance-oils/')
                page.screenshot(path=f'ui-screenshots/collection-{width}.png',full_page=True)
            page.close()
            browser.close()
    print('Desktop and mobile browser smoke checks passed')
finally:
    server.terminate()
    try:server.wait(timeout=10)
    except subprocess.TimeoutExpired:server.kill();server.wait()
    with psycopg.connect() as conn:
        conn.execute("DELETE FROM inventory_movements WHERE variant_id IN (SELECT id FROM variants WHERE product_id=%s)",(pid,))
        conn.execute("DELETE FROM variants WHERE product_id=%s",(pid,))
        conn.execute("DELETE FROM product_collections WHERE product_id=%s",(pid,))
        conn.execute("DELETE FROM products WHERE id=%s",(pid,))

