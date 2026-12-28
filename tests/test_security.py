import re
import secrets

import pytest
from werkzeug.security import check_password_hash

from app import create_app
from app.db import get_db, init_db


def csrf(client):
    html = client.get('/login').get_data(as_text=True)
    return re.search(r'name="csrf_token" value="([^"]+)"', html)[1]


def sign_in(client, role='admin', password=None):
    return client.post('/login', data=dict(
        csrf_token=csrf(client), username=role,
        password=password or f'Demo{role.title()}!2026'))


def quote(client, **changes):
    data = dict(csrf_token=csrf(client), contact_name='Test Customer',
                email='buyer@example.test', product_id='1', quantity='2')
    return {**data, **changes}


@pytest.mark.parametrize('role', ['guest', 'staff', 'manager', 'admin'])
def test_access_matrix(role, client):
    guest = role == 'guest'
    manager = role in ('manager', 'admin')
    if not guest:
        assert sign_in(client, role).status_code == 302
    for page in ('/', '/catalog', '/catalog/1', '/request-quote'):
        assert client.get(page).status_code == 200
    for page in ('/products', '/customers', '/orders', '/orders/1', '/orders/2',
                 '/documents', '/dashboard', '/erp/quote-requests', '/erp/quote-requests/1',
                 '/customers/1/edit', '/products/1/edit', '/orders/1/edit'):
        assert client.get(page).status_code == (302 if guest else 200), page
    for page in ('/employees', '/employees/1/edit', '/employees/2/edit'):
        assert client.get(page).status_code == (302 if guest else 200 if manager else 403)
    for page in ('/users', '/activity'):
        assert client.get(page).status_code == (302 if guest else 200 if role == 'admin' else 403)
    for endpoint in ('events', 'health', 'summary'):
        allowed = role == 'admin' if endpoint == 'events' else manager
        response = client.get('/api/v1/' + endpoint)
        assert response.is_json
        assert response.status_code == (401 if guest else 200 if allowed else 403)
        assert client.post('/api/v1/' + endpoint).status_code == 405
    if not manager:
        for page in ('/employees', '/employees/1/edit', '/employees/999/edit',
                     '/erp/quote-requests', '/orders/1/delete', '/products/2/delete',
                     '/customers/1/delete', '/employees/1/delete'):
            result = client.post(page, data=dict(csrf_token=csrf(client), role='admin'))
            assert result.status_code == (302 if guest else 403)
    else:
        assert client.get('/employees/999/edit').status_code == 404


def test_revocation_and_role_refresh(client, app):
    assert sign_in(client).status_code == 302
    old_cookie = client.get_cookie('session')
    with app.app_context():
        db = get_db()
        db.execute("UPDATE users SET role='staff' WHERE username='admin'")
        db.commit()
    assert client.get('/api/v1/events').status_code == 403
    assert client.post('/logout', data={'csrf_token': csrf(client)}).status_code == 302
    assert client.get('/dashboard').status_code == 302
    client.set_cookie('session', old_cookie.value)
    assert client.get('/api/v1/health').status_code == 401


def test_login_rotation_and_expiry(client, app):
    old_token = csrf(client)
    assert sign_in(client).status_code == 302
    assert client.post('/logout', data={'csrf_token': old_token}).status_code == 400
    assert client.get('/dashboard').status_code == 200
    with app.app_context():
        db = get_db()
        db.execute('UPDATE login_sessions SET expires=0')
        db.commit()
    assert client.get('/dashboard/metrics').status_code == 401
    assert client.get('/orders/1').status_code == 302


def test_login_failures_and_throttle(client):
    responses = [sign_in(client, user, 'invalid') for user in ('admin', 'unknown')]
    assert all(r.status_code == 401 and 'ชื่อผู้ใช้หรือรหัสผ่านไม่ถูกต้อง'.encode() in r.data
               for r in responses)
    for _ in range(3):
        assert sign_in(client, password='invalid').status_code == 401
    limited = sign_in(client, password='invalid')
    assert limited.status_code == 429 and int(limited.headers['Retry-After']) == 60
    assert sign_in(client).status_code == 429
    assert client.get('/dashboard').status_code == 302


def test_production_settings(tmp_path):
    settings = dict(TESTING=True, PRODUCTION=True, DATABASE=str(tmp_path/'prod.sqlite3'),
                    TRUSTED_HOSTS=['northstar.example'], SECRET_KEY='')
    with pytest.raises(RuntimeError):
        create_app(settings)
    settings.update(SECRET_KEY=secrets.token_hex(32), DEBUG=True)
    app = create_app(settings)
    assert not app.debug
    with app.app_context():
        init_db()
    c = app.test_client()
    assert c.get('/login', base_url='https://untrusted.example').status_code == 400
    headers = c.get('/login', base_url='https://northstar.example').headers
    assert all(flag in headers['Set-Cookie'] for flag in ('HttpOnly', 'SameSite=Lax', 'Secure'))
    assert "frame-ancestors 'none'" in headers['Content-Security-Policy']
    assert headers['X-Content-Type-Options'] == 'nosniff'
    assert headers['Cache-Control'] == 'no-store'
    assert 'Strict-Transport-Security' in headers and 'Access-Control-Allow-Origin' not in headers
    assert app.test_cli_runner().invoke(args=['seed-db']).exit_code != 0


def test_input_limits_and_escaping(client):
    assert client.post('/request-quote').status_code == 400
    assert client.post('/login', data={'username': 'a'*66000}).status_code == 413
    assert client.get('/catalog/'+'9'*22).status_code == 404
    assert client.get('/catalog?q=a&q=b').status_code == 400
    assert client.get('/catalog', query_string={'category': 'x'*81}).status_code == 400
    html = client.get('/catalog', query_string={'q': "<b>O'Reilly</b>"}).get_data(as_text=True)
    assert '&lt;b&gt;O' in html and '<b>O' not in html and 'product-card' not in html
    assert sign_in(client).status_code == 302
    assert client.get('/orders?page=0').status_code == 400
    assert client.get('/api/v1/events?unknown=1').status_code == 400
    product = dict(csrf_token=csrf(client), name='Demo', sku='TEMP', category='IT', quantity='2', price='10')
    for field, value in [('price', 'NaN'), ('price', 'Infinity'), ('price', '1.234'),
                         ('quantity', '9'*22), ('quantity', '²'), ('sku', 'A\nB')]:
        assert client.post('/products', data={**product, field: value}).status_code == 400
    assert client.post('/products', data=product).status_code == 302
    assert client.post('/products', data=product).status_code == 409


def test_quote_integrity_and_duplicate(client, app):
    data = quote(client, product_id=['1','2'], quantity=['1','2'], price='0', role='admin', status='closed')
    first = client.post('/request-quote', data=data)
    assert first.status_code == 302
    assert client.post('/request-quote', data=data).location == first.location
    with app.app_context():
        db = get_db()
        rows = db.execute('SELECT id,status FROM quote_requests WHERE email=?', (data['email'],)).fetchall()
        assert len(rows) == 1 and rows[0]['status'] == 'new'
        items = db.execute('''SELECT i.unit_price,p.price FROM quote_request_items i
                              JOIN products p ON p.id=i.product_id WHERE quote_request_id=?''',
                           (rows[0]['id'],)).fetchall()
        assert len(items) == 2 and all(i[0] == i[1] > 0 for i in items)
        db.execute('UPDATE products SET quantity=0 WHERE id=1')
        db.commit()
    assert client.get('/catalog/1').status_code == 404
    for value in ('1', '9'*21, '0'):
        assert client.post('/request-quote', data=quote(client, product_id=value)).status_code == 400
    assert client.post('/request-quote', data=quote(client, product_id=['2','2'], quantity=['1','1'])).status_code == 400


def test_atomic_failure(client, app, caplog):
    data = quote(client, product_id=['1','2'], quantity=['1','1'])
    with app.app_context():
        db = get_db()
        db.execute("""CREATE TRIGGER test_failure BEFORE INSERT ON quote_request_items
                      WHEN NEW.product_id=2 BEGIN SELECT RAISE(ABORT, 'private-diagnostic'); END""")
    response = client.post('/request-quote', data=data)
    assert response.status_code == 500
    assert b'private-diagnostic' not in response.data and 'private-diagnostic' not in caplog.text
    assert b'Traceback' not in response.data
    with app.app_context():
        db = get_db()
        assert db.execute('SELECT COUNT(*) FROM quote_requests').fetchone()[0] == 3
        assert db.execute('SELECT COUNT(*) FROM quote_request_items').fetchone()[0] == 6
        assert db.execute('SELECT COUNT(*) FROM quote_submissions').fetchone()[0] == 0
        assert db.execute('SELECT event_type FROM activity_logs ORDER BY id DESC').fetchone()[0] == 'server_error'


def test_audit_redaction(client, app):
    sign_in(client, password='secret-input')
    sign_in(client)
    with client.session_transaction() as s:
        sid = s['sid']
    client.get('/not-a-route%0Aprivate-query?secret-input=1')
    client.get('/products?private-query=1')
    with app.app_context():
        db = get_db()
        password_hash = db.execute("SELECT password_hash FROM users WHERE username='admin'").fetchone()[0]
        assert check_password_hash(password_hash, 'DemoAdmin!2026')
        db.execute("""INSERT INTO activity_logs(event_id,timestamp,source,interaction_id,method,endpoint,event_type,status_code)
                      VALUES ('old',CURRENT_TIMESTAMP,'127.0.0.1','legacy-token','GET','/private','request',200)""")
        db.commit()
        records = [dict(r) for r in db.execute("SELECT * FROM activity_logs WHERE source='northstar'")]
    response = client.get('/api/v1/events')
    assert response.status_code == 200
    assert {'login_success', 'login_failed'} <= {r['event_type'] for r in response.json['events']}
    assert len({r['interaction_id'] for r in records}) == len(records)
    assert all('\n' not in r['endpoint'] for r in records)
    for text in ('private-query','secret-input','DemoAdmin!2026',sid,password_hash,'test-secret','legacy-token'):
        assert text not in str(records) and text not in response.get_data(as_text=True)


def test_logging_failure(client, app, caplog):
    assert sign_in(client).status_code == 302
    with app.app_context():
        get_db().execute('DROP TABLE activity_logs')
    assert client.get('/catalog').status_code == 200
    response = client.get('/api/v1/summary')
    assert response.status_code == 500 and response.is_json
    assert b'activity_logs' not in response.data and 'audit_write_failed' in caplog.text


def test_production_password_change_and_migration(app):
    prod = create_app(dict(TESTING=True, PRODUCTION=True, DATABASE=app.config['DATABASE'],
                           TRUSTED_HOSTS=['localhost'], SECRET_KEY=secrets.token_hex(32)))
    runner = prod.test_cli_runner()
    assert runner.invoke(args=['init-db']).exit_code == 0
    client = prod.test_client()
    assert sign_in(client, 'manager').status_code == 401
    password = secrets.token_urlsafe(24)
    result = runner.invoke(args=['set-password', 'manager'], input=f'{password}\n{password}\n')
    assert result.exit_code == 0 and password not in result.output
    assert sign_in(client, 'manager', password).status_code == 302
    assert client.get('/employees').status_code == 200
    replacement = secrets.token_urlsafe(24)
    assert runner.invoke(args=['set-password', 'manager'],
                         input=f'{replacement}\n{replacement}\n').exit_code == 0
    assert client.get('/api/v1/health').status_code == 401


def test_quote_limit_and_public_privacy(client):
    data = quote(client)
    for _ in range(10):
        response = client.post('/request-quote', data=data)
        assert response.status_code == 302
    assert client.post('/request-quote', data=data).status_code == 429
    assert client.application.test_client().get(response.location).status_code == 404
    for path in ('/', '/catalog', '/catalog/1', response.location):
        page = client.get(path)
        assert page.status_code == 200
        html = page.get_data(as_text=True)
        for private in ('buyer@example.test', 'Test Customer', 'SO-DEMO-', 'staff@example.test'):
            assert private not in html


def test_order_lines_and_invalid_status(client, app):
    assert sign_in(client, 'manager').status_code == 302
    token = csrf(client)
    assert client.post('/erp/quote-requests', data=dict(
        csrf_token=token, request_id=1, status='unknown')).status_code == 400
    with app.app_context():
        order = dict(get_db().execute('SELECT * FROM orders WHERE id=1').fetchone())
    assert client.post('/orders/1/edit', data={**order, 'total': '0', 'csrf_token': token}).status_code == 302
    with app.app_context():
        db = get_db()
        total = db.execute('SELECT total FROM orders WHERE id=1').fetchone()[0]
        assert total == db.execute('SELECT SUM(unit_price*quantity) FROM order_items WHERE order_id=1').fetchone()[0] > 0
        assert db.execute('PRAGMA foreign_key_check').fetchall() == []


def test_default_deny_and_event_types(client, app):
    app.add_url_rule('/private-test', 'private_test', lambda: 'private')
    sign_in(client, 'staff')
    assert client.get('/private-test').status_code == 403
    assert client.post('/customers', data=dict(csrf_token=csrf(client), name='Test', phone='020000000',
                                               company='Demo', email='test@example.test')).status_code == 302
    assert client.post('/logout', data={'csrf_token': csrf(client)}).status_code == 302
    with app.app_context():
        rows = get_db().execute("SELECT event_type,actor_role FROM activity_logs").fetchall()
        assert {'permission_denied', 'record_created', 'logout'} <= {r[0] for r in rows if r[1] == 'staff'}


def test_employee_permissions_and_disabled_account(client, app):
    staff = app.test_client()
    assert sign_in(staff, 'staff').status_code == 302
    assert sign_in(client, 'manager').status_code == 302
    with app.app_context():
        row = get_db().execute("SELECT * FROM employees WHERE email='staff@example.test'").fetchone()
    url = f"/employees/{row['id']}/edit"
    data = {**dict(row), 'status': 'inactive'}
    assert staff.post(url, data={**data, 'csrf_token': csrf(staff)}).status_code == 403
    assert client.post(url, data={**data, 'csrf_token': csrf(client)}).status_code == 302
    assert client.post(f"/employees/{row['id']}/delete", data={'csrf_token': csrf(client)}).status_code == 409
    with app.app_context():
        assert get_db().execute('''SELECT COUNT(*) FROM login_sessions s JOIN users u
                                   ON s.user_id=u.id WHERE u.employee_id=?''', (row['id'],)).fetchone()[0] == 0
    assert staff.get('/dashboard').status_code == 302
    assert sign_in(staff, 'staff').status_code == 401


def test_invalid_and_expired_csrf(client, app):
    token = csrf(client)
    assert client.post('/login', data={'csrf_token': 'invalid'}).status_code == 400
    app.config['WTF_CSRF_TIME_LIMIT'] = -1
    assert client.post('/login', data={'csrf_token': token}).status_code == 400
    with app.app_context():
        assert get_db().execute("SELECT count(*) FROM activity_logs WHERE event_type='csrf_rejected'").fetchone()[0] == 2
