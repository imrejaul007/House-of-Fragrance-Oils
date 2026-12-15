"""Optional notification worker. Only process explicitly enabled, recent enquiries."""
import os, sys, time
from functools import partial
from datetime import datetime, timezone
from identity import configured, send_email
from operations import db
import release

def deliver(target, since, attempted=None):
    staff=target=='staff'
    column='staff_notified_at' if staff else 'receipt_sent_at'
    with db() as c:
        item=c.execute(f"""SELECT e.id,e.email FROM enquiries e
            WHERE {column} IS NULL AND (%s=false OR status='new') AND created_at>=%s
              AND e.id::text<>ALL(%s::text[])
              AND (%s OR EXISTS(SELECT 1 FROM customers u WHERE u.email=e.email AND u.verified_at IS NOT NULL))
            ORDER BY e.created_at FOR UPDATE SKIP LOCKED LIMIT 1""",(staff,since,attempted or [],staff)).fetchone()
        if not item:return False
        ref=str(item['id'])
        if attempted is not None:attempted.append(ref)
        if staff:
            send_email(os.environ['SOURCING_INBOX'],'New sourcing enquiry',release.absolute('/staff/enquiry/'+ref+'/'))
        else:
            send_email(item['email'],'Sourcing enquiry recorded',
                'We received your request. Reference '+ref+'. No payment or stock reservation has been made.')
        c.execute(f'UPDATE enquiries SET {column}=now() WHERE id=%s',(item['id'],))
        return True

def deliver_stock(since, attempted=None):
    with db() as c:
        item = c.execute("""SELECT w.customer_id,w.variant_id,u.email,v.sku,p.slug
            FROM stock_watches w JOIN customers u ON u.id=w.customer_id
            JOIN variants v ON v.id=w.variant_id JOIN products p ON p.id=v.product_id
            WHERE w.active AND w.sent_at IS NULL AND w.requested_at>=%s
              AND concat(w.customer_id,':',w.variant_id)<>ALL(%s::text[])
              AND u.verified_at IS NOT NULL AND v.active AND v.available_qty>0 AND """
            + release.product_condition() + """
            ORDER BY w.requested_at LIMIT 1 FOR UPDATE OF w SKIP LOCKED""",(since,attempted or [])).fetchone()
        if not item:return False
        if attempted is not None:attempted.append(f"{item['customer_id']}:{item['variant_id']}")
        send_email(item['email'],'Stock update for your selected pack',
                   'Stock has been recorded for '+item['sku']+'. Please confirm availability.\n'
                   +release.absolute('/products/'+item['slug']+'/')+'\nManage alerts at '
                   +release.absolute('/account/watches/'))
        c.execute("UPDATE stock_watches SET sent_at=now() WHERE customer_id=%s AND variant_id=%s",
                  (item['customer_id'],item['variant_id']))
        return True


def deliver_message(since, attempted=None):
    """Send a link to the authenticated thread. Never put the message in email."""
    with db() as c:
        row=c.execute("""SELECT m.id,m.enquiry_id,m.staff_id IS NOT NULL AS to_buyer,u.email
            FROM sourcing_messages m JOIN enquiries e ON e.id=m.enquiry_id
            JOIN customers u ON u.email=e.email AND u.verified_at IS NOT NULL
            WHERE m.created_at>=%s AND m.id::text<>ALL(%s::text[]) AND (m.staff_id IS NOT NULL OR m.customer_id=u.id)
            AND NOT EXISTS(SELECT 1 FROM message_notices n WHERE n.message_id=m.id)
            ORDER BY m.created_at,m.id LIMIT 1 FOR UPDATE OF e SKIP LOCKED""",(since,attempted or [])).fetchone()
        if not row:return False
        # The runtime role can only read and append to messages. Lock the parent
        # and claim the notice in this transaction so a failed send rolls it back.
        if attempted is not None:attempted.append(str(row['id']))
        if not c.execute("""INSERT INTO message_notices(message_id) VALUES(%s)
            ON CONFLICT DO NOTHING RETURNING message_id""",(row['id'],)).fetchone():return True
        ref=str(row['enquiry_id'])
        if row['to_buyer']:
            target=row['email']
            path='/account/requests/'+ref+'/'
        else:
            target=os.environ['SOURCING_INBOX']
            path='/staff/enquiry/'+ref+'/messages/'
        send_email(target,'New sourcing message','Sign in to view a message about your sourcing request.\n'+release.absolute(path))
        return True


def deliver_quote(since, attempted=None):
    from commerce import matching_packs
    with db() as c:
        row=c.execute("""SELECT o.id,u.email FROM orders o
            JOIN customers u ON u.id=o.customer_id AND u.verified_at IS NOT NULL
            JOIN enquiries e ON e.id=o.enquiry_id AND e.email=u.email
            WHERE o.status='draft' AND o.accepted_at IS NULL AND o.quote_notified_at IS NULL
              AND o.created_at>=%s AND o.quote_expires_at>now()
              AND o.id::text<>ALL(%s::text[])
              AND EXISTS(SELECT 1 FROM order_items i WHERE i.order_id=o.id)
              AND NOT EXISTS(SELECT 1 FROM order_items i
                  LEFT JOIN variants v ON v.id=i.variant_id LEFT JOIN products p ON p.id=v.product_id
                  WHERE i.order_id=o.id AND (v.active AND v.sku=i.sku_snapshot
                     AND v.pack_label=i.pack_snapshot AND p.name=i.name_snapshot AND """
                  +release.product_condition()+""") IS NOT TRUE)
            ORDER BY o.created_at,o.id LIMIT 1 FOR UPDATE OF o SKIP LOCKED""",
            (since,attempted or [])).fetchone()
        if not row:return False
        ref=str(row['id'])
        if attempted is not None:attempted.append(ref)
        if not matching_packs(c,row['id']):return attempted is not None
        send_email(row['email'],'Quotation available for review',
                   'Sign in to review the quotation and expiry date. No stock has been reserved.\n'
                   +release.absolute('/account/order/'+ref+'/'))
        c.execute("UPDATE orders SET quote_notified_at=now() WHERE id=%s",(row['id'],))
        return True


def drain(queues,since):
    failures=0
    for name,handler in queues:
        attempted=[]
        for _ in range(30):
            before=len(attempted)
            try:
                if not handler(since,attempted):break
            except Exception as exc:
                failures+=1
                # Avoid logging addresses, credentials and message text.
                print('Notification failure',name,type(exc).__name__,file=sys.stderr,flush=True)
                if len(attempted)==before:break
    return failures


def run():
    if not release.live() or not configured() or not os.getenv('SOURCING_INBOX'):
        raise SystemExit('Public mode, SMTP and a sourcing inbox are required.')
    release.validate()
    try:since=datetime.fromisoformat(os.getenv('NOTIFY_SINCE',''))
    except ValueError:raise SystemExit('Supply an ISO timestamp in NOTIFY_SINCE')
    if since.tzinfo is None:raise SystemExit('Include a timezone in NOTIFY_SINCE')
    queues=[('staff',partial(deliver,'staff'))]
    for key,handler in [('MESSAGE_NOTICES',deliver_message),('STOCK_ALERTS',deliver_stock),
                        ('QUOTE_NOTICES',deliver_quote),('BUYER_RECEIPTS',partial(deliver,'buyer'))]:
        if os.getenv(key)=='1':queues.append((key,handler))
    return drain(queues,since)

if __name__=='__main__':
    if sys.argv[1:]==['--loop']:
        while True:
            failures=run()
            time.sleep(300 if failures else 60)
    elif sys.argv[1:]:
        raise SystemExit('Usage: python notify_enquiries.py [--loop]')
    else:raise SystemExit(int(bool(run())))
