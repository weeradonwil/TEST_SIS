from flask import Blueprint, render_template, request, redirect, url_for, session, abort, flash, jsonify
from .db import get_db
from .permissions import login_required, roles_required
bp=Blueprint('erp',__name__)
TABLES={'employees':('พนักงาน',['name','department','title','email','status']),'products':('สินค้า',['sku','name','category','quantity','price']),'customers':('ลูกค้า',['name','email','phone','company']),'orders':('คำสั่งซื้อ',['order_no','customer_id','status','total'])}
@bp.get('/dashboard')
@login_required
def dashboard():
    db=get_db(); counts={k:db.execute('SELECT COUNT(*) FROM '+k).fetchone()[0] for k in ('employees','products','customers','orders')}
    counts['sales']=db.execute("SELECT COALESCE(SUM(total),0) FROM orders WHERE status='completed'").fetchone()[0]
    counts['completed_orders']=db.execute("SELECT COUNT(*) FROM orders WHERE status='completed'").fetchone()[0]
    recent=db.execute('SELECT order_no,status,total,created_at FROM orders ORDER BY id DESC LIMIT 5').fetchall()
    return render_template('dashboard.html',counts=counts,recent=recent)
@bp.get('/dashboard/metrics')
@login_required
def dashboard_metrics():
    db=get_db()
    counts={key:db.execute('SELECT COUNT(*) FROM '+table).fetchone()[0]
            for key,table in [('employees','employees'),('products','products'),('customers','customers'),('orders','orders')]}
    completed=db.execute("SELECT COUNT(*),COALESCE(SUM(total),0) FROM orders WHERE status='completed'").fetchone()
    counts['sales']=completed[1]
    counts['completed_orders']=completed[0]
    recent=db.execute('SELECT order_no,status,total,created_at FROM orders ORDER BY id DESC LIMIT 5').fetchall()
    return jsonify(counts, recent=[dict(row) for row in recent])
@bp.route('/<section>',methods=['GET','POST'])
@login_required
def listing(section):
    if section not in TABLES and section not in ('documents','users','activity'): abort(404)
    if section in ('users','activity') and session['role']!='admin': abort(403)
    if section=='documents': rows=get_db().execute('SELECT * FROM documents ORDER BY id DESC').fetchall(); return render_template('list.html',title='เอกสาร',section=section,columns=['title','document_type','status','reference','created_at'],rows=rows,fields=[],readonly=True,query='')
    if section=='users': rows=get_db().execute('SELECT id,username,role,created_at FROM users ORDER BY id').fetchall(); return render_template('list.html',title='ผู้ใช้และบทบาท',section=section,columns=['id','username','role','created_at'],rows=rows,fields=[],readonly=True,query='')
    if section=='activity': rows=get_db().execute('SELECT timestamp,event_type,method,endpoint,status_code,actor_role FROM activity_logs ORDER BY id DESC LIMIT 100').fetchall(); return render_template('list.html',title='ประวัติการใช้งาน',section=section,columns=['timestamp','event_type','method','endpoint','status_code','actor_role'],rows=rows,fields=[],readonly=True,query='')
    title,fields=TABLES[section]; db=get_db(); query=request.args.get('q','').strip(); col='name' if section!='orders' else 'order_no'
    try: page=max(1,int(request.args.get('page','1')))
    except ValueError: page=1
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
    allowed=('admin','manager') if section=='employees' else ('admin','manager','staff')
    if request.method=='POST':
        if session['role'] not in allowed: abort(403)
        values={f:request.form.get(f,'').strip() for f in fields}; error=validate(section,values)
        if error: flash(error,'danger')
        else:
            try:
                db.execute(f"INSERT INTO {section}({','.join(fields)}) VALUES ({','.join('?' for _ in fields)})",[values[f] for f in fields]); db.commit(); flash('บันทึกข้อมูลแล้ว','success'); return redirect(url_for('erp.listing',section=section))
            except Exception: db.rollback(); flash('บันทึกไม่สำเร็จ กรุณาตรวจสอบข้อมูลซ้ำหรือความสัมพันธ์','danger')
    return render_template('list.html',title=title,section=section,columns=columns,rows=rows,fields=fields,readonly=session['role'] not in allowed,query=query,page=page,pages=pages,total=total)
def validate(section,v):
    if any(not x for x in v.values()): return 'กรุณากรอกข้อมูลให้ครบทุกช่อง'
    if section=='employees' and ('@' not in v['email'] or v['status'] not in ('active','inactive')): return 'อีเมลหรือสถานะไม่ถูกต้อง'
    if section=='customers' and '@' not in v['email']: return 'รูปแบบอีเมลไม่ถูกต้อง'
    if section=='products':
        if not v['quantity'].isdigit() or int(v['quantity'])<0: return 'จำนวนสินค้าต้องเป็นเลขศูนย์หรือจำนวนเต็มบวก'
        try:
            if float(v['price'])<0: raise ValueError()
        except ValueError: return 'ราคาต้องเป็นเลขศูนย์หรือจำนวนบวก'
    if section=='orders':
        if v['status'] not in ('pending','processing','completed','cancelled'): return 'สถานะคำสั่งซื้อไม่ถูกต้อง'
        try:
            if int(v['customer_id']) < 1 or float(v['total']) < 0: raise ValueError()
        except ValueError: return 'ข้อมูลลูกค้าหรือยอดรวมไม่ถูกต้อง'
    return None
@bp.route('/<section>/<int:item_id>/edit',methods=['GET','POST'])
@login_required
def edit(section,item_id):
    if section not in TABLES: abort(404)
    title,fields=TABLES[section]; db=get_db(); row=db.execute('SELECT * FROM '+section+' WHERE id=?',(item_id,)).fetchone()
    if not row: abort(404)
    allowed=('admin','manager') if section=='employees' else ('admin','manager','staff')
    if session['role'] not in allowed: abort(403)
    if request.method=='POST':
        values={f:request.form.get(f,'').strip() for f in fields}; error=validate(section,values)
        if error: flash(error,'danger')
        else:
            try:
                db.execute(f"UPDATE {section} SET {','.join(f+'=?' for f in fields)},updated_at=CURRENT_TIMESTAMP WHERE id=?",[values[f] for f in fields]+[item_id]); db.commit(); flash('แก้ไขข้อมูลแล้ว','success'); return redirect(url_for('erp.listing',section=section))
            except Exception: db.rollback(); flash('บันทึกไม่สำเร็จ','danger')
    return render_template('edit.html',title=title,section=section,fields=fields,row=row)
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
    get_db().execute('DELETE FROM '+section+' WHERE id=?',(item_id,)); get_db().commit(); flash('ลบรายการแล้ว','success'); return redirect(url_for('erp.listing',section=section))
