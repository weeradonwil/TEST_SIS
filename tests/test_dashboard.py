import re
from datetime import datetime

import pytest

from app.dashboard import THAI_TIME, sales_series
from app.db import get_db


def login(client, role='admin'):
    page = client.get('/login').get_data(as_text=True)
    token = re.search(r'name="csrf_token" value="([^"]+)"', page)[1]
    result = client.post('/login', data={
        'username': role, 'password': f'Demo{role.title()}!2026', 'csrf_token': token})
    assert result.location == '/dashboard'


def test_metrics_and_panels(client, app):
    login(client)
    with app.app_context():
        db = get_db()
        with db:
            db.execute('UPDATE products SET quantity=11')
            db.execute('UPDATE products SET quantity=10 WHERE id=1')
            db.execute('UPDATE products SET quantity=0 WHERE id=2')
            db.execute("UPDATE quote_requests SET status='closed'")
            db.execute("UPDATE quote_requests SET status='reviewing' WHERE id=1")
            db.execute("UPDATE quote_requests SET status='new' WHERE id=2")
            db.execute("UPDATE orders SET status='cancelled'")
            db.execute("UPDATE orders SET status='completed',total=1234.55 WHERE id=1")
            db.execute("UPDATE orders SET status='pending' WHERE id=2")
            db.execute("UPDATE orders SET status='processing' WHERE id=3")
    metrics = client.get('/dashboard/metrics').json
    assert metrics['sales'] == 1234.55
    assert metrics['statuses'] == dict(pending=1, processing=1, completed=1, cancelled=metrics['orders']-3)
    assert metrics['pending_orders'] == 1 and metrics['pending_quotes'] == 2
    assert metrics['low_stock'] == 2
    assert [p['quantity'] for p in metrics['stock_alerts']] == [0, 10]
    assert metrics['activity'][0]['event_type'] == 'login_success'
    recent = metrics['recent'][0]
    html = client.get('/dashboard/metrics?period=30d&fragment=1').get_data(as_text=True)
    assert '฿1,234.55' in html and 'กิจกรรมล่าสุด' in html and recent['customer_name'] in html
    assert f'href="/orders/{recent["id"]}"' in html
    assert 'data-period="30d"' in html
    assert client.get('/dashboard?period=0d').status_code == 400
    assert client.get('/dashboard/metrics?period=2m').status_code == 400


def test_thai_sales_dates_and_gaps(app):
    with app.app_context():
        db = get_db()
        with db:
            db.execute('DELETE FROM orders')
            db.executemany("""INSERT INTO orders(order_no,customer_id,status,total,created_at)
                         VALUES (?,1,?,?,?)""", [
                ('old', 'completed', 125, '2025-12-31 16:59:59'),
                ('new', 'completed', 50, '2025-12-31 17:00:00'),
                ('extra', 'completed', 10.25, '2026-01-01 16:10:00'),
                ('skip', 'pending', 900, '2026-01-01 12:00:00'),
                ('future', 'completed', 300, '2026-01-05 00:00:00')])
        today = datetime(2026, 1, 3, tzinfo=THAI_TIME).date()
        daily = sales_series(db, '7d', today)
        assert [p['total'] for p in daily] == [0, 0, 0, 125, 60.25, 0, 0]
        for length in (6, 12):
            monthly = sales_series(db, f'{length}m', today)
            assert len(monthly) == length and monthly[-1]['date'] == '2026-01'
            assert [m['total'] for m in monthly[-2:]] == [125, 60.25]
            assert monthly[-1]['count'] == 2


@pytest.mark.parametrize('role', ['manager','staff'])
def test_activity_is_admin_only(client, role):
    assert client.get('/dashboard/metrics?fragment=1').status_code == 401
    login(client, role)
    assert 'activity' not in client.get('/dashboard/metrics').json
    for url in ('/dashboard', '/dashboard/metrics?fragment=1'):
        response = client.get(url)
        assert response.status_code == 200
        assert 'กิจกรรมล่าสุด' not in response.get_data(as_text=True)
        assert b'/activity' not in response.data


def test_empty_dashboard(client, app):
    with app.app_context():
        db = get_db()
        with db:
            db.execute('DELETE FROM orders')
            db.execute('DELETE FROM quote_requests')
            db.execute('UPDATE products SET quantity=20')
    login(client)
    result = client.get('/dashboard')
    assert result.status_code == 200
    assert 'ยังไม่มีคำสั่งซื้อสำเร็จ' in result.get_data(as_text=True)
    data = client.get('/dashboard/metrics?period=12m').json
    assert data['orders'] == data['sales'] == data['pending_quotes'] == data['low_stock'] == 0
    assert data['recent'] == [] and len(data['series']) == 12
