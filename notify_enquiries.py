"""Optional notification worker. Only process explicitly enabled, recent enquiries."""
import os
from datetime import datetime, timezone
from identity import configured, send_email
from operations import db
import release

def deliver(target, since):
    staff=target=='staff'
    column='staff_notified_at' if staff else 'receipt_sent_at'
    with db() as c:
        item=c.execute(f"""SELECT e.id,e.email FROM enquiries e
            WHERE {column} IS NULL AND status='new' AND created_at>=%s
              AND (%s OR EXISTS(SELECT 1 FROM customers u WHERE u.email=e.email AND u.verified_at IS NOT NULL))
            ORDER BY e.created_at FOR UPDATE SKIP LOCKED LIMIT 1""",(since,staff)).fetchone()
        if not item:return False
        ref=str(item['id'])
        if staff:
            send_email(os.environ['SOURCING_INBOX'],'New sourcing enquiry',release.absolute('/staff/enquiry/'+ref+'/'))
        else:
            send_email(item['email'],'Sourcing enquiry recorded',
                'We received your request. Reference '+ref+'. No payment or stock reservation has been made.')
        c.execute(f'UPDATE enquiries SET {column}=now() WHERE id=%s',(item['id'],))
        return True

def deliver_stock(since):
    with db() as c:
        item = c.execute("""SELECT w.customer_id,w.variant_id,u.email,v.sku,p.slug
            FROM stock_watches w JOIN customers u ON u.id=w.customer_id
            JOIN variants v ON v.id=w.variant_id JOIN products p ON p.id=v.product_id
            WHERE w.active AND w.sent_at IS NULL AND w.requested_at>=%s
              AND u.verified_at IS NOT NULL AND v.active AND v.available_qty>0 AND """
            + release.product_condition() + """
            ORDER BY w.requested_at LIMIT 1 FOR UPDATE OF w SKIP LOCKED""",(since,)).fetchone()
        if not item:return False
        send_email(item['email'],'Stock update for your selected pack',
                   'Stock has been recorded for '+item['sku']+'. Please confirm availability.\n'
                   +release.absolute('/products/'+item['slug']+'/')+'\nManage alerts at '
                   +release.absolute('/account/watches/'))
        c.execute("UPDATE stock_watches SET sent_at=now() WHERE customer_id=%s AND variant_id=%s",
                  (item['customer_id'],item['variant_id']))
        return True


def deliver_message(since):
    """Send a link to the authenticated thread. Never put the message in email."""
    with db() as c:
        row=c.execute("""SELECT m.id,m.enquiry_id,m.staff_id IS NOT NULL AS to_buyer,u.email
            FROM sourcing_messages m JOIN enquiries e ON e.id=m.enquiry_id
            JOIN customers u ON u.email=e.email AND u.verified_at IS NOT NULL
            WHERE m.created_at>=%s AND (m.staff_id IS NOT NULL OR m.customer_id=u.id)
            AND NOT EXISTS(SELECT 1 FROM message_notices n WHERE n.message_id=m.id)
            ORDER BY m.created_at,m.id LIMIT 1 FOR UPDATE OF m SKIP LOCKED""",(since,)).fetchone()
        if not row:return False
        # A second worker can have committed between the snapshot and row lock.
        if c.execute("SELECT 1 FROM message_notices WHERE message_id=%s",(row['id'],)).fetchone():return True
        ref=str(row['enquiry_id'])
        if row['to_buyer']:
            target=row['email']
            path='/account/requests/'+ref+'/'
        else:
            target=os.environ['SOURCING_INBOX']
            path='/staff/enquiry/'+ref+'/messages/'
        send_email(target,'New sourcing message','Sign in to view a message about your sourcing request.\n'+release.absolute(path))
        c.execute("INSERT INTO message_notices(message_id) VALUES(%s)",(row['id'],))
        return True


def run():
    if not release.live() or not configured() or not os.getenv('SOURCING_INBOX'):
        raise SystemExit('Public mode, SMTP and a sourcing inbox are required.')
    release.validate()
    since=datetime.fromisoformat(os.environ['NOTIFY_SINCE'])
    if since.tzinfo is None:raise SystemExit('Include a timezone in NOTIFY_SINCE')
    if os.getenv('MESSAGE_NOTICES')=='1':
        for _ in range(30):
            if not deliver_message(since):break
    if os.getenv('STOCK_ALERTS')=='1':
        for _ in range(30):
            if not deliver_stock(since):break
    for target in ('staff','buyer'):
        if target=='buyer' and os.getenv('BUYER_RECEIPTS')!='1':continue
        for _ in range(30):
            if not deliver(target,since):break

if __name__=='__main__':run()
