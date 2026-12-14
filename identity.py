"""Email code verification/reset and RFC 6238 staff TOTP."""
import base64, hashlib, hmac, os, secrets, smtplib, ssl, struct, time
from email.message import EmailMessage
from flask import abort, request, session, redirect, url_for
from werkzeug.security import generate_password_hash
from operations import bp, db, guard, field, auth_email, attempt, view

def configured():
    return bool(os.getenv('SMTP_HOST') and os.getenv('SMTP_FROM'))

def send_email(to,subject,body):
    if not configured():raise RuntimeError('SMTP is not configured')
    msg=EmailMessage()
    msg['From']=os.environ['SMTP_FROM'];msg['To']=to;msg['Subject']=subject
    msg.set_content(body)
    host=os.environ['SMTP_HOST'];port=int(os.getenv('SMTP_PORT','587'))
    context=ssl.create_default_context()
    if os.getenv('SMTP_MODE','starttls')=='ssl':
        smtp=smtplib.SMTP_SSL(host,port,timeout=15,context=context)
    else:
        smtp=smtplib.SMTP(host,port,timeout=15)
    with smtp:
        if os.getenv('SMTP_MODE','starttls')!='ssl':smtp.ehlo();smtp.starttls(context=context);smtp.ehlo()
        if os.getenv('SMTP_USER'):smtp.login(os.environ['SMTP_USER'],os.environ['SMTP_PASSWORD'])
        smtp.send_message(msg)

def digest(cid,purpose,code):
    return hmac.new(os.environ['SECRET_KEY'].encode(),f'{cid}:{purpose}:{code}'.encode(),hashlib.sha256).hexdigest()

@bp.route('/account/security/',methods=['GET','POST'])
def security():
    if request.method=='GET':return view('Account verification and recovery',security_form=True,smtp_ready=configured())
    guard();email=auth_email();purpose=field('purpose',10);action=field('action',10)
    if purpose not in ('verify','reset'):abort(400)
    if not configured():return view('Account verification and recovery',security_form=True,smtp_ready=False,error='Email service not configured.'),503
    if action=='request':
        code=f'{secrets.randbelow(100000000):08d}'
        with db() as c:
            allowed=attempt(c,'email-code')
            u=c.execute("SELECT id,verified_at FROM customers WHERE email=%s",(email,)).fetchone()
            eligible=allowed and u and ((purpose=='verify' and not u['verified_at']) or (purpose=='reset' and u['verified_at']))
            if eligible:
                c.execute("""INSERT INTO account_codes(customer_id,purpose,digest,expires_at) VALUES(%s,%s,%s,now()+interval '15 minutes')
                ON CONFLICT(customer_id,purpose) DO UPDATE SET digest=excluded.digest,expires_at=excluded.expires_at,attempts=0,consumed_at=NULL""",(u['id'],purpose,digest(u['id'],purpose,code)))
        if not allowed:abort(429)
        if eligible:
            try:send_email(email,'House of Fragrance Oils account code','Your one-time code is '+code+'. It expires in 15 minutes. If you did not request this, ignore this email. Never share this code.')
            except (OSError,smtplib.SMTPException,RuntimeError,ValueError):
                # No provider error details or codes in the public response.
                with db() as c:c.execute("UPDATE account_codes SET consumed_at=now() WHERE customer_id=%s AND purpose=%s AND digest=%s",(u['id'],purpose,digest(u['id'],purpose,code)))
        return view('Account verification and recovery',security_form=True,smtp_ready=True,message='If eligible, your account code has been requested. Check your inbox.')
    if action!='complete':abort(400)
    code=field('code',8);password=field('password',128)
    if len(password)<12 or len(code)!=8 or not code.isascii() or not code.isdigit():abort(400)
    success=False
    with db() as c:
        allowed=attempt(c,'email-complete')
        u=c.execute("SELECT id,verified_at FROM customers WHERE email=%s FOR UPDATE",(email,)).fetchone()
        if allowed and u:
            r=c.execute("""SELECT digest,attempts FROM account_codes WHERE customer_id=%s AND purpose=%s
                AND consumed_at IS NULL AND expires_at>now() FOR UPDATE""",(u['id'],purpose)).fetchone()
            if r and r['attempts']<5:
                c.execute("UPDATE account_codes SET attempts=attempts+1 WHERE customer_id=%s AND purpose=%s",(u['id'],purpose))
                if hmac.compare_digest(r['digest'],digest(u['id'],purpose,code)) and ((purpose=='verify' and not u['verified_at']) or (purpose=='reset' and u['verified_at'])):
                    c.execute("UPDATE customers SET password_hash=%s,verified_at=coalesce(verified_at,now()),auth_version=auth_version+1 WHERE id=%s",(generate_password_hash(password),u['id']))
                    c.execute("UPDATE account_codes SET consumed_at=now() WHERE customer_id=%s AND consumed_at IS NULL",(u['id'],))
                    success=True
    if not allowed:abort(429)
    if not success:return view('Account verification and recovery',security_form=True,smtp_ready=True,error='Invalid or expired code.'),400
    session.clear()
    return view('Account updated',message='Your email and new password are confirmed. Sign in again.')

def totp(secret,counter):
    key=base64.b32decode(secret+'='*((8-len(secret)%8)%8),casefold=True)
    value=hmac.new(key,struct.pack('>Q',counter),hashlib.sha1).digest()
    offset=value[-1]&15
    return f'{(struct.unpack(">I",value[offset:offset+4])[0]&0x7fffffff)%1000000:06d}'

def mfa_check(c,staff_id,code):
    row=c.execute("SELECT secret,last_counter FROM staff_mfa WHERE staff_id=%s FOR UPDATE",(staff_id,)).fetchone()
    if not row:return os.getenv('REQUIRE_STAFF_MFA','0')!='1'
    if len(code)!=6 or not code.isascii() or not code.isdigit():return False
    now=int(time.time())//30
    for counter in (now-1,now,now+1):
        if counter>row['last_counter'] and hmac.compare_digest(totp(row['secret'],counter),code):
            c.execute("UPDATE staff_mfa SET last_counter=%s WHERE staff_id=%s",(counter,staff_id));return True
    return False
