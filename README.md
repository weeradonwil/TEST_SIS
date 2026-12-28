# Northstar ERP

เว็บ ERP ตัวอย่างสำหรับบริษัทสมมติ ใช้ข้อมูลสังเคราะห์ทั้งหมด พัฒนาด้วย Python, Flask, SQLite, Bootstrap และ JavaScript

## ติดตั้งและรันบน Windows

ต้องติดตั้ง Git และ Python 3.10 ขึ้นไป เปิด PowerShell ในโฟลเดอร์ที่ต้องการเก็บโปรเจกต์ แล้ว clone repository:

```powershell
git clone https://github.com/weeradonwil/TEST_SIS.git
cd TEST_SIS
```

### ติดตั้งครั้งแรก

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m flask --app run.py init-db
python -m flask --app run.py seed-db
```

### เปิดเว็บครั้งต่อไป

```powershell
.\.venv\Scripts\Activate.ps1
waitress-serve --listen=127.0.0.1:8080 run:app
```

จากนั้นเปิด `http://localhost:8080` และหยุดเว็บด้วย `Ctrl+C` ใน PowerShell. ไม่ต้องรัน `reset-db` ทุกครั้ง เพราะคำสั่งนี้ลบฐานข้อมูลเดิม. ใช้ Waitress ในการรันแอป; Flask development server ไม่ใช่ production server. กำหนด `NORTHSTAR_SECRET_KEY` เป็น environment variable สำหรับ secret ที่คงที่ และตั้ง `NORTHSTAR_DATABASE` เพื่อเปลี่ยนไฟล์ SQLite. ตั้ง `NORTHSTAR_COOKIE_SECURE=1` เมื่อให้บริการผ่าน HTTPS.

## ฐานข้อมูลและบัญชีสาธิต

คำสั่ง: `python -m flask --app run.py init-db`, `python -m flask --app run.py seed-db` หรือ `python -m flask --app run.py reset-db`. `seed-db` เพิ่มชุดข้อมูลสังเคราะห์อีก 50 รายการ (พนักงาน 8, สินค้า 14, ลูกค้า 12, คำสั่งซื้อ 16) และรันซ้ำได้โดยไม่สร้างรายการซ้ำ. คำสั่ง reset ลบฐานข้อมูลเดิม

| Role | Username | Password |
|---|---|---|
| Admin | admin | DemoAdmin!2026 |
| Manager | manager | DemoManager!2026 |
| Staff | staff | DemoStaff!2026 |

บัญชีข้างต้นเป็นบัญชีตัวอย่างสำหรับเดโมในเครื่อง ให้เปลี่ยนก่อนใช้งานนอกเครื่อง

## โมดูลและสิทธิ์

หน้าเว็บมี Login, Dashboard, Employees, Inventory, Customers, Sales & Orders, Documents, Users & Roles และ Activity Log. CRUD พนักงาน สินค้า ลูกค้า และคำสั่งซื้อใช้การตรวจสิทธิ์ที่ backend; Staff จัดการสินค้า ลูกค้า และคำสั่งซื้อได้ ส่วน Employees จำกัด Manager/Admin และการลบจำกัด Manager/Admin. Users & Roles เป็นรายการอ่านอย่างเดียวสำหรับ Admin. Documents เป็นรายการสมมติ ไม่มีอัปโหลดไฟล์.

ใช้ parameterized SQL, password hash, CSRF token และ validation ฝั่ง server. Event logger เก็บ structured metadata ใน `activity_logs` โดยไม่บันทึกรหัสผ่านหรือ body ของฟอร์ม.

Monitoring API แยก prefix `/api/v1`: `GET /health`, `/summary`, `/events`. Health/summary ต้อง login เป็น Manager/Admin; events จำกัด Admin. API ใช้ session authentication ของแอปในการเดโม; ต้องกำหนดกลไก authentication สำหรับ service-to-service โดยเฉพาะก่อนเชื่อม Dashboard monitoring จริง. ไม่มี risk scoring ในแอป.

## โครงสร้างและข้อจำกัด

- `app/__init__.py` factory, `app/db.py` schema/seed/reset, `app/auth.py`, `app/erp.py`, `app/monitoring.py` routes
- `app/events.py`, `app/permissions.py`, `app/templates/`, `app/static/`
- `tests/` ครอบคลุม login, roles, CRUD/validation และการไม่เปิดเผยข้อมูลลับ

ยังไม่มี CRUD สำหรับบัญชีผู้ใช้/role, order item editor, pagination เต็มรูปแบบ, file upload และ service authentication แยก. ข้อมูลสรุปบน Dashboard อ่านจากฐานข้อมูลจริงและมีป้ายข้อมูลตัวอย่างสำหรับ seed data.

รันทดสอบด้วย `python -m pytest`.
