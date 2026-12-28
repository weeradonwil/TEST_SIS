import re
import uuid
import json
import time
from .security import fingerprint
from .validation import EMAIL, PHONE, positive_id, query_text, valid_text
from flask import Blueprint, g, session, abort, flash, redirect, render_template, request, url_for
from .db import get_db

bp = Blueprint('storefront', __name__)
PRODUCT_IMAGE_SKUS = {f'NS-{code}' for code in ('100','200','300',*(f'{number}' for number in range(401,415)))}

@bp.app_template_filter('product_image')
def product_image(sku):
    if sku not in PRODUCT_IMAGE_SKUS:
        return None
    return url_for('static',filename=f'images/products/{sku}.png')

def public_products():
    return get_db().execute('SELECT id,sku,name,category,quantity,price FROM products WHERE quantity>0 ORDER BY category,name').fetchall()

@bp.get('/')
def home():
    db=get_db()
    products=db.execute('SELECT id,sku,name,category,quantity,price FROM products WHERE quantity>0 ORDER BY id DESC LIMIT 6').fetchall()
    categories=db.execute('SELECT DISTINCT category FROM products WHERE quantity>0 ORDER BY category').fetchall()
    product_count=db.execute('SELECT COUNT(*) FROM products WHERE quantity>0').fetchone()[0]
    return render_template('storefront/home.html',products=products,categories=categories,product_count=product_count)

@bp.get('/catalog')
def catalog():
    db=get_db(); query=query_text('q', 100); category=query_text('category', 80)
    categories=db.execute('SELECT DISTINCT category FROM products WHERE quantity>0 ORDER BY category').fetchall()
    clauses=['quantity>0']; params=[]
    if query:
        clauses.append('(name LIKE ? OR sku LIKE ?)'); params.extend([f'%{query}%',f'%{query}%'])
    if category:
        clauses.append('category=?'); params.append(category)
    rows=db.execute('SELECT id,sku,name,category,quantity,price FROM products WHERE '+' AND '.join(clauses)+' ORDER BY category,name',params).fetchall()
    return render_template('storefront/catalog.html',products=rows,categories=categories,query=query,selected_category=category)

@bp.get('/catalog/<int:product_id>')
def product_detail(product_id):
    product=get_db().execute('SELECT id,sku,name,category,quantity,price FROM products WHERE id=? AND quantity>0',(product_id,)).fetchone()
    if not product: abort(404)
    return render_template('storefront/product.html',product=product)

def quote_form(products,selected_product_id=None,form_data=None):
    return render_template('storefront/quote_form.html',products=products,
                           selected_product_id=selected_product_id,form_data=form_data or {})

@bp.route('/request-quote',methods=['GET','POST'])
def request_quote():
    products=public_products()
    if request.method in ('GET', 'HEAD'):
        selected = request.args.get('product_id')
        if selected is not None:
            if not positive_id(selected):
                abort(400)
            selected = int(selected)
            if not any(product['id'] == selected for product in products):
                abort(404)
        return quote_form(products,selected)
    data={key:request.form.get(key,'').strip() for key in ('company','contact_name','email','phone','message')}
    product_ids=request.form.getlist('product_id'); quantities=request.form.getlist('quantity')
    errors=[]
    if any(not valid_text(value, 1000, key == 'message') for key, value in data.items()):
        errors.append('ข้อมูลไม่ถูกต้อง')
    if data['phone'] and not PHONE.fullmatch(data['phone']):
        errors.append('กรุณาตรวจสอบเบอร์โทร')
    if not 2 <= len(data['contact_name']) <= 120: errors.append('กรุณากรอกชื่อผู้ติดต่อ 2–120 ตัวอักษร')
    if len(data['company'])>160: errors.append('ชื่อบริษัทต้องไม่เกิน 160 ตัวอักษร')
    if len(data['email'])>254 or not EMAIL.fullmatch(data['email']): errors.append('กรุณากรอกอีเมลที่ถูกต้อง')
    if len(data['phone'])>40: errors.append('เบอร์โทรต้องไม่เกิน 40 ตัวอักษร')
    if len(data['message'])>1000: errors.append('รายละเอียดเพิ่มเติมต้องไม่เกิน 1,000 ตัวอักษร')
    if len(product_ids)!=len(quantities) or not product_ids or len(product_ids)>20: errors.append('เลือกสินค้าอย่างน้อย 1 รายการ และไม่เกิน 20 รายการ')
    items = {}
    if not errors:
        for raw_id, raw_qty in zip(product_ids, quantities):
            if not positive_id(raw_id) or not re.fullmatch('[0-9]{1,4}', raw_qty) or int(raw_qty) < 1:
                errors.append('กรุณาเลือกสินค้าและระบุจำนวน 1 ถึง 9,999 ชิ้น')
                break
            pid = int(raw_id)
            if pid in items:
                errors.append('สินค้าเดียวกันเลือกซ้ำไม่ได้')
                break
            items[pid] = int(raw_qty)
    if not errors:
        reference = save_quote(data, items)
        if reference:
            session['quote_reference'] = reference
            return redirect(url_for('storefront.quote_success', reference=reference))
        errors.append('สินค้าไม่พร้อมจำหน่ายหรือจำนวนเกินสต็อก')
    for error in errors:
        flash(error, 'danger')
    return quote_form(products, form_data=data), 400


def save_quote(data, items):
    # Serialize stock reads, replay detection and the two inserts as one unit.
    key = fingerprint(json.dumps([session['csrf_token'], data, sorted(items.items())], sort_keys=True))
    db = get_db()
    with db:
        db.execute('BEGIN IMMEDIATE')
        now = int(time.time())
        db.execute('DELETE FROM quote_submissions WHERE expires<=?', (now,))
        previous = db.execute('''SELECT q.reference FROM quote_submissions s
                                 JOIN quote_requests q ON q.id=s.quote_id WHERE s.fingerprint=?''',
                              (key,)).fetchone()
        if previous:
            g.event_type = 'quote_duplicate'
            return previous['reference']
        lines = []
        for pid, qty in items.items():
            product = db.execute('SELECT sku,name,price FROM products WHERE id=? AND quantity>=?',
                                 (pid, qty)).fetchone()
            if not product:
                return None
            lines.append((pid, product['sku'], product['name'], qty, product['price']))
        reference = 'QT-' + uuid.uuid4().hex[:10].upper()
        quote_id = db.execute('''INSERT INTO quote_requests(reference,company,contact_name,email,phone,message)
                                 VALUES (?,?,?,?,?,?)''',
                              (reference, data['company'], data['contact_name'], data['email'],
                               data['phone'], data['message'])).lastrowid
        db.executemany('''INSERT INTO quote_request_items
                          (quote_request_id,product_id,sku_snapshot,product_name_snapshot,quantity,unit_price)
                          VALUES (?,?,?,?,?,?)''', [(quote_id, *line) for line in lines])
        db.execute('INSERT INTO quote_submissions(fingerprint,quote_id,expires) VALUES (?,?,?)',
                   (key, quote_id, now + 120))
    g.event_type = 'quote_created'
    return reference


@bp.get('/request-quote/sent')
def quote_success():
    reference=request.args.get('reference','')
    if not re.fullmatch(r'QT-[A-F0-9]{10}',reference) or reference != session.get('quote_reference'):
        abort(404)
    return render_template('storefront/quote_success.html',reference=reference)
