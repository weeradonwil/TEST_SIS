"""Employee accounts, separate from the public catalog and customer requests."""
import secrets
from time import time

from flask import Blueprint, abort, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from .db import USERNAME, get_db, valid_password
from .permissions import ROLES, login_required, roles_required, session_digest
from .validation import positive_id, query_text, valid_text

bp = Blueprint('accounts', __name__)
ROLE_NAMES = {'staff': 'พนักงาน', 'manager': 'ผู้จัดการ', 'admin': 'ผู้ดูแลระบบ'}
STATES = {'active': 'ใช้งาน', 'locked': 'ล็อกชั่วคราว', 'pending': 'รอเปลี่ยนรหัส', 'expired': 'รหัสหมดอายุ',
          'disabled': 'ปิดบัญชี', 'inactive': 'พนักงานไม่ทำงานแล้ว'}
ACCOUNT = """
    SELECT u.id, u.username, u.role, u.employee_id, u.display_name, u.is_active,
           datetime(u.last_login_at, '+7 hours') AS last_login, e.name, e.email,
           e.department, e.title, e.status AS employee_status, f.failures,
           datetime(f.locked_until, 'unixepoch', '+7 hours') AS unlock_at,
           CASE WHEN u.is_active=0 THEN 'disabled'
                WHEN e.status='inactive' THEN 'inactive'
                WHEN u.temporary_until<=unixepoch() THEN 'expired'
                WHEN f.locked_until>(julianday('now')-2440587.5)*86400 THEN 'locked'
                WHEN u.temporary_until IS NOT NULL THEN 'pending'
                ELSE 'active' END AS state
    FROM users u LEFT JOIN employees e ON e.id=u.employee_id
    LEFT JOIN login_failures f ON f.user_id=u.id
"""


@bp.app_context_processor
def role_labels():
    return dict(role_names=ROLE_NAMES, account_states=STATES)


def account(user_id):
    row = get_db().execute(ACCOUNT + ' WHERE u.id=?', (user_id,)).fetchone()
    if not row:
        abort(404)
    return row


def begin_account_change(db):
    # Check again after waiting for other account changes, including revocations.
    db.execute('BEGIN IMMEDIATE')
    if not db.execute("""SELECT 1 FROM login_sessions s JOIN users u ON u.id=s.user_id
            WHERE s.digest=? AND s.expires>unixepoch() AND u.id=? AND u.role=? AND u.is_active=1
            AND (u.temporary_until IS NULL OR u.temporary_until>unixepoch())""",
            (session_digest(), g.actor_id, g.actor_role)).fetchone():
        abort(403)


def revoke(db, user_id):
    db.execute('DELETE FROM login_sessions WHERE user_id=?', (user_id,))


@bp.get('/users')
@roles_required('admin')
def users():
    q = query_text('q', 100)
    role = query_text('role', 10)
    status = query_text('status', 10)
    page = query_text('page', 9) if 'page' in request.args else '1'
    if (role and role not in ROLES) or (status and status not in STATES) or not positive_id(page):
        abort(400)
    sql = """ FROM (""" + ACCOUNT + """) WHERE (?='' OR role=?) AND (?='' OR state=?)
          AND (username LIKE ? OR name LIKE ? OR display_name LIKE ?)"""
    params = (role, role, status, status) + (f'%{q}%',) * 3
    db = get_db()
    total = db.execute('SELECT COUNT(*)' + sql, params).fetchone()[0]
    pages = max(1, (total + 9) // 10)
    page = min(int(page), pages)
    rows = db.execute('SELECT *' + sql + ' ORDER BY id DESC LIMIT 10 OFFSET ?',
                      params + ((page - 1) * 10,)).fetchall()
    return render_template('accounts/users.html', title='ผู้ใช้และบทบาท', rows=rows,
                           q=q, role=role, status=status, page=page, pages=pages, total=total)


def available_employees(db):
    return db.execute("""SELECT id,name,department FROM employees e WHERE status='active'
                         AND NOT EXISTS (SELECT 1 FROM users u WHERE u.employee_id=e.id)
                         ORDER BY name""").fetchall()


def form(user=None, error=None):
    if error:
        g.event_type = 'validation_failed'
        flash(error, 'danger')
    return render_template('accounts/form.html', title='จัดการบัญชี' if user else 'สร้างบัญชี',
                           user=user, employees=available_employees(get_db())), 400 if error else 200


def issue_password(db, username, user_id=None, role=None, employee_id=None):
    temporary = secrets.token_urlsafe(18)
    expiry = int(time()) + 86400
    hashed = generate_password_hash(temporary)
    if user_id is None:
        user_id = db.execute("""INSERT INTO users(username,role,employee_id,password_hash,temporary_until)
                                VALUES (?,?,?,?,?)""", (username, role, employee_id, hashed, expiry)).lastrowid
        g.event_type = 'account_created'
    else:
        db.execute('UPDATE users SET password_hash=?,temporary_until=? WHERE id=?', (hashed, expiry, user_id))
        revoke(db, user_id)
        g.event_type = 'password_reset'
    g.target_user_id = user_id
    # Only this no-store response carries the temporary password. Never put it in flash/session.
    return render_template('accounts/issued.html', title='รหัสผ่านชั่วคราว',
                           username=username, temporary=temporary)


@bp.route('/users/new', methods=['GET', 'POST'])
@roles_required('admin')
def create():
    if request.method == 'GET':
        return form()
    username = request.form.get('username', '').strip()
    role = request.form.get('role')
    employee = request.form.get('employee_id', '')
    if not USERNAME.fullmatch(username):
        return form(error='กรุณาตรวจสอบรูปแบบชื่อผู้ใช้')
    if role not in ROLES or not positive_id(employee):
        return form(error='เลือกพนักงานและบทบาทให้ครบถ้วน')
    db = get_db()
    with db:
        begin_account_change(db)
        if db.execute('SELECT 1 FROM users WHERE username=? COLLATE NOCASE', (username,)).fetchone():
            return form(error='มีผู้ใช้ชื่อนี้แล้ว')
        if not any(row['id'] == int(employee) for row in available_employees(db)):
            return form(error='พนักงานไม่พร้อมใช้งานหรือมีบัญชีอยู่แล้ว')
        return issue_password(db, username, role=role, employee_id=int(employee))


@bp.route('/users/<int:user_id>/edit', methods=['GET', 'POST'])
@roles_required('admin')
def edit(user_id):
    if request.method == 'GET':
        return form(account(user_id))
    role = request.form.get('role')
    active = request.form.get('is_active')
    db = get_db()
    with db:
        begin_account_change(db)
        user = account(user_id)
        if role not in ROLES or active not in ('0', '1'):
            return form(user, 'เลือกบทบาทและสถานะให้ถูกต้อง')
        if user_id == g.actor_id and (role != 'admin' or active != '1'):
            abort(403)
        employee = user['employee_id']
        submitted = request.form.get('employee_id', '')
        if submitted and submitted != str(employee):
            if employee or not positive_id(submitted) or not any(
                    row['id'] == int(submitted) for row in available_employees(db)):
                return form(user, 'ไม่สามารถเปลี่ยนหรือเชื่อมพนักงานรายนี้ได้')
            employee = int(submitted)
        db.execute('UPDATE users SET role=?,is_active=?,employee_id=? WHERE id=?',
                   (role, int(active), employee, user_id))
        changed = (role, int(active), employee) != (user['role'], user['is_active'], user['employee_id'])
        if changed:
            revoke(db, user_id)
        g.target_user_id = user_id
        if int(active) != user['is_active']:
            g.event_type = 'account_enabled' if int(active) else 'account_disabled'
        elif role != user['role']:
            g.event_type = 'role_changed'
        else:
            g.event_type = 'account_updated'
    if changed and user_id == g.actor_id:
        session.clear()
        flash('เชื่อมบัญชีแล้ว กรุณาเข้าสู่ระบบอีกครั้ง', 'success')
        return redirect(url_for('auth.login'))
    flash('บันทึกบัญชีแล้ว', 'success')
    return redirect(url_for('accounts.users'))


@bp.post('/users/<int:user_id>/unlock')
@roles_required('admin')
def unlock(user_id):
    db = get_db()
    with db:
        begin_account_change(db)
        user = account(user_id)
        if user['state'] != 'locked':
            abort(409)
        db.execute('DELETE FROM login_failures WHERE user_id=?', (user_id,))
    g.event_type = 'admin_unlock'
    g.target_user_id = user_id
    flash('ปลดล็อกและล้างจำนวนครั้งที่ผิดแล้ว ข้อจำกัดของเครือข่ายยังมีผลตามเดิม', 'success')
    return redirect(url_for('accounts.users'))


@bp.post('/users/<int:user_id>/reset')
@roles_required('admin')
def reset(user_id):
    if user_id == g.actor_id:
        abort(403)
    if request.form.get('confirm') != 'yes':
        abort(400)
    db = get_db()
    with db:
        begin_account_change(db)
        user = account(user_id)
        if user['state'] in ('disabled', 'inactive'):
            abort(409)
        return issue_password(db, user['username'], user_id=user_id)


@bp.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    status = 200
    if request.method == 'POST':
        name = request.form.get('display_name', '').strip()
        if name and valid_text(name, 60):
            db = get_db()
            with db:
                begin_account_change(db)
                db.execute('UPDATE users SET display_name=? WHERE id=?', (name, g.actor_id))
            g.event_type = 'profile_updated'
            flash('บันทึกชื่อที่แสดงแล้ว', 'success')
            return redirect(url_for('accounts.profile'))
        flash('กรอกชื่อที่แสดง 1–60 ตัวอักษร', 'danger')
        g.event_type = 'validation_failed'
        status = 400
    return render_template('accounts/profile.html', title='โปรไฟล์ของฉัน', user=account(g.actor_id)), status


@bp.route('/profile/password', methods=['GET', 'POST'])
@login_required
def password():
    if request.method == 'GET':
        return render_template('accounts/password.html', title='เปลี่ยนรหัสผ่าน')
    current = request.form.get('current_password', '')
    new = request.form.get('new_password', '')
    db = get_db()
    stored = db.execute('SELECT password_hash FROM users WHERE id=?', (g.actor_id,)).fetchone()[0]
    if not 0 < len(current) <= 256 or not check_password_hash(stored, current):
        error = 'รหัสผ่านปัจจุบันไม่ถูกต้อง'
    elif not valid_password(new) or new == current:
        error = 'ใช้รหัสผ่านใหม่ 15–256 ตัวอักษร ห้ามใช้รหัสเดิมหรือรหัสสาธิต'
    elif new != request.form.get('confirm_password'):
        error = 'ยืนยันรหัสผ่านใหม่ไม่ตรงกัน'
    else:
        hashed = generate_password_hash(new)
        with db:
            begin_account_change(db)
            db.execute('UPDATE users SET password_hash=?,temporary_until=NULL WHERE id=?', (hashed, g.actor_id))
            revoke(db, g.actor_id)
        g.event_type = 'password_changed'
        session.clear()
        flash('เปลี่ยนรหัสผ่านแล้ว กรุณาเข้าสู่ระบบใหม่', 'success')
        return redirect(url_for('auth.login'))
    g.event_type = 'password_change_failed'
    flash(error, 'danger')
    return render_template('accounts/password.html', title='เปลี่ยนรหัสผ่าน'), 400
