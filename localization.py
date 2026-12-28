"""Approved product translations, localized catalog views and geographic registry."""
from flask import abort,request,session,redirect,url_for,render_template
from operations import bp,db,guard,field,number,audit,staff_required,customer_required,csrf,view
from publishing import origin
import release
import catalog
from flask import g
from content_library import LOCALIZED_BUYING
# UI translations are starter strings for these localized catalog routes, not the entire site.
# name, shop, search, no items, request quotation, English details, staging, related languages
LOCALES={
'fr':('Français','Catalogue de matières','Rechercher','Aucun produit validé.','Demander un devis','Fiche technique en anglais','Préproduction · aucun paiement en ligne','Langues disponibles'),
'de':('Deutsch','Materialkatalog','Suchen','Keine freigegebenen Produkte.','Angebot anfragen','Technische Angaben auf Englisch','Testumgebung · keine Online-Zahlung','Verfügbare Sprachen'),
'es':('Español','Catálogo de materiales','Buscar','No hay productos aprobados.','Solicitar presupuesto','Ficha técnica en inglés','Entorno de pruebas · sin pagos en línea','Idiomas disponibles'),
'it':('Italiano','Catalogo dei materiali','Cerca','Nessun prodotto approvato.','Richiedi un preventivo','Scheda tecnica in inglese','Ambiente di prova · nessun pagamento online','Lingue disponibili'),
'pt':('Português','Catálogo de materiais','Pesquisar','Nenhum produto aprovado.','Pedir orçamento','Ficha técnica em inglês','Ambiente de teste · sem pagamentos online','Idiomas disponíveis'),
'pl':('Polski','Katalog materiałów','Szukaj','Brak zatwierdzonych produktów.','Poproś o wycenę','Dane techniczne po angielsku','Środowisko testowe · bez płatności online','Dostępne języki'),
'ar':('العربية','كتالوج المواد','بحث','لا توجد منتجات معتمدة.','اطلب عرض سعر','المعلومات الفنية بالإنجليزية','بيئة اختبار · لا توجد مدفوعات إلكترونية','اللغات المتاحة'),
'ru':('Русский','Каталог материалов','Поиск','Нет утверждённых товаров.','Запросить предложение','Технические данные на английском','Тестовая среда · без онлайн-оплаты','Доступные языки'),
'ja':('日本語','原材料カタログ','検索','承認済みの商品はありません。','見積もりを依頼','英語の技術情報','テスト環境・オンライン決済なし','利用可能な言語'),
'zh':('中文','原料目录','搜索','暂无已审核产品。','申请报价','英文技术资料','测试环境 · 无在线支付','可用语言'),
'ha':('Hausa','Kundin kayan haɗi','Bincika','Babu kayan da aka amince da su.','Nemi farashi','Bayanan fasaha a Turanci','Wurin gwaji · babu biyan kuɗi ta intanet','Harsunan da ake da su'),
'sw':('Kiswahili','Katalogi ya malighafi','Tafuta','Hakuna bidhaa zilizoidhinishwa.','Omba nukuu ya bei','Taarifa za kiufundi kwa Kiingereza','Mazingira ya majaribio · hakuna malipo mtandaoni','Lugha zinazopatikana'),
'hi':('हिन्दी','सामग्री सूची','खोजें','कोई स्वीकृत उत्पाद नहीं है।','कोटेशन का अनुरोध करें','अंग्रेज़ी में तकनीकी जानकारी','परीक्षण परिवेश · ऑनलाइन भुगतान नहीं','उपलब्ध भाषाएँ'),
"tr":("Türkçe","Malzeme kataloğu","Ara","Onaylanmış ürün bulunmuyor.","Teklif isteyin","Teknik bilgiler İngilizce","Test ortamı · çevrimiçi ödeme yok","Kullanılabilir diller"),
"nl":("Nederlands","Materialencatalogus","Zoeken","Geen goedgekeurde producten.","Offerte aanvragen","Technische gegevens in het Engels","Testomgeving · geen online betaling","Beschikbare talen"),
"ko":("한국어","원료 카탈로그","검색","승인된 제품이 없습니다.","견적 요청","영문 기술 정보","테스트 환경 · 온라인 결제 없음","사용 가능한 언어"),
"th":("ไทย","แคตตาล็อกวัตถุดิบ","ค้นหา","ยังไม่มีผลิตภัณฑ์ที่ได้รับอนุมัติ","ขอใบเสนอราคา","ข้อมูลทางเทคนิคภาษาอังกฤษ","สภาพแวดล้อมทดสอบ · ไม่มีการชำระเงินออนไลน์","ภาษาที่ใช้ได้"),
"vi":("Tiếng Việt","Danh mục nguyên liệu","Tìm kiếm","Chưa có sản phẩm được duyệt.","Yêu cầu báo giá","Thông tin kỹ thuật bằng tiếng Anh","Môi trường thử nghiệm · không thanh toán trực tuyến","Ngôn ngữ có sẵn"),
"id":("Bahasa Indonesia","Katalog bahan","Cari","Belum ada produk yang disetujui.","Minta penawaran","Informasi teknis dalam bahasa Inggris","Lingkungan pengujian · tanpa pembayaran daring","Bahasa yang tersedia")
}
def alternate_products(c,pid,slug):
    if not origin():return []
    locales=c.execute("SELECT locale FROM product_translations WHERE product_id=%s AND approved_at IS NOT NULL ORDER BY locale",(pid,)).fetchall()
    return [('en',origin()+'/products/'+slug+'/')]+[(r['locale'],origin()+'/l/'+r['locale']+'/products/'+slug+'/') for r in locales if r['locale'] in LOCALES]
@bp.get('/languages/')
def languages():
    return view('Choose catalog language',language_options=LOCALES,buying_options={k:v for k,v in LOCALIZED_BUYING.items() if release.available('/l/'+k+'/buying-guide/')})
@bp.get('/l/<locale>/shop/')
def localized_shop(locale):
    if locale not in LOCALES:abort(404)
    q=request.args.get('q','').strip()[:120]
    offset=release.offset_arg()
    with db() as c:
        rows=c.execute("""SELECT p.slug,t.name,t.description,d.slug AS dept,co.slug AS collection,
          (SELECT id FROM product_images WHERE product_id=p.id AND approved_at IS NOT NULL
            AND trim(alt_text)<>'' ORDER BY sort_order,id LIMIT 1) AS cover_id,
          pack.id AS pack_id,pack.pack_label FROM product_translations t JOIN products p ON p.id=t.product_id
        JOIN collections co ON co.id=p.collection_id JOIN departments d ON d.id=co.department_id
        LEFT JOIN LATERAL (SELECT id,pack_label FROM variants WHERE product_id=p.id AND active
          ORDER BY weight_g NULLS LAST,id LIMIT 1) pack ON true
        WHERE t.locale=%s AND t.approved_at IS NOT NULL AND """+release.product_condition()+""" AND (t.name ILIKE %s OR t.description ILIKE %s) ORDER BY t.name,p.id LIMIT 101 OFFSET %s""",(locale,'%'+q+'%','%'+q+'%',offset)).fetchall()
        alternatives=catalog_alternates(c,locale) if not q and not offset else []
    g.eligible=bool(rows)
    return render_template('localized.html',locale=locale,ui=LOCALES[locale],title=LOCALES[locale][1],alternates=alternatives,description=LOCALIZED_BUYING[locale]['intro'] if release.available('/l/'+locale+'/buying-guide/') else LOCALES[locale][1]+' | House of Fragrance Oils',buying_title=LOCALIZED_BUYING[locale]['title'] if release.available('/l/'+locale+'/buying-guide/') else None,rows=rows[:100],q=q,**release.paging(rows,offset,q=q))
@bp.get('/l/<locale>/products/<slug>/')
def localized_product(locale,slug):
    if locale not in LOCALES:abort(404)
    with db() as c:
        p=c.execute("""SELECT p.id,p.slug,t.name,t.description,d.slug AS dept,co.slug AS collection FROM product_translations t JOIN products p ON p.id=t.product_id JOIN collections co ON co.id=p.collection_id JOIN departments d ON d.id=co.department_id
        WHERE t.locale=%s AND p.slug=%s AND t.approved_at IS NOT NULL AND """+release.product_condition(),(locale,slug)).fetchone()
        if not p:abort(404)
        alternates=alternate_products(c,p['id'],slug)
        data=catalog.details(c,p)
    return render_template('localized.html',locale=locale,ui=LOCALES[locale],title=p['name'],product=p,
        alternates=alternates,labels=LABELS[locale],csrf=csrf(),structured=catalog.schema(p,data,request.path),**data)

def translation_version(source, translation):
    return release.digest([source['id'], source['version'], translation.get('version')])


@bp.get('/staff/product/<int:pid>/translations/')
@staff_required
def translation_review(pid):
    lang=request.args.get('lang','fr')
    if lang not in LOCALES:abort(404)
    with db() as c:
        source=c.execute("""SELECT id,name,description,xmin::text AS version
                            FROM products WHERE id=%s""",(pid,)).fetchone()
        if not source:abort(404)
        translations={r['locale']:r for r in c.execute("""SELECT locale,name,description,
            reviewer,approved_at,xmin::text AS version FROM product_translations WHERE product_id=%s""",(pid,))
            if r['locale'] in LOCALES}
    current=translations.get(lang,{})
    return view('Product translations',source=source,languages=LOCALES,editing=lang,
                translations=translations,current=current,revision=translation_version(source,current),
                approved_count=sum(bool(r['approved_at']) for r in translations.values()))


@bp.post('/staff/product/<int:pid>/translation/')
@staff_required
def translation_save(pid):
    guard();locale=field('locale',10);reviewer=field('reviewer',100,False);approved=request.form.get('confirm')=='yes'
    if locale not in LOCALES or (approved and not reviewer):abort(400)
    revision=field('revision',64)
    with db() as c:
        source=c.execute('SELECT id,xmin::text AS version FROM products WHERE id=%s FOR UPDATE',(pid,)).fetchone()
        if not source:abort(404)
        current=c.execute('SELECT xmin::text AS version FROM product_translations WHERE product_id=%s AND locale=%s FOR UPDATE',
                          (pid,locale)).fetchone() or {}
        if revision!=translation_version(source,current):abort(409)
        c.execute("""INSERT INTO product_translations(product_id,locale,name,description,reviewer,approved_at) VALUES(%s,%s,%s,%s,%s,CASE WHEN %s THEN now() ELSE NULL END)
          ON CONFLICT(product_id,locale) DO UPDATE SET name=excluded.name,description=excluded.description,reviewer=excluded.reviewer,approved_at=excluded.approved_at""",(pid,locale,field('name',200),field('description',4000),reviewer or None,approved))
        audit(c,'publish' if approved else 'draft','product_translation',str(pid)+':'+locale)
    return redirect(url_for('ops.translation_review',pid=pid,lang=locale))
@bp.get('/staff/markets/registry/')
@staff_required
def country_registry():
    with db() as c:rows=c.execute("SELECT r.code,r.name,m.approved_at FROM country_registry r LEFT JOIN market_profiles m ON m.country_code=r.code ORDER BY r.name").fetchall()
    return view('Geographic registry',registry_rows=rows)
@bp.post('/account/favorite/')
@customer_required
def favorite():
    guard();pid=number('product_id',1);active=request.form.get('active')!='no'
    with db() as c:
        if not c.execute("SELECT id FROM products p WHERE p.id=%s AND "+release.product_condition(),(pid,)).fetchone():abort(404)
        c.execute("INSERT INTO favorites(customer_id,product_id,active) VALUES(%s,%s,%s) ON CONFLICT(customer_id,product_id) DO UPDATE SET active=excluded.active",(session['customer'],pid,active))
    return redirect(url_for('ops.favorites'))
@bp.get('/account/favorites/')
@customer_required
def favorites():
    with db() as c:rows=c.execute("SELECT p.id,p.slug,p.name,p.description FROM favorites f JOIN products p ON p.id=f.product_id WHERE f.customer_id=%s AND f.active AND "+release.product_condition()+" ORDER BY p.name",(session['customer'],)).fetchall()
    return view('Saved products',favorite_rows=rows)
@bp.get('/compare/')
def compare():
    keys=list(dict.fromkeys(request.args.getlist('p')))
    if len(keys)>4 or any(len(k)>120 for k in keys):
        return view('Compare fragrances',compare_rows=[],compare_error='Choose at most four materials.'),422
    with db() as c:
        rows=c.execute("""SELECT p.id,p.slug,p.name,p.fragrance_family,p.notes_top,p.notes_middle,
            p.notes_base,p.origin_country,d.slug AS dept FROM products p
            JOIN collections co ON co.id=p.collection_id JOIN departments d ON d.id=co.department_id
            WHERE p.slug=ANY(%s) AND """
            +release.product_condition()+" ORDER BY p.name",(keys,)).fetchall()
        for row in rows:
            row.update(catalog.details(c,row))
    return view('Compare fragrances',compare_rows=rows,
        compare_error='Some selections are no longer available.' if len(keys)!=len(rows) else '')

@bp.get('/l/<locale>/buying-guide/')
def buying_guide(locale):
    if locale not in LOCALES:abort(404)
    g=LOCALIZED_BUYING[locale]
    return render_template('localized.html',locale=locale,ui=LOCALES[locale],title=g['title'],buying=g,alternates=[(k,release.absolute('/l/'+k+'/buying-guide/')) for k in LOCALIZED_BUYING if release.available('/l/'+k+'/buying-guide/')] if origin() else [],canonical=origin()+request.path if origin() else None)

# Pack, quantity, quote basket, documents and application evidence.
LABELS={
 'fr':('Format','Quantité','Ajouter au devis','Documents','Essais'),
 'de':('Packung','Menge','Zur Angebotsanfrage','Dokumente','Anwendungstests'),
 'es':('Formato','Cantidad','Añadir a la solicitud','Documentos','Pruebas'),
 'it':('Formato','Quantità','Aggiungi al preventivo','Documenti','Prove'),
 'pt':('Embalagem','Quantidade','Adicionar ao pedido de cotação','Documentos','Testes'),
 'pl':('Opakowanie','Ilość','Dodaj do zapytania','Dokumenty','Testy'),
 'ar':('العبوة','الكمية','أضف إلى طلب عرض السعر','المستندات','اختبارات الاستخدام'),
 'ru':('Упаковка','Количество','Добавить в запрос','Документы','Испытания'),
 'ja':('容量','数量','見積もりに追加','資料','用途試験'),
 'zh':('包装','数量','加入询价单','文件','应用测试'),
 'ha':('Marufi','Yawa','Ƙara zuwa neman farashi','Takardu','Gwaje-gwaje'),
 'sw':('Kifurushi','Idadi','Ongeza kwenye ombi la bei','Nyaraka','Majaribio'),
 'hi':('पैक','मात्रा','कोटेशन में जोड़ें','दस्तावेज़','परीक्षण'),
 "tr":("Paket","Miktar","Teklif talebine ekle","Belgeler","Uygulama testleri"),
 "nl":("Verpakking","Hoeveelheid","Toevoegen aan offerteaanvraag","Documenten","Toepassingstests"),
 "ko":("포장 단위","수량","견적 요청에 추가","서류","적용 시험"),
 "th":("ขนาดบรรจุ","จำนวน","เพิ่มในคำขอใบเสนอราคา","เอกสาร","การทดสอบการใช้งาน"),
 "vi":("Quy cách","Số lượng","Thêm vào yêu cầu báo giá","Tài liệu","Thử nghiệm ứng dụng"),
 "id":("Kemasan","Jumlah","Tambahkan ke permintaan penawaran","Dokumen","Uji aplikasi")}


def catalog_alternates(c,locale='en'):
    """Only group complete translations with the same underlying catalog."""
    if not origin():return []
    langs=c.execute("""WITH eligible AS (SELECT p.id FROM products p WHERE """+release.product_condition()+""")
        SELECT t.locale FROM eligible e JOIN product_translations t ON t.product_id=e.id
        WHERE t.approved_at IS NOT NULL GROUP BY t.locale
        HAVING count(*)=(SELECT count(*) FROM eligible) ORDER BY t.locale""").fetchall()
    targets=[(row['locale'],origin()+'/l/'+row['locale']+'/shop/') for row in langs if row['locale'] in LOCALES]
    if not targets or (locale!='en' and locale not in dict(targets)):return []
    return [('en',origin()+'/shop/')]+targets
