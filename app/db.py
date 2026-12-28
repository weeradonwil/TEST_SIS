import os
import re
import sqlite3
import click
from flask import current_app, g
from werkzeug.security import generate_password_hash

# Public, local-only fixtures documented in README.
DEMO_PASSWORDS = {'admin': 'DemoAdmin!2026', 'manager': 'DemoManager!2026', 'staff': 'DemoStaff!2026'}
USERNAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{2,63}')


def valid_password(password):
    return 15 <= len(password) <= 256 and bool(password.strip()) and password not in DEMO_PASSWORDS.values()

SCHEMA = '''
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('staff','manager','admin')), employee_id INTEGER REFERENCES employees(id) ON DELETE SET NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS employees(id INTEGER PRIMARY KEY, name TEXT NOT NULL, department TEXT NOT NULL, title TEXT NOT NULL, email TEXT UNIQUE NOT NULL, status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','inactive')), created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY, sku TEXT UNIQUE NOT NULL, name TEXT NOT NULL, category TEXT NOT NULL, quantity INTEGER NOT NULL CHECK(quantity>=0), price REAL NOT NULL CHECK(price>=0), created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS customers(id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL, phone TEXT NOT NULL DEFAULT '', company TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY, order_no TEXT UNIQUE NOT NULL, customer_id INTEGER NOT NULL REFERENCES customers(id), status TEXT NOT NULL CHECK(status IN ('pending','processing','completed','cancelled')), total REAL NOT NULL DEFAULT 0 CHECK(total>=0), created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS order_items(id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE, product_id INTEGER NOT NULL REFERENCES products(id), quantity INTEGER NOT NULL CHECK(quantity>0), unit_price REAL NOT NULL CHECK(unit_price>=0));
CREATE TABLE IF NOT EXISTS documents(id INTEGER PRIMARY KEY, title TEXT NOT NULL, document_type TEXT NOT NULL, status TEXT NOT NULL, reference TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS activity_logs(id INTEGER PRIMARY KEY, event_id TEXT UNIQUE NOT NULL, timestamp TEXT NOT NULL, source TEXT NOT NULL, interaction_id TEXT, method TEXT NOT NULL, endpoint TEXT NOT NULL, event_type TEXT NOT NULL, status_code INTEGER NOT NULL, actor_id INTEGER REFERENCES users(id) ON DELETE SET NULL, actor_role TEXT, details TEXT);
CREATE TABLE IF NOT EXISTS quote_requests(id INTEGER PRIMARY KEY, reference TEXT UNIQUE NOT NULL, company TEXT NOT NULL DEFAULT '', contact_name TEXT NOT NULL, email TEXT NOT NULL, phone TEXT NOT NULL DEFAULT '', message TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'new' CHECK(status IN ('new','reviewing','quoted','closed')), created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS quote_request_items(id INTEGER PRIMARY KEY, quote_request_id INTEGER NOT NULL REFERENCES quote_requests(id) ON DELETE CASCADE, product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE RESTRICT, sku_snapshot TEXT NOT NULL, product_name_snapshot TEXT NOT NULL, quantity INTEGER NOT NULL CHECK(quantity BETWEEN 1 AND 9999), unit_price REAL NOT NULL CHECK(unit_price>=0), created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE(quote_request_id,product_id));
CREATE INDEX IF NOT EXISTS idx_quote_requests_status_created ON quote_requests(status,created_at DESC);
CREATE INDEX IF NOT EXISTS idx_quote_items_request ON quote_request_items(quote_request_id);
CREATE TABLE IF NOT EXISTS login_sessions(
    digest TEXT PRIMARY KEY NOT NULL,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_session_expires ON login_sessions(expires);
CREATE TABLE IF NOT EXISTS request_limits(
    bucket TEXT PRIMARY KEY NOT NULL, hits INTEGER NOT NULL, expires INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_limit_expires ON request_limits(expires);
CREATE TABLE IF NOT EXISTS login_ip_attempts(
    id INTEGER PRIMARY KEY, bucket TEXT NOT NULL, attempted_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_login_ip_time ON login_ip_attempts(attempted_at);
CREATE INDEX IF NOT EXISTS idx_login_ip_bucket ON login_ip_attempts(bucket);
CREATE TABLE IF NOT EXISTS login_failures(
    subject TEXT PRIMARY KEY NOT NULL,
    user_id INTEGER UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    failures INTEGER NOT NULL CHECK(failures > 0),
    locked_until REAL NOT NULL DEFAULT 0,
    updated_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_unknown_logins ON login_failures(updated_at) WHERE user_id IS NULL;
CREATE TRIGGER IF NOT EXISTS clear_failures_on_password_change
AFTER UPDATE OF password_hash ON users
WHEN OLD.password_hash != NEW.password_hash
BEGIN
    DELETE FROM login_failures WHERE user_id=NEW.id;
END;
CREATE TABLE IF NOT EXISTS quote_submissions(
    fingerprint TEXT PRIMARY KEY NOT NULL,
    quote_id INTEGER NOT NULL REFERENCES quote_requests(id) ON DELETE CASCADE,
    expires INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_submission_expires ON quote_submissions(expires);
'''

def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(current_app.config['DATABASE'])
        g.db.row_factory = sqlite3.Row
        g.db.execute('PRAGMA foreign_keys=ON')
    return g.db

def close_db(error=None):
    db = g.pop('db', None)
    if db is not None:
        db.close()

def init_db():
    db = get_db()
    db.executescript(SCHEMA)
    # Apply the same additive migration to new and existing databases.
    columns = {
        'is_active': 'INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1))',
        'display_name': "TEXT NOT NULL DEFAULT ''",
        'last_login_at': 'TEXT',
        'temporary_until': 'INTEGER',  # NULL for a permanent password, otherwise Unix expiry.
    }
    with db:
        db.execute('BEGIN IMMEDIATE')
        existing = {row['name'] for row in db.execute('PRAGMA table_info(users)')}
        for name, definition in columns.items():
            if name not in existing:
                db.execute(f'ALTER TABLE users ADD COLUMN {name} {definition}')

def init_app(app):
    app.teardown_appcontext(close_db)
    @app.cli.command('init-db')
    def init_db_command():
        init_db()
        click.echo('Database initialized.')
    @app.cli.command('seed-db')
    def seed_db_command():
        if app.config['PRODUCTION']:
            raise click.ClickException('Demo data is disabled in production.')
        added = seed_db()
        click.echo(f'Sample data checked; {added} additional records added.')
    @app.cli.command('reset-db')
    def reset_db_command():
        if app.config['PRODUCTION']:
            raise click.ClickException('Reset is disabled in production.')
        path = app.config['DATABASE']
        if os.path.exists(path):
            os.remove(path)
        init_db()
        seed_db()
        click.echo('Database reset and sample data seeded.')

    @app.cli.command('create-admin')
    @click.argument('username')
    @click.password_option()
    def create_admin(username, password):
        """Create the initial administrator on a fresh installation."""
        if not USERNAME.fullmatch(username) or not valid_password(password):
            raise click.ClickException('Invalid username or password. See README.')
        db = get_db()
        with db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute("SELECT 1 FROM users WHERE role='admin' OR username=? COLLATE NOCASE",
                          (username,)).fetchone():
                raise click.ClickException('Administrator or username already exists.')
            db.execute("INSERT INTO users(username,password_hash,role) VALUES (?,?,'admin')",
                       (username, generate_password_hash(password)))
        click.echo('Initial administrator created.')

    @app.cli.command('set-password')
    @click.argument('username')
    @click.password_option()
    def set_password(username, password):
        if not valid_password(password):
            raise click.ClickException('Use a non-demo password of 15 to 256 characters.')
        db = get_db()
        with db:
            result = db.execute('UPDATE users SET password_hash=?, temporary_until=NULL WHERE username=?',
                                (generate_password_hash(password), username))
            if not result.rowcount:
                raise click.ClickException('Unknown account.')
            db.execute('DELETE FROM login_sessions WHERE user_id IN (SELECT id FROM users WHERE username=?)',
                       (username,))
        click.echo('Password changed and sessions revoked.')

def seed_db():
    """Add stable, synthetic demo records once; safe to run more than once."""
    if current_app.config['PRODUCTION']:
        raise RuntimeError('Demo data is disabled in production.')
    db = get_db()
    init_db()
    added = 0

    # Core demo accounts and starter records for a brand-new database.
    if db.execute('SELECT COUNT(*) FROM users').fetchone()[0] == 0:
        db.execute('INSERT INTO employees(name,department,title,email) VALUES (?,?,?,?)',
                   ('อรทัย ใจดี', 'ปฏิบัติการ', 'เจ้าหน้าที่', 'staff@example.test'))
        employee_id = db.execute('SELECT id FROM employees WHERE email=?', ('staff@example.test',)).fetchone()[0]
        db.executemany('INSERT INTO users(username,password_hash,role,employee_id) VALUES (?,?,?,?)', [
            (role, generate_password_hash(password), role, employee_id if role == 'staff' else None)
            for role, password in DEMO_PASSWORDS.items()
        ])
        db.executemany('INSERT INTO products(sku,name,category,quantity,price) VALUES (?,?,?,?,?)', [
            ('NS-100','เก้าอี้สำนักงาน','เฟอร์นิเจอร์',24,2500),
            ('NS-200','จอภาพ 24 นิ้ว','อุปกรณ์ไอที',12,4800),
            ('NS-300','สมุดบันทึก','เครื่องเขียน',80,65),
        ])
        db.executemany('INSERT INTO customers(name,email,phone,company) VALUES (?,?,?,?)', [
            ('บริษัท เมฆเหนือ จำกัด','contact@mekhnuea.example','02-000-1000','เมฆเหนือ'),
            ('หจก. แสงตะวัน','hello@saengtawan.example','02-000-2000','แสงตะวัน'),
        ])
        customer_id = db.execute('SELECT id FROM customers WHERE email=?', ('contact@mekhnuea.example',)).fetchone()[0]
        db.execute('INSERT INTO orders(order_no,customer_id,status,total) VALUES (?,?,?,?)',
                   ('SO-2026-001', customer_id, 'processing', 7300))
        order_id = db.execute('SELECT id FROM orders WHERE order_no=?', ('SO-2026-001',)).fetchone()[0]
        db.executemany('INSERT INTO order_items(order_id,product_id,quantity,unit_price) VALUES (?,?,?,?)', [
            (order_id, 1, 1, 2500), (order_id, 2, 1, 4800),
        ])
        db.executemany('INSERT INTO documents(title,document_type,status,reference) VALUES (?,?,?,?)', [
            ('ใบเสนอราคา Q-001','ใบเสนอราคา','รอตรวจสอบ','Q-001'),
            ('ใบส่งสินค้า D-004','ใบส่งสินค้า','อนุมัติแล้ว','D-004'),
        ])

    # 8 employees, 14 products, 12 customers, and 16 orders = 50 added rows.
    employees = [
        ('กิตติพงศ์ พูนผล','ฝ่ายขาย','เจ้าหน้าที่ฝ่ายขาย','sales01'),
        ('วริศรา แสงทอง','การเงิน','นักบัญชี','finance01'),
        ('ธนกร ศรีวิชัย','ปฏิบัติการ','หัวหน้าคลังสินค้า','ops01'),
        ('ปวีณา วัฒนกิจ','ทรัพยากรบุคคล','เจ้าหน้าที่บุคคล','hr01'),
        ('ณัฐพล ภูมิรักษ์','เทคโนโลยีสารสนเทศ','ผู้ดูแลระบบ','it01'),
        ('ชลธิชา ตั้งใจ','บริการลูกค้า','เจ้าหน้าที่บริการลูกค้า','support01'),
        ('ภาคิน รุ่งเรือง','จัดซื้อ','เจ้าหน้าที่จัดซื้อ','purchase01'),
        ('มณีรัตน์ บุญมี','ฝ่ายขาย','ผู้จัดการฝ่ายขาย','sales02'),
    ]
    for name, department, title, code in employees:
        cur = db.execute('INSERT OR IGNORE INTO employees(name,department,title,email) VALUES (?,?,?,?)',
                         (name, department, title, f'{code}@northstar.example'))
        added += cur.rowcount

    products = [
        ('NS-401','โน้ตบุ๊กทำงาน 14 นิ้ว','อุปกรณ์ไอที',18,22900),
        ('NS-402','คีย์บอร์ดไร้สาย','อุปกรณ์ไอที',42,890),
        ('NS-403','เมาส์ไร้สาย','อุปกรณ์ไอที',55,590),
        ('NS-404','ชุดหูฟังประชุม','อุปกรณ์ไอที',21,1490),
        ('NS-405','เครื่องพิมพ์เลเซอร์','อุปกรณ์สำนักงาน',7,6850),
        ('NS-406','กระดาษ A4 80 แกรม','เครื่องเขียน',120,125),
        ('NS-407','แฟ้มเอกสารสันกว้าง','เครื่องเขียน',64,48),
        ('NS-408','โต๊ะทำงานปรับระดับ','เฟอร์นิเจอร์',9,11900),
        ('NS-409','เก้าอี้ประชุม','เฟอร์นิเจอร์',16,1850),
        ('NS-410','ตู้เก็บเอกสาร 4 ชั้น','เฟอร์นิเจอร์',5,4250),
        ('NS-411','โปรเจกเตอร์ห้องประชุม','อุปกรณ์ไอที',4,15900),
        ('NS-412','สาย HDMI 2 เมตร','อุปกรณ์ไอที',33,220),
        ('NS-413','ปลั๊กพ่วง 4 ช่อง','อุปกรณ์สำนักงาน',28,390),
        ('NS-414','ป้ายชื่อพนักงาน','เครื่องเขียน',90,35),
    ]
    for product in products:
        cur = db.execute('INSERT OR IGNORE INTO products(sku,name,category,quantity,price) VALUES (?,?,?,?,?)', product)
        added += cur.rowcount

    customers = [
        ('บริษัท สายลมดิจิทัล จำกัด','procurement@sailom.example','02-000-3101','สายลมดิจิทัล'),
        ('บริษัท บ้านริมน้ำ จำกัด','office@baanrimnam.example','02-000-3102','บ้านริมน้ำ'),
        ('หจก. โกลเด้นลีฟ','purchasing@goldenleaf.example','02-000-3103','โกลเด้นลีฟ'),
        ('บริษัท นภาเทค จำกัด','contact@napatech.example','02-000-3104','นภาเทค'),
        ('บริษัท สยามเวิร์คสเปซ จำกัด','admin@siamworkspace.example','02-000-3105','สยามเวิร์คสเปซ'),
        ('หจก. เมืองใหม่ซัพพลาย','sales@muangmai.example','02-000-3106','เมืองใหม่ซัพพลาย'),
        ('บริษัท พอดีคอนซัลท์ จำกัด','hello@podeeconsult.example','02-000-3107','พอดีคอนซัลท์'),
        ('บริษัท ลานนาโซลูชัน จำกัด','team@lannasolution.example','02-000-3108','ลานนาโซลูชัน'),
        ('บริษัท บลูริเวอร์สตูดิโอ จำกัด','studio@blueriver.example','02-000-3109','บลูริเวอร์สตูดิโอ'),
        ('หจก. พร้อมพงษ์เทรดดิ้ง','buy@prompong.example','02-000-3110','พร้อมพงษ์เทรดดิ้ง'),
        ('บริษัท เวิร์คเดย์พลัส จำกัด','info@workdayplus.example','02-000-3111','เวิร์คเดย์พลัส'),
        ('บริษัท เมโทรกรีน จำกัด','office@metrogreen.example','02-000-3112','เมโทรกรีน'),
    ]
    for name, email, phone, company in customers:
        exists = db.execute('SELECT 1 FROM customers WHERE email=?', (email,)).fetchone()
        if not exists:
            db.execute('INSERT INTO customers(name,email,phone,company) VALUES (?,?,?,?)', (name,email,phone,company))
            added += 1

    customer_ids = [row['id'] for row in db.execute("SELECT id FROM customers WHERE email LIKE '%@%.example' ORDER BY id").fetchall()]
    product_rows = db.execute('SELECT id,sku,price FROM products ORDER BY id').fetchall()
    product_by_sku = {row['sku']: row for row in product_rows}
    statuses = ['completed','processing','pending','completed','cancelled','completed','processing','pending']
    for index in range(1,17):
        order_no = f'SO-DEMO-2026-{index:03d}'
        exists = db.execute('SELECT id FROM orders WHERE order_no=?', (order_no,)).fetchone()
        if exists:
            continue
        customer_id = customer_ids[(index * 3) % len(customer_ids)]
        first = product_rows[(index * 2) % len(product_rows)]
        second = product_by_sku.get(f'NS-{401 + (index % 14):03d}', first)
        qty1, qty2 = 1 + index % 3, 1 + index % 2
        total = round(first['price'] * qty1 + second['price'] * qty2, 2)
        cur = db.execute('INSERT INTO orders(order_no,customer_id,status,total) VALUES (?,?,?,?)',
                         (order_no, customer_id, statuses[(index-1) % len(statuses)], total))
        order_id = cur.lastrowid
        db.execute('INSERT INTO order_items(order_id,product_id,quantity,unit_price) VALUES (?,?,?,?)',
                   (order_id, first['id'], qty1, first['price']))
        db.execute('INSERT INTO order_items(order_id,product_id,quantity,unit_price) VALUES (?,?,?,?)',
                   (order_id, second['id'], qty2, second['price']))
        added += 1

    demo_quotes = [
        ('QT-DEMO-2026-001','บริษัท สายลมดิจิทัล จำกัด','วรินทร์ ทดสอบ','procurement@sailom.example','02-000-3101','ขอราคาเพื่อจัดซื้ออุปกรณ์สำนักงาน','new',[('NS-401',4),('NS-402',8)]),
        ('QT-DEMO-2026-002','บริษัท บ้านริมน้ำ จำกัด','พิมพ์ใจ ตัวอย่าง','office@baanrimnam.example','02-000-3102','ต้องการใบเสนอราคาสำหรับห้องประชุม','reviewing',[('NS-408',2),('NS-409',10)]),
        ('QT-DEMO-2026-003','บริษัท นภาเทค จำกัด','ธนา สาธิต','contact@napatech.example','02-000-3104','ขอรายละเอียดราคาสินค้าไอที','quoted',[('NS-411',1),('NS-412',12)]),
    ]
    for reference, company, name, email, phone, message, status, quote_items in demo_quotes:
        if db.execute('SELECT 1 FROM quote_requests WHERE reference=?',(reference,)).fetchone():
            continue
        cur=db.execute('INSERT INTO quote_requests(reference,company,contact_name,email,phone,message,status) VALUES (?,?,?,?,?,?,?)',
                       (reference,company,name,email,phone,message,status))
        quote_id=cur.lastrowid
        for sku, quantity in quote_items:
            product=db.execute('SELECT id,sku,name,price FROM products WHERE sku=?',(sku,)).fetchone()
            if product:
                db.execute('INSERT INTO quote_request_items(quote_request_id,product_id,sku_snapshot,product_name_snapshot,quantity,unit_price) VALUES (?,?,?,?,?,?)',
                           (quote_id,product['id'],product['sku'],product['name'],quantity,product['price']))
                added += 1
        added += 1
    db.commit()
    return added
