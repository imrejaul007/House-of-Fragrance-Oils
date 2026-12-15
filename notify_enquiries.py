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

def run():
    if not release.live() or not configured() or not os.getenv('SOURCING_INBOX'):
        raise SystemExit('Public mode, SMTP and a sourcing inbox are required.')
    release.validate()
    since=datetime.fromisoformat(os.environ['NOTIFY_SINCE'])
    if since.tzinfo is None:raise SystemExit('Include a timezone in NOTIFY_SINCE')
    for target in ('staff','buyer'):
        if target=='buyer' and os.getenv('BUYER_RECEIPTS')!='1':continue
        for _ in range(30):
            if not deliver(target,since):break

if __name__=='__main__':run()
