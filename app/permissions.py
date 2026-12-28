from hashlib import sha256
from time import time

from flask import abort, current_app, g, redirect, request, session, url_for

from .db import get_db

ROLES = ('admin', 'manager', 'staff')
PUBLIC = {'static', 'auth.login', 'storefront.home', 'storefront.catalog',
          'storefront.product_detail', 'storefront.request_quote', 'storefront.quote_success'}


def roles_required(*roles):
    def decorate(view):
        view.allowed_roles = roles
        return view
    return decorate


login_required = roles_required(*ROLES)


def session_digest():
    mode = 'production' if current_app.config['PRODUCTION'] else 'development'
    return sha256(f"{mode}:{session.get('sid', '')}".encode()).hexdigest()


def authorize():
    if not request.endpoint or request.endpoint == 'static':
        return
    if 'user_id' in session:
        user = get_db().execute(
            '''SELECT u.id, u.username, u.role FROM login_sessions s
               JOIN users u ON u.id=s.user_id LEFT JOIN employees e ON e.id=u.employee_id
               WHERE s.digest=? AND u.id=? AND s.expires>? AND (e.id IS NULL OR e.status='active')''',
            (session_digest(), session['user_id'], int(time()))).fetchone()
        if not user or user['role'] not in ROLES:
            session.clear()
        else:
            if session.get('username') != user['username'] or session.get('role') != user['role']:
                session.update(username=user['username'], role=user['role'])
            g.actor_id, g.actor_role = user['id'], user['role']
    if request.endpoint in PUBLIC:
        return
    view = current_app.view_functions[request.endpoint]
    if not session.get('user_id'):
        g.event_type = 'authentication_required'
        if request.blueprint == 'monitoring' or request.endpoint == 'erp.dashboard_metrics':
            abort(401)
        return redirect(url_for('auth.login'))
    if session['role'] not in getattr(view, 'allowed_roles', ()):
        abort(403)
    section = request.view_args.get('section')
    if section == 'employees' and session['role'] not in ('admin', 'manager'):
        abort(403)
    if section in ('users', 'activity') and session['role'] != 'admin':
        abort(403)
    if request.endpoint == 'erp.quote_requests' and request.method == 'POST' and session['role'] == 'staff':
        abort(403)
