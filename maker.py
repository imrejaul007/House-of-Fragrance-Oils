"""Private versioned formula notebook and documentary IFRA comparison."""
import uuid,re,json
from decimal import Decimal,InvalidOperation
from flask import abort,request,session,redirect,url_for,render_template,Response
from psycopg.types.json import Jsonb
from operations import bp,db,guard,field,number,audit,staff_required,customer_required,csrf
def view(title,**kw):return render_template('maker.html',title=title,csrf=csrf(),**kw)
def decimal_value(raw,minimum,maximum):
    try:
        v=Decimal(raw)
        if not v.is_finite() or not Decimal(str(minimum))<=v<=Decimal(str(maximum)) or v.as_tuple().exponent < -6:raise ValueError()
        return v
    except (InvalidOperation,ValueError,TypeError):abort(400)
def components(raw):
    # One name | mass in grams per line. No ingredients sent to third parties.
    result=[];total=Decimal(0)
    for line in raw.splitlines():
        if not line.strip():continue
        if len(result)>=40 or line.count('|')!=1:abort(400)
        name,value=[x.strip() for x in line.split('|')]
        if not name or len(name)>160:abort(400)
        mass=decimal_value(value,'0.000001','1000000000')
        total+=mass
        result.append({'name':name,'mass_g':str(mass)})
    if not result or total>Decimal('1000000000'):abort(400)
    return result,total
@bp.route('/account/formulas/',methods=['GET','POST'])
@customer_required
def formulas():
    if request.method=='POST':
        guard();rows,total=components(field('components',12000));fid=uuid.uuid4()
        with db() as c:
            c.execute('INSERT INTO formulas(id,customer_id,title,application,notes) VALUES(%s,%s,%s,%s,%s)',(fid,session['customer'],field('title',200),field('application',200),field('notes',2000,False)))
            c.execute('INSERT INTO formula_versions(formula_id,version,components,batch_mass_g) VALUES(%s,1,%s,%s)',(fid,Jsonb(rows),total))
        return redirect(url_for('ops.formula_detail',fid=fid))
    archived=request.args.get('archived')=='1'
    with db() as c:
        rows=c.execute('SELECT id,title,application,archived_at FROM formulas WHERE customer_id=%s AND (archived_at IS NOT NULL)=%s ORDER BY created_at DESC,id LIMIT 200',(session['customer'],archived)).fetchall()
    return view('My formulation notebook',formulas=rows,archived=archived)
@bp.route('/account/formula/<uuid:fid>/',methods=['GET','POST'])
@customer_required
def formula_detail(fid):
    with db() as c:
        f=c.execute('SELECT * FROM formulas WHERE id=%s AND customer_id=%s FOR UPDATE',(fid,session['customer'])).fetchone()
        if not f:abort(404)
        versions=c.execute('SELECT * FROM formula_versions WHERE formula_id=%s ORDER BY version DESC',(fid,)).fetchall()
        if request.method=='POST':
            guard()
            action=request.form.get('action','save')
            if action=='restore':
                if not f['archived_at']:abort(409)
                c.execute('UPDATE formulas SET archived_at=NULL WHERE id=%s AND customer_id=%s',(fid,session['customer']))
                return redirect(url_for('ops.formula_detail',fid=fid))
            if f['archived_at']:abort(409)
            if action=='archive':
                c.execute('UPDATE formulas SET archived_at=now() WHERE id=%s',(fid,))
                return redirect(url_for('ops.formulas'))
            if action!='save':abort(400)
            rows,total=components(field('components',12000))
            c.execute('INSERT INTO formula_versions(formula_id,version,components,batch_mass_g) VALUES(%s,%s,%s,%s)',(fid,versions[0]['version']+1,Jsonb(rows),total))
            return redirect(url_for('ops.formula_detail',fid=fid))
    latest=versions[0];target=request.args.get('target','').strip()
    scale=decimal_value(target,'0.000001','1000000000') if target else latest['batch_mass_g']
    scaled=[{'name':r['name'],'mass':format(Decimal(r['mass_g'])*scale/latest['batch_mass_g'],'.6f'),'pct':format(Decimal(r['mass_g'])*100/latest['batch_mass_g'],'.4f')} for r in latest['components']]
    return view(f['title'],formula=f,versions=versions,latest=latest,scaled=scaled,target=scale)
@bp.get('/staff/ifra/')
@staff_required
def ifra_admin():
    with db() as c:
        docs=c.execute("""SELECT d.id,d.revision,p.name FROM documents d JOIN products p ON p.id=d.product_id WHERE d.kind='IFRA' AND d.verified_at IS NOT NULL AND d.content IS NOT NULL AND (d.issued_on IS NULL OR d.issued_on<=current_date) AND (d.expires_on IS NULL OR d.expires_on>=current_date) ORDER BY d.id DESC LIMIT 300""").fetchall()
        limits=c.execute('SELECT l.*,p.name FROM ifra_limits l JOIN products p ON p.id=l.product_id ORDER BY l.id DESC LIMIT 300').fetchall()
    return view('IFRA document data entry',ifra_admin=True,docs=docs,limits=limits)
@bp.post('/staff/ifra/')
@staff_required
def ifra_save():
    guard();did=number('document_id',1);cat=field('category',8).upper()
    if not re.fullmatch(r'[1-9][0-9]?[A-Z]?[1-2]?',cat) or request.form.get('confirm')!='yes':abort(400)
    value=decimal_value(field('maximum',30),0,100)
    with db() as c:
        d=c.execute("SELECT product_id FROM documents WHERE id=%s AND kind='IFRA' AND verified_at IS NOT NULL AND content IS NOT NULL AND (issued_on IS NULL OR issued_on<=current_date) AND (expires_on IS NULL OR expires_on>=current_date)",(did,)).fetchone()
        if not d:abort(409)
        r=c.execute("""INSERT INTO ifra_limits(product_id,document_id,category,amendment,maximum_pct,reviewed_by)
        VALUES(%s,%s,%s,%s,%s,%s) ON CONFLICT(document_id,category) DO NOTHING RETURNING id""",(d['product_id'],did,cat,field('amendment',80),value,session['staff'])).fetchone()
        if not r:abort(409)
        audit(c,'record','ifra_limit',r['id'])
    return redirect(url_for('ops.ifra_admin'))
@bp.post('/staff/ifra/<int:lid>/revoke/')
@staff_required
def ifra_revoke(lid):
    guard()
    with db() as c:
        if not c.execute('UPDATE ifra_limits SET revoked_at=now() WHERE id=%s AND revoked_at IS NULL RETURNING id',(lid,)).fetchone():abort(409)
        audit(c,'revoke','ifra_limit',lid)
    return redirect(url_for('ops.ifra_admin'))
@bp.get('/tools/ifra-check/')
def ifra_check():
    import release
    q=request.args.get('q','').strip()[:100]
    n=release.offset_arg()
    key=request.args.get('product','').strip()[:120]
    cat=request.args.get('category','').strip().upper()[:8]
    proposed=request.args.get('proposed','').strip()[:30]
    result=None
    with db() as c:
        products=c.execute("""SELECT DISTINCT p.slug,p.name FROM products p JOIN ifra_limits l ON l.product_id=p.id JOIN documents d ON d.id=l.document_id AND d.product_id=p.id AND d.kind='IFRA' WHERE """+release.product_condition()+""" AND l.revoked_at IS NULL AND d.verified_at IS NOT NULL AND d.content IS NOT NULL AND (d.issued_on IS NULL OR d.issued_on<=current_date) AND (d.expires_on IS NULL OR d.expires_on>=current_date) AND (p.name ILIKE %s OR p.slug ILIKE %s) ORDER BY p.name,p.slug LIMIT 101 OFFSET %s""",('%'+q+'%','%'+q+'%',n)).fetchall()
        if key and cat and proposed:
            pct=decimal_value(proposed,0,100)
            rows=c.execute("""SELECT l.maximum_pct,l.amendment,d.id AS document_id,d.revision,d.issuer,d.issued_on FROM ifra_limits l JOIN products p ON p.id=l.product_id JOIN documents d ON d.id=l.document_id AND d.product_id=p.id AND d.kind='IFRA' WHERE p.slug=%s AND """+release.product_condition()+""" AND l.category=%s AND l.revoked_at IS NULL AND d.verified_at IS NOT NULL AND d.content IS NOT NULL AND (d.issued_on IS NULL OR d.issued_on<=current_date) AND (d.expires_on IS NULL OR d.expires_on>=current_date) ORDER BY l.id""",(key,cat)).fetchall()
            if len(rows)==1:
                result={'status':'at_or_below' if pct<=rows[0]['maximum_pct'] else 'above','row':rows[0],'proposed':pct}
            else:result={'status':'unknown','count':len(rows)}
    return view('IFRA documented limit comparison',ifra_check=True,products=products[:100],q=q,**release.paging(products,n,q=q),key=key,category=cat,proposed=proposed,result=result)

@bp.get('/account/formula/<uuid:fid>/export/')
@customer_required
def formula_export(fid):
    with db() as c:
        f=c.execute("SELECT id,title,application,notes,created_at,archived_at FROM formulas WHERE id=%s AND customer_id=%s FOR SHARE",(fid,session['customer'])).fetchone()
        if not f:abort(404)
        rows=c.execute("SELECT version,components,batch_mass_g,created_at FROM formula_versions WHERE formula_id=%s ORDER BY version",(fid,)).fetchall()
    # JSON avoids spreadsheet formula execution and preserves decimal mass strings.
    data=json.dumps({'formula':f,'versions':rows,'unit':'g','notice':'Arithmetic and personal records only; no compliance approval.'},default=str,ensure_ascii=False,indent=2)
    return Response(data,mimetype='application/json',headers={'Content-Disposition':'attachment; filename="formula-'+str(fid)+'.json"','Cache-Control':'no-store'})

@bp.post('/account/formula/<uuid:fid>/delete/')
@customer_required
def formula_delete(fid):
    """Remove a single owner-selected notebook and its versions in one transaction."""
    guard()
    if request.form.get('confirm')!='yes':abort(400)
    with db() as c:
        row=c.execute('SELECT id FROM formulas WHERE id=%s AND customer_id=%s FOR UPDATE',
                      (fid,session['customer'])).fetchone()
        if not row:abort(404)
        c.execute('DELETE FROM formula_versions WHERE formula_id=%s',(fid,))
        removed=c.execute('DELETE FROM formulas WHERE id=%s AND customer_id=%s RETURNING id',
                          (fid,session['customer'])).fetchone()
        if not removed:abort(409)
    return redirect(url_for('ops.formulas'),303)
