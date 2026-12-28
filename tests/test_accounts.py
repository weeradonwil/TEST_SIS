import re
import secrets

import pytest

from app import create_app
from app.db import get_db


def submit(client, url, **fields):
    page = client.get('/login').get_data(as_text=True)
    token = re.search(r'name="csrf_token" value="([^"]+)"', page)[1]
    return client.post(url, data=dict(csrf_token=token, **fields))


def login(client, username='admin', password='DemoAdmin!2026'):
    return submit(client, '/login', username=username, password=password)


def temporary(response):
    assert response.status_code == 200
    assert response.headers['Cache-Control'] == 'no-store'
    return re.search(r'id="temporaryPassword">([^<]+)', response.get_data(as_text=True))[1]


def test_employee_onboarding_and_first_login(app, client):
    login(client)
    assert client.get('/users/new').status_code == 200
    data = dict(username='sales.staff', employee_id='2', role='manager')
    password = temporary(submit(client, '/users/new', **data))
    assert submit(client, '/users/new', **dict(data, employee_id='3')).status_code == 400
    assert submit(client, '/users/new', **dict(data, username='other')).status_code == 400
    assert submit(client, '/users/new', **dict(data, role='owner')).status_code == 400
    result = client.get('/users?status=pending&role=manager&q=sales')
    assert b'sales.staff' in result.data and password.encode() not in result.data
    staff = app.test_client()
    assert login(staff, data['username'], password).location == '/profile/password'
    assert staff.get('/profile/password').status_code == 200
    assert staff.get('/dashboard').location == '/profile/password'
    assert staff.get('/api/v1/health').status_code == 403
    assert submit(staff, '/customers').status_code == 403
    new = secrets.token_urlsafe(24)
    change = dict(current_password=password, new_password=new, confirm_password=new)
    assert submit(staff, '/profile/password', **dict(change, confirm_password='oops')).status_code == 400
    assert submit(staff, '/profile/password', **change).location == '/login'
    assert staff.get('/profile').location == '/login'
    assert login(staff, data['username'], password).status_code == 401
    assert login(staff, data['username'], new).location == '/dashboard'
    assert staff.get('/api/v1/health').status_code == 200
    with app.app_context():
        db = get_db()
        row = db.execute('SELECT * FROM users WHERE username=?', (data['username'],)).fetchone()
        assert row['employee_id'] == 2 and row['temporary_until'] is None and row['last_login_at']
        logs = str([dict(r) for r in db.execute('SELECT * FROM activity_logs')])
        assert 'account_created' in logs and 'password_changed' in logs
        assert password not in logs and new not in logs
    events = client.get('/api/v1/events').get_data(as_text=True)
    assert password not in events and 'target_user_id' not in events and new not in events


@pytest.mark.parametrize('role', ['staff', 'manager'])
def test_account_permissions_and_navigation(client, role):
    assert client.get('/users/new').location == '/login'
    assert 'เข้าสู่ระบบพนักงาน' in client.get('/catalog').get_data(as_text=True)
    login(client, role, f'Demo{role.title()}!2026')
    for path in ['/users/new', '/users/1/edit', '/users/1/reset']:
        assert submit(client, path, role='admin', confirm='yes').status_code == 403
    assert 'กลับสู่ระบบ ERP' in client.get('/catalog').get_data(as_text=True)
    assert 'href="/catalog" target="_blank"' in client.get('/dashboard').get_data(as_text=True)
    assert submit(client, '/profile', display_name='ทีมขาย', role='admin').status_code == 302
    assert 'ทีมขาย' in client.get('/profile').get_data(as_text=True)
    assert 'ทีมขาย' in client.get('/dashboard').get_data(as_text=True)
    assert client.get('/users').status_code == 403
    assert client.post('/profile/password', data={}).status_code == 400


def test_admin_changes_revoke_access_and_protect_own_account(client, app):
    login(client)
    assert client.get('/users/1/edit').status_code == 200
    assert submit(client, '/users/1/edit', role='staff', is_active='1').status_code == 403
    assert submit(client, '/users/1/edit', role='admin', is_active='0').status_code == 403
    assert submit(client, '/users/1/reset', confirm='yes').status_code == 403
    other = app.test_client()
    assert login(other, 'staff', 'DemoStaff!2026').status_code == 302
    assert submit(client, '/users/3/edit', role='manager', is_active='1').status_code == 302
    assert other.get('/dashboard').location == '/login'
    login(other, 'staff', 'DemoStaff!2026')
    assert other.get('/employees').status_code == 200
    assert submit(client, '/users/3/edit', role='manager', is_active='0').status_code == 302
    assert other.get('/dashboard').location == '/login'
    assert login(other, 'staff', 'DemoStaff!2026').status_code == 401
    assert submit(client, '/users/3/edit', role='staff', is_active='1').status_code == 302
    assert login(other, 'staff', 'DemoStaff!2026').status_code == 302


def test_reset_and_expiry(client, app):
    login(client)
    staff = app.test_client()
    login(staff, 'staff', 'DemoStaff!2026')
    assert submit(client, '/users/3/reset').status_code == 400
    password = temporary(submit(client, '/users/3/reset', confirm='yes'))
    assert staff.get('/profile').location == '/login'
    assert login(staff, 'staff', 'DemoStaff!2026').status_code == 401
    assert login(staff, 'staff', password).location == '/profile/password'
    with app.app_context():
        db = get_db()
        with db:
            db.execute('UPDATE users SET temporary_until=0 WHERE id=3')
    assert staff.get('/profile/password').location == '/login'
    assert login(staff, 'staff', password).status_code == 401
    assert 'รหัสหมดอายุ' in client.get('/users?status=expired').get_data(as_text=True)


def test_employee_cannot_disable_admin(app, client):
    login(client)
    assert submit(client, '/users/1/edit', role='admin', is_active='1', employee_id='2').status_code == 302
    login(client)
    with app.app_context():
        row = dict(get_db().execute('SELECT * FROM employees WHERE id=2').fetchone())
    row['status'] = 'inactive'
    assert submit(client, '/employees/2/edit', **row).status_code == 400
    manager = app.test_client()
    login(manager, 'manager', 'DemoManager!2026')
    assert submit(manager, '/employees/2/edit', **row).status_code == 403
    assert client.get('/users').status_code == 200


def test_create_initial_admin(tmp_path):
    app = create_app(dict(TESTING=True, PRODUCTION=False, DATABASE=str(tmp_path/'fresh.db')))
    runner = app.test_cli_runner()
    assert runner.invoke(args=['init-db']).exit_code == 0
    password = secrets.token_urlsafe(24)
    args = ['create-admin', 'first.admin']
    result = runner.invoke(args=args, input=f'{password}\n{password}\n')
    assert result.exit_code == 0 and password not in result.output
    assert runner.invoke(args=['init-db']).exit_code == 0
    assert runner.invoke(args=['create-admin', 'next.admin'], input=f'{password}\n{password}\n').exit_code != 0
    client = app.test_client()
    assert login(client, 'first.admin', password).location == '/dashboard'
    assert client.get('/users').status_code == 200
