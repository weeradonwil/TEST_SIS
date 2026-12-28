"""Login policy regression tests against a fresh temporary database per test."""
import re
from time import time

import pytest

from app.db import get_db, init_db


@pytest.fixture
def clock(monkeypatch):
    now = [time()]
    monkeypatch.setattr('app.login_limits.time', lambda: now[0])
    return now


def attempt(client, username='staff', password='bad', ip='127.0.0.1'):
    env = {'REMOTE_ADDR': ip}
    page = client.get('/login', environ_overrides=env).get_data(as_text=True)
    csrf = re.search(r'name="csrf_token" value="([^"]+)"', page)[1]
    return client.post('/login', environ_overrides=env,
                       data={'username': username, 'password': password, 'csrf_token': csrf})


def wait_for(response, seconds):
    assert response.status_code == 429
    assert response.headers['Retry-After'] == str(seconds)
    assert f'data-seconds="{seconds}"' in response.get_data(as_text=True)


def test_fifth_failure_at_59_seconds_and_full_backoff(app, client, clock):
    for n in range(1, 22):
        if n == 5:
            clock[0] += 59
        result = attempt(client)
        delay = {5: 60, 10: 300, 15: 900, 20: 1800, 21: 1800}.get(n)
        if not delay:
            assert result.status_code == 401
            continue
        wait_for(result, delay)
        clock[0] += delay - 1
        wait_for(attempt(client, password='DemoStaff!2026', ip='192.0.2.2'), 1)
        clock[0] += 1
    assert attempt(client, password='DemoStaff!2026').status_code == 302
    with app.app_context():
        db = get_db()
        assert db.execute('SELECT COUNT(*) FROM login_failures').fetchone()[0] == 0
        logs = [r[0] for r in db.execute('SELECT event_type FROM activity_logs')]
        assert logs.count('account_locked') == logs.count('account_unlocked') == 5
        assert logs.count('login_blocked') == 5


def test_ip_includes_successes_sliding_window_and_cooldown(app, client, clock):
    for n in range(15):
        if n == 1:
            clock[0] += 58
        success = n % 2 == 0
        result = attempt(client, password='DemoStaff!2026' if success else 'invalid')
        assert result.status_code == (302 if success else 401)
    clock[0] += 2
    # First attempt has left the window, the other 14 still count.
    assert attempt(client, password='DemoStaff!2026').status_code == 302
    clock[0] += 1
    wait_for(attempt(client, 'manager', 'DemoManager!2026'), 60)
    clock[0] += 59
    wait_for(attempt(client, 'admin', 'DemoAdmin!2026'), 1)
    assert attempt(app.test_client(), 'manager', 'DemoManager!2026', '192.0.2.4').status_code == 302
    clock[0] += 1
    assert attempt(client, 'admin', 'DemoAdmin!2026').status_code == 302
    events = client.get('/api/v1/events').json['events']
    assert any(item['event_type'] == 'ip_rate_limited' for item in events)
    assert '127.0.0.1' not in str(events)


def test_admin_unlock_does_not_clear_ip_limit(app, client, clock):
    for _ in range(5):
        result = attempt(client)
    wait_for(result, 60)
    with app.app_context():
        init_db()
        uid = get_db().execute("SELECT id FROM users WHERE username='staff'").fetchone()[0]
    for _ in range(11):
        result = attempt(client)
    wait_for(result, 60)
    admin = app.test_client()
    assert attempt(admin, 'admin', 'DemoAdmin!2026', '192.0.2.1').status_code == 302
    assert 'staff' in admin.get('/users?status=locked').get_data(as_text=True)
    url = f'/users/{uid}/unlock'
    body = admin.get(f'/users/{uid}/edit').get_data(as_text=True)
    assert url in body
    assert admin.post(url).status_code == 400
    csrf = re.search(r'name="csrf_token" value="([^"]+)"', body)[1]
    assert admin.post(url, data={'csrf_token': csrf}).status_code == 302
    assert admin.post(url, data={'csrf_token': csrf}).status_code == 409
    wait_for(attempt(client, password='DemoStaff!2026'), 60)
    assert attempt(client, password='DemoStaff!2026', ip='192.0.2.3').status_code == 302
    events = admin.get('/api/v1/events').json['events']
    assert {'account_locked', 'admin_unlock'} <= {row['event_type'] for row in events}
    assert 'target_user_id' not in str(events) and 'DemoStaff' not in str(events)


@pytest.mark.parametrize('role', ['staff', 'manager'])
def test_unlock_requires_admin(client, role):
    assert client.post('/users/1/unlock').status_code == 302
    attempt(client, role, f'Demo{role.title()}!2026')
    assert client.post('/users/1/unlock').status_code == 403


def test_unavailable_user_has_same_public_response(client, app, clock):
    for _ in range(5):
        missing = attempt(client, 'not-a-real-user')
        known = attempt(client)
    wait_for(missing, 60)
    wait_for(known, 60)
    assert missing.data == known.data
    with app.app_context():
        rows = [dict(r) for r in get_db().execute('SELECT * FROM login_failures')]
        assert 'not-a-real-user' not in str(rows)


def test_success_resets_failures_and_password_change_clears_lock(app, client, clock):
    for _ in range(4):
        assert attempt(client).status_code == 401
    assert attempt(client, password='DemoStaff!2026').status_code == 302
    fresh = app.test_client()
    for _ in range(4):
        assert attempt(fresh).status_code == 401
    wait_for(attempt(fresh), 60)
    password = 'testing-reset-password-1234'
    result = app.test_cli_runner().invoke(args=['set-password', 'staff'], input=password+'\n'+password+'\n')
    assert result.exit_code == 0
    assert attempt(fresh, password=password).status_code == 302
