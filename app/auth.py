import secrets
from time import time

from flask import Blueprint, current_app, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from .db import DEMO_PASSWORDS, get_db
from .permissions import ROLES, login_required, session_digest

bp = Blueprint('auth', __name__)
_DUMMY_HASH = generate_password_hash(secrets.token_urlsafe(32))


@bp.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'GET':
        return render_template('login.html')
    username = request.form.get('username', '').strip()
    password = request.form.get('password', '')
    db = get_db()
    user = db.execute(
        '''SELECT u.id, u.username, u.role, u.password_hash, u.temporary_until FROM users u
           LEFT JOIN employees e ON e.id=u.employee_id
           WHERE u.username=? AND u.is_active=1 AND (e.id IS NULL OR e.status='active')
             AND (u.temporary_until IS NULL OR u.temporary_until>unixepoch())''',
        (username,)).fetchone() if 0 < len(username) <= 120 else None
    valid = 0 < len(password) <= 256 and check_password_hash(
        user['password_hash'] if user else _DUMMY_HASH, password)
    restricted = current_app.config['PRODUCTION'] and (
        len(password) < 15 or password in DEMO_PASSWORDS.values())
    now = int(time())
    expires = now + int(current_app.permanent_session_lifetime.total_seconds())
    signed_in = False
    if valid and user and user['role'] in ROLES and not restricted:
        with db:
            # Recheck eligibility under the write lock after password verification.
            signed_in = db.execute("""UPDATE users SET last_login_at=CURRENT_TIMESTAMP
                WHERE id=? AND password_hash=? AND role=? AND is_active=1
                AND (temporary_until IS NULL OR temporary_until>unixepoch())
                AND (employee_id IS NULL OR employee_id IN (SELECT id FROM employees WHERE status='active'))""",
                (user['id'], user['password_hash'], user['role'])).rowcount
            if signed_in:
                db.execute('DELETE FROM login_sessions WHERE expires<=? OR digest=?', (now, session_digest()))
                session.clear()
                session.permanent = True
                session['sid'] = secrets.token_urlsafe(32)
                db.execute('INSERT INTO login_sessions(digest,user_id,expires) VALUES (?,?,?)',
                           (session_digest(), user['id'], expires))
    if not signed_in:
        g.event_type = 'login_failed'
        flash('ชื่อผู้ใช้หรือรหัสผ่านไม่ถูกต้อง', 'danger')
        return render_template('login.html'), 401
    session.update(user_id=user['id'], username=user['username'], role=user['role'])
    g.actor_id, g.actor_role = user['id'], user['role']
    g.event_type = 'login_success'
    if user['temporary_until'] is not None:
        return redirect(url_for('accounts.password'))
    flash('เข้าสู่ระบบสำเร็จ', 'success')
    return redirect(url_for('erp.dashboard'))


@bp.post('/logout')
@login_required
def logout():
    db = get_db()
    with db:
        db.execute('DELETE FROM login_sessions WHERE digest=?', (session_digest(),))
    session.clear()
    g.event_type = 'logout'
    flash('ออกจากระบบแล้ว', 'success')
    return redirect(url_for('auth.login'))
