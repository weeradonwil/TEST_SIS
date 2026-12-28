import sqlite3
from .validation import positive_id, query_text, validate
from flask import Blueprint, g, render_template, request, redirect, url_for, session, abort, flash, jsonify
from .db import get_db
from .permissions import login_required, roles_required
bp=Blueprint('erp',__name__)
TABLES={'employees':('พนักงาน',['name','department','title','email','status']),'products':('สินค้า',['sku','name','category','quantity','price']),'customers':('ลูกค้า',['name','email','phone','company']),'orders':('คำสั่งซื้อ',['order_no','customer_id','status','total'])}
@bp.get('/dashboard')
@login_required
def dashboard():
    db=get_db(); counts={k:db.execute('SELECT COUNT(*) FROM '+k).fetchone()[0] for k in ('employees','products','customers','orders','quote_requests')}
    counts['sales']=db.execute("SELECT COALESCE(SUM(total),0) FROM orders WHERE status='completed'").fetchone()[0]
    counts['completed_orders']=db.execute("SELECT COUNT(*) FROM orders WHERE status='completed'").fetchone()[0]
    recent=db.execute('SELECT order_no,status,total,created_at FROM orders ORDER BY id DESC LIMIT 5').fetchall()
    return render_template('dashboard.html',counts=counts,recent=recent)
@bp.get('/dashboard/metrics')
@login_required
def dashboard_metrics():
    db=get_db()
    counts={key:db.execute('SELECT COUNT(*) FROM '+table).fetchone()[0]
            for key,table in [('employees','employees'),('products','products'),('customers','customers'),('orders','orders'),('quote_requests','quote_requests')]}
    completed=db.execute("SELECT COUNT(*),COALESCE(SUM(total),0) FROM orders WHERE status='completed'").fetchone()
    counts['sales']=completed[1]
    counts['completed_orders']=completed[0]
    recent=db.execute('SELECT order_no,status,total,created_at FROM orders ORDER BY id DESC LIMIT 5').fetchall()
    counts['recent']=[dict(row) for row in recent]
    return jsonify(counts)
@bp.route('/erp/quote-requests',methods=['GET','POST'])
@login_required
def quote_requests():
    if request.method=='POST':
        request_id = request.form.get('request_id', '')
        if not positive_id(request_id):
            abort(400)
        status=request.form.get('status','')
        if status not in ('new','reviewing','quoted','closed'): abort(400)
        db = get_db()
        with db:
            cur = db.execute('UPDATE quote_requests SET status=?,updated_at=CURRENT_TIMESTAMP WHERE id=?',
                             (status, int(request_id)))
            if not cur.rowcount:
                abort(404)
        g.event_type = 'quote_status_updated'
        flash('อัปเดตสถานะคำขอแล้ว','success'); return redirect(url_for('erp.quote_requests'))
    rows=get_db().execute('''SELECT q.id,q.reference,q.contact_name,q.company,q.email,q.status,q.created_at,
        COUNT(i.id) AS item_count FROM quote_requests q
        LEFT JOIN quote_request_items i ON i.quote_request_id=q.id GROUP BY q.id ORDER BY q.id DESC''').fetchall()
    return render_template('erp/quote_requests.html',title='คำขอใบเสนอราคา',rows=rows,can_update=session.get('role') in ('admin','manager'))
@bp.get('/erp/quote-requests/<int:request_id>')
@login_required
def quote_request_detail(request_id):
    db=get_db()
    quote=db.execute('SELECT * FROM quote_requests WHERE id=?',(request_id,)).fetchone()
    if not quote: abort(404)
    items=db.execute('''SELECT sku_snapshot,product_name_snapshot,quantity,unit_price,quantity*unit_price AS line_total
        FROM quote_request_items WHERE quote_request_id=? ORDER BY id''',(request_id,)).fetchall()
    return render_template('erp/quote_request_detail.html',title='รายละเอียดคำขอ',quote=quote,items=items,can_update=session.get('role') in ('admin','manager'))
@bp.route('/<section>',methods=['GET','POST'])
@login_required
def listing(section):
    if section not in TABLES and section not in ('documents','activity'): abort(404)
    if section not in TABLES and request.method == 'POST':
        abort(405)
    if section=='documents': rows=get_db().execute('SELECT * FROM documents ORDER BY id DESC').fetchall(); return render_template('list.html',title='เอกสาร',section=section,columns=['title','document_type','status','reference','created_at'],rows=rows,fields=[],readonly=True,query='')
    if section == 'activity':
        rows = get_db().execute("""SELECT timestamp,event_type,method,endpoint,status_code,actor_role,
            COALESCE(actor_id,'–') AS actor_id,
            CASE WHEN json_valid(details) THEN COALESCE(json_extract(details,'$.target_user_id'),'–')
                 ELSE '–' END AS target_id
            FROM activity_logs ORDER BY id DESC LIMIT 100""").fetchall()
        return render_template('list.html', title='ประวัติการใช้งาน', section=section,
            columns=['timestamp','event_type','actor_id','actor_role','target_id','method','endpoint','status_code'],
            rows=rows, fields=[], readonly=True, query='')
    title,fields=TABLES[section]; db=get_db(); query=query_text('q', 100); col='name' if section!='orders' else 'order_no'
    page = query_text('page', 9) if 'page' in request.args else '1'
    if not positive_id(page):
        abort(400)
    page = int(page)
    where=f' WHERE {col} LIKE ?' if query else ''
    params=('%'+query+'%',) if query else ()
    total=db.execute(f'SELECT COUNT(*) FROM {section}'+where,params).fetchone()[0]; page_size=10; pages=max(1,(total+page_size-1)//page_size); page=min(page,pages)
    if section == 'orders':
        rows=db.execute('''SELECT o.*, c.name AS customer_name,
            COALESCE(GROUP_CONCAT(p.name || ' × ' || oi.quantity, ', '), 'ยังไม่มีรายการสินค้า') AS item_summary
            FROM orders o JOIN customers c ON c.id=o.customer_id
            LEFT JOIN order_items oi ON oi.order_id=o.id LEFT JOIN products p ON p.id=oi.product_id
            WHERE (? = '' OR o.order_no LIKE ?) GROUP BY o.id ORDER BY o.id DESC LIMIT ? OFFSET ?''',
            (query, '%'+query+'%', page_size, (page-1)*page_size)).fetchall()
        columns=['id','order_no','customer_name','item_summary','status','total','created_at']
    else:
        rows=db.execute(f'SELECT * FROM {section}'+where+' ORDER BY id DESC LIMIT ? OFFSET ?',params+(page_size,(page-1)*page_size)).fetchall()
        columns=['id']+fields+['created_at']
    status = 200
    if request.method == 'POST':
        result = save_record(section, fields)
        if result is not None:
            return result
        status = 400
    return render_template('list.html', title=title, section=section, columns=columns,
                           rows=rows, fields=fields, readonly=False, query=query,
                           page=page, pages=pages, total=total), status


def save_record(section, fields, item_id=None):
    # Section and field names come exclusively from TABLES.
    values = {key: request.form.get(key, '').strip() for key in fields}
    error = validate(section, values)
    if error:
        g.event_type = 'validation_failed'
        flash(error, 'danger')
        return None
    db = get_db()
    try:
        with db:
            db.execute('BEGIN IMMEDIATE')
            if section == 'employees' and item_id is not None:
                linked_admin = db.execute("SELECT id FROM users WHERE employee_id=? AND role='admin'",
                                          (item_id,)).fetchone()
                if linked_admin and g.actor_role != 'admin':
                    abort(403)
                if linked_admin and values['status'] == 'inactive' and not db.execute("""
                        SELECT 1 FROM users u LEFT JOIN employees e ON e.id=u.employee_id
                        WHERE u.role='admin' AND u.is_active=1 AND u.temporary_until IS NULL
                        AND (u.employee_id IS NULL OR (u.employee_id!=? AND e.status='active'))
                        """, (item_id,)).fetchone():
                    flash('ต้องมีผู้ดูแลระบบที่ใช้งานได้อย่างน้อยหนึ่งบัญชี', 'danger')
                    return None
                if values['status'] == 'inactive' and db.execute(
                        'SELECT 1 FROM users WHERE employee_id=? AND id=?', (item_id, g.actor_id)).fetchone():
                    flash('ไม่สามารถปิดสถานะพนักงานของตนเองได้', 'danger')
                    return None
            if section == 'orders' and item_id is not None:
                # Legacy manually entered orders have no lines.
                total = db.execute('''SELECT ROUND(SUM(quantity*unit_price),2)
                                      FROM order_items WHERE order_id=?''', (item_id,)).fetchone()[0]
                if total is not None:
                    values['total'] = total
            params = [values[key] for key in fields]
            if item_id is None:
                columns = ','.join(fields)
                placeholders = ','.join('?' for _ in fields)
                db.execute(f'INSERT INTO {section}({columns}) VALUES ({placeholders})', params)
            else:
                assignments = ','.join(f'{key}=?' for key in fields)
                result = db.execute(f'UPDATE {section} SET {assignments},updated_at=CURRENT_TIMESTAMP WHERE id=?',
                                    params + [item_id])
                if not result.rowcount:
                    abort(404)
                if section == 'employees' and values['status'] == 'inactive':
                    db.execute('''DELETE FROM login_sessions WHERE user_id IN
                                  (SELECT id FROM users WHERE employee_id=?)''', (item_id,))
    except sqlite3.IntegrityError:
        abort(409)
    g.event_type = 'record_created' if item_id is None else 'record_updated'
    flash('บันทึกข้อมูลแล้ว', 'success')
    return redirect(url_for('erp.listing', section=section))


@bp.route('/<section>/<int:item_id>/edit',methods=['GET','POST'])
@login_required
def edit(section,item_id):
    if section not in TABLES: abort(404)
    title,fields=TABLES[section]; db=get_db(); row=db.execute('SELECT * FROM '+section+' WHERE id=?',(item_id,)).fetchone()
    if not row: abort(404)
    if request.method == 'POST':
        result = save_record(section, fields, item_id)
        if result is not None:
            return result
    return render_template('edit.html',title=title,section=section,fields=fields,row=row), (400 if request.method == 'POST' else 200)
@bp.get('/orders/<int:item_id>')
@login_required
def order_detail(item_id):
    db=get_db()
    order=db.execute('''SELECT o.*,c.name AS customer_name,c.email AS customer_email,c.company AS customer_company
        FROM orders o JOIN customers c ON c.id=o.customer_id WHERE o.id=?''',(item_id,)).fetchone()
    if not order: abort(404)
    items=db.execute('''SELECT p.sku,p.name,p.category,oi.quantity,oi.unit_price,
        oi.quantity*oi.unit_price AS line_total FROM order_items oi JOIN products p ON p.id=oi.product_id
        WHERE oi.order_id=? ORDER BY oi.id''',(item_id,)).fetchall()
    return render_template('order_detail.html',title='รายละเอียดคำสั่งซื้อ',order=order,items=items)
@bp.post('/<section>/<int:item_id>/delete')
@roles_required('admin','manager')
def delete(section,item_id):
    if section not in TABLES: abort(404)
    db=get_db()
    try:
        with db:
            db.execute('BEGIN IMMEDIATE')
            # ON DELETE SET NULL would otherwise remove the account's status check.
            if section == 'employees' and db.execute(
                    'SELECT 1 FROM users WHERE employee_id=?', (item_id,)).fetchone():
                abort(409)
            if not db.execute('DELETE FROM '+section+' WHERE id=?', (item_id,)).rowcount:
                abort(404)
    except sqlite3.IntegrityError:
        abort(409)
    g.event_type = 'record_deleted'
    flash('ลบรายการแล้ว', 'success')
    return redirect(url_for('erp.listing', section=section))
