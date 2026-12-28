"""Read-only ERP dashboard. SQLite timestamps are UTC, business dates are Thai local time."""
from datetime import datetime, timedelta, timezone
from math import ceil, floor, log10

from flask import abort, g, request

from .db import get_db
from .validation import query_text

THAI_TIME = timezone(timedelta(hours=7))
MONTHS = 'ม.ค. ก.พ. มี.ค. เม.ย. พ.ค. มิ.ย. ก.ค. ส.ค. ก.ย. ต.ค. พ.ย. ธ.ค.'.split()
PERIODS = {'7d': '7 วัน', '30d': '30 วัน', '6m': '6 เดือน', '12m': '12 เดือน'}
STATES = {'pending': 'รอดำเนินการ', 'processing': 'กำลังดำเนินการ',
          'completed': 'สำเร็จ', 'cancelled': 'ยกเลิก'}
LOW_STOCK = 10
EVENTS = {
    'login_success': 'เข้าสู่ระบบ', 'logout': 'ออกจากระบบ', 'quote_created': 'ส่งคำขอใบเสนอราคา',
    'quote_status_updated': 'อัปเดตสถานะใบเสนอราคา', 'record_created': 'เพิ่มข้อมูล',
    'record_updated': 'แก้ไขข้อมูล', 'record_deleted': 'ลบข้อมูล', 'account_created': 'สร้างบัญชี',
    'account_enabled': 'เปิดใช้งานบัญชี', 'account_disabled': 'ปิดใช้งานบัญชี',
    'role_changed': 'เปลี่ยนบทบาท', 'profile_updated': 'แก้ไขโปรไฟล์',
    'password_reset': 'รีเซ็ตรหัสผ่าน', 'password_changed': 'เปลี่ยนรหัสผ่าน',
    'account_updated': 'ปรับปรุงบัญชี',
}


def sales_series(db, period, today):
    days = period.endswith('d')
    length = int(period[:-1])
    dates = []
    for offset in reversed(range(length)):
        if days:
            dates.append(today - timedelta(days=offset))
        else:
            year, month = divmod(today.year * 12 + today.month - 1 - offset, 12)
            dates.append(today.replace(year=year, month=month + 1, day=1))
    pattern = '%Y-%m-%d' if days else '%Y-%m'
    rows = db.execute("""
        SELECT strftime(?,created_at,'+7 hours') AS bucket, ROUND(SUM(total),2), COUNT(*)
        FROM orders WHERE status='completed' AND date(created_at,'+7 hours') BETWEEN ? AND ?
        GROUP BY bucket""", (pattern, dates[0].isoformat(), today.isoformat()))
    totals = {key: (value, count) for key, value, count in rows}
    series = []
    for date in dates:
        amount, count = totals.get(date.strftime(pattern), (0, 0))
        month = MONTHS[date.month - 1]
        label = f'{date.day} {month}' if days else f'{month} {date.year+543}'
        series.append(dict(date=date.strftime(pattern), label=label, total=amount, count=count,
                           tick=str(date.day) if days else month))
    return series


def dashboard_data():
    period = query_text('period', 4) if 'period' in request.args else '7d'
    if period not in PERIODS:
        abort(400)
    db = get_db()
    now = datetime.now(THAI_TIME)
    # Keep cards, charts and lists on the same snapshot during concurrent order updates.
    with db:
        db.execute('BEGIN')
        data = {key: db.execute('SELECT COUNT(*) FROM ' + key).fetchone()[0]
                for key in ('employees', 'products', 'customers', 'quote_requests')}
        states = dict.fromkeys(STATES, 0)
        for status, count, total in db.execute(
                'SELECT status, COUNT(*), ROUND(SUM(total),2) FROM orders GROUP BY status'):
            states[status] = count
            if status == 'completed':
                data['sales'] = total
        data.setdefault('sales', 0)
        data.update(orders=sum(states.values()), completed_orders=states['completed'],
                    pending_orders=states['pending'], statuses=states,
                    period=period, series=sales_series(db, period, now.date()),
                    updated=now.strftime('%H:%M:%S'), threshold=LOW_STOCK)
        data['recent'] = [dict(row) for row in db.execute("""
            SELECT o.id,o.order_no,o.status,o.total,o.created_at,c.name AS customer_name,
                   strftime('%d/%m/%Y',o.created_at,'+7 hours') AS local_date
            FROM orders o JOIN customers c ON c.id=o.customer_id
            ORDER BY o.created_at DESC, o.id DESC LIMIT 5""")]
        data['stock_alerts'] = [dict(row) for row in db.execute("""
            SELECT id,name,sku,quantity,COUNT(*) OVER() AS matches FROM products
            WHERE quantity<=? ORDER BY quantity, id LIMIT 5""", (LOW_STOCK,))]
        data['quote_alerts'] = [dict(row) for row in db.execute("""
            SELECT id,reference,company,status,COUNT(*) OVER() AS matches FROM quote_requests
            WHERE status IN ('new','reviewing') ORDER BY created_at,id LIMIT 5""")]
        data['low_stock'] = data['stock_alerts'][0]['matches'] if data['stock_alerts'] else 0
        data['pending_quotes'] = data['quote_alerts'][0]['matches'] if data['quote_alerts'] else 0
        if g.actor_role == 'admin':
            marks = ','.join('?' for _ in EVENTS)
            data['activity'] = [dict(row) for row in db.execute(f"""
                SELECT a.event_type, u.username, strftime('%d/%m %H:%M',a.timestamp,'+7 hours') AS local_time
                FROM activity_logs a LEFT JOIN users u ON a.actor_id=u.id
                WHERE a.source='northstar' AND a.status_code<400 AND a.event_type IN ({marks})
                ORDER BY a.id DESC LIMIT 3""", tuple(EVENTS))]
    return data


def chart_context(data):
    series = data['series']
    peak = max(point['total'] for point in series)
    unit = 10 ** floor(log10(peak / 4)) if peak else 1
    step = ceil(peak / (unit * 4)) * unit if peak else 1
    points = [((i + .5)*100, round(160 - 40*p['total']/step, 3)) for i, p in enumerate(series)]
    ticks = [f'{i*step:,.2f}'.rstrip('0').rstrip('.') for i in range(4, -1, -1)]
    return dict(d=data, periods=PERIODS, statuses=STATES, events=EVENTS, points=points, ticks=ticks,
                period_sales=sum(p['total'] for p in series), has_sales=any(p['count'] for p in series))
