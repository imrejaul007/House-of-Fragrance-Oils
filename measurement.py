"""Bounded aggregate counters. Saved leads and outcomes are queried from durable records."""
import logging, os, queue, threading
from collections import Counter
from urllib.parse import urlsplit
from flask import request, session
import psycopg

EVENTS={'home':'home_view','shop':'catalog_view','detail':'product_view',
        'ops.localized_product':'product_view','contact':'enquiry_view','market_guides':'guide_view'}
_pending=queue.Queue(maxsize=2048)
_lock=threading.Lock()
_worker=None
log=logging.getLogger(__name__)

def blocked():
    return request.headers.get('DNT')=='1' or request.headers.get('Sec-GPC')=='1'

def enabled():
    return os.getenv('AGGREGATE_METRICS')=='1' and session.get('metrics_choice')=='yes' and not blocked()

def attribution():
    if not enabled() or os.getenv('ATTRIBUTION')!='1':return (None,None,None)
    return tuple(session.get('landing_context',('direct','other','-')))

def landing():
    if blocked():session.pop('landing_context',None)
    if not enabled() or os.getenv('ATTRIBUTION')!='1' or request.method!='GET':return
    if 'landing_context' in session or request.endpoint not in {*EVENTS,'international_country','category','learn','info'}:return
    try:host=(urlsplit(request.referrer or '').hostname or '').lower()
    except ValueError:host=''
    # Only coarse labels are persisted. Do not retain search terms or referrer URLs.
    channel='direct'
    for label,domains in [('search',('google.com','bing.com','google.co.in','google.ae','duckduckgo.com')),
                          ('assistant',('chatgpt.com','perplexity.ai','claude.ai','gemini.google.com'))]:
        if any(host==d or host.endswith('.'+d) for d in domains):channel=label
    source=request.args.get('utm_source','').lower()
    if source:channel='assistant' if source in ('chatgpt','chatgpt.com','perplexity','claude') else 'campaign'
    code=(request.view_args or {}).get('code','')
    session['landing_context']=[channel,request.endpoint,code.lower() if len(code)==2 and code.isalpha() else '-']

def drain():
    while True:
        counts=Counter([_pending.get()])
        try:
            for _ in range(199):counts[_pending.get_nowait()]+=1
        except queue.Empty:pass
        try:
            with psycopg.connect(connect_timeout=3) as c:
                with c.cursor() as cur:
                    cur.executemany("""INSERT INTO metrics_daily(event,count) VALUES(%s,%s)
                     ON CONFLICT(day,event) DO UPDATE SET count=metrics_daily.count+excluded.count""",list(counts.items()))
        except psycopg.Error:log.warning('Aggregate counters unavailable for %s events',sum(counts.values()))

def record(event):
    global _worker
    if not enabled():return
    try:
        _pending.put_nowait(event)
        with _lock:
            if _worker is None or not _worker.is_alive():
                _worker=threading.Thread(target=drain,daemon=True)
                _worker.start()
    except (queue.Full,RuntimeError):log.warning('Aggregate counters delayed or dropped')

def dashboard(c):
    return c.execute("""SELECT e.channel,e.landing,e.market,
        count(DISTINCT e.id) AS leads,count(o.id) AS quotes,
        count(o.accepted_at) AS accepted
        FROM enquiries e LEFT JOIN orders o ON o.enquiry_id=e.id
        WHERE e.created_at>=current_date-29 AND e.channel IS NOT NULL
        GROUP BY e.channel,e.landing,e.market ORDER BY leads DESC LIMIT 150""").fetchall()
