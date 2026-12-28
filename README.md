# Northstar ERP

เว็บ ERP พัฒนาด้วย Python, Flask, SQLite, Bootstrap และ JavaScript

บริษัท ผู้ติดต่อ และรายการสินค้าทั้งหมดเป็นข้อมูลสมมติสำหรับการสาธิต ไม่มีการใช้ข้อมูลส่วนบุคคลจริง

## เปรียบเทียบความปลอดภัยก่อนและหลังปรับตาม OWASP Top 10 ปี 2025

ตารางนี้สรุปสิ่งที่เปลี่ยนในหน้าร้าน ระบบ ERP และ Monitoring API โดยอ้างอิงโค้ดเดิมและผลตรวจที่บันทึกไว้ใน [รายงานความปลอดภัย](SECURITY.md)

| หมวด | ก่อนปรับ | หลังปรับ |
|---|---|---|
| A01 การควบคุมสิทธิ์ | Staff เปิดรายชื่อพนักงานได้แม้ไม่มีสิทธิ์แก้ไข | เฉพาะ Manager และ Admin ดูรายชื่อได้ ระบบตรวจบทบาทจากฐานข้อมูลก่อนเปิดแต่ละรายการ |
| A02 การตั้งค่าระบบ | ยังไม่จำกัดชื่อโฮสต์และขนาดข้อมูลที่ส่งเข้าแอป | รับเฉพาะโฮสต์ที่กำหนด จำกัดข้อมูลที่ส่งไว้ที่ 64 KiB และบังคับใช้คุกกี้ผ่าน HTTPS ในโหมด production |
| A03 ความปลอดภัยของซอฟต์แวร์ที่นำมาใช้ | พบประกาศช่องโหว่ `PYSEC-2026-1845` ใน pytest 8.4.2 | อัปเดต pytest เป็น 9.2.0 ตรึงเวอร์ชันแพ็กเกจหลัก และตรวจความถูกต้องของไฟล์ Bootstrap จาก CDN |
| A04 การปกป้องความลับ | เก็บรหัสผ่านเป็นแฮชแล้ว แต่ยังใช้รหัสเดโมได้ทุกโหมด | โหมด production บังคับตั้งกุญแจลับและปฏิเสธรหัสเดโม การเปลี่ยนรหัสผ่านจะยกเลิก session เดิม |
| A05 การป้องกัน Injection | แยกค่าออกจากคำสั่ง SQL แล้ว แต่ยังรับตัวเลขนอกขอบเขตได้ | ตรวจรหัสรายการ ความยาวข้อความ จำนวน และราคา เช่น ปฏิเสธราคา `NaN` หรือทศนิยมเกิน 2 ตำแหน่ง |
| A06 การออกแบบขั้นตอนทำงาน | กดส่งใบเสนอราคาซ้ำแล้วเกิดหลายรายการ | เมื่อส่งข้อมูลเดิมซ้ำใน session เดียวกันภายใน 120 วินาที ระบบคืนเลขอ้างอิงเดิม |
| A07 การเข้าสู่ระบบ | ไม่จำกัดจำนวนครั้ง และ logout ล้างเฉพาะคุกกี้ฝั่งผู้ใช้ | จำกัดการเข้าสู่ระบบ 5 ครั้งต่อ IP ใน 60 วินาที รวมครั้งที่สำเร็จ กำหนดอายุ session 30 นาที และเพิกถอนทันทีเมื่อ logout |
| A08 ความถูกต้องของข้อมูล | ยอดรวมคำสั่งซื้ออาจไม่ตรงกับรายการสินค้า | คำนวณยอดจากรายการสินค้าเมื่อแก้ไขคำสั่งซื้อที่มีรายการ และตรวจสต็อกพร้อมบันทึกคำขอในธุรกรรมเดียวกัน |
| A09 การบันทึกและแจ้งเตือน | บันทึกเส้นทางที่ผู้ใช้ส่งมาและใช้รหัสร่วมกับ session | สร้างรหัสเหตุการณ์แยกจาก session แยกผล login การปฏิเสธสิทธิ์ และการเปลี่ยนข้อมูลให้ระบบ Monitoring อ่านได้ |
| A10 การจัดการข้อผิดพลาด | การเขียน log อาจยืนยันงานที่ยังบันทึกไม่ครบ | แยกการเขียน log ออกจากงานหลัก หากบันทึกสินค้าในคำขอล้มเหลว ระบบย้อนคืนทั้งคำขอและซ่อนรายละเอียดข้อผิดพลาดภายใน |

**ผลทดสอบที่บันทึกไว้** ก่อนปรับผ่าน 9 จาก 9 กรณี หลังปรับผ่าน 28 จาก 28 กรณี รวมกรณีเดิมและ [กรณีทดสอบความปลอดภัยที่เพิ่ม 19 กรณี](tests/test_security.py) ผลตรวจ `pip-audit` หลังอัปเดตไม่พบช่องโหว่ที่ทราบในแพ็กเกจ Python ที่ตรวจครั้งนั้น

**ขอบเขตที่ยังเหลือ** ระบบใช้สิทธิ์ตามบทบาทร่วมกันทั้งบริษัท ยังไม่แยกข้อมูลตามแผนก ไม่มีการยืนยันตัวตนหลายขั้นตอน (MFA) และต้องเชื่อมระบบภายนอกเพื่อแจ้งเตือนเหตุการณ์จริง

## อัปเดตจากรุ่นก่อน

เครื่องที่มีฐานเดิมให้หยุด Waitress แล้วรันใน PowerShell จากโฟลเดอร์โปรเจกต์

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m flask --app run.py init-db
waitress-serve --listen=127.0.0.1:8080 run:app
```

`init-db` เพิ่มตาราง session การจำกัดคำขอ และการป้องกันใบเสนอราคาซ้ำให้ฐานเดิม รันซ้ำได้ หลังอัปเดตต้องเข้าสู่ระบบใหม่ หลีกเลี่ยง `reset-db` เพราะคำสั่งนี้ลบข้อมูลเดิม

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

คำสั่ง: `python -m flask --app run.py init-db`, `python -m flask --app run.py seed-db` หรือ `python -m flask --app run.py reset-db`. `seed-db` เพิ่มชุดข้อมูลสังเคราะห์ 50 รายการ รวมตัวอย่างคำขอใบเสนอราคา 3 รายการและสินค้าในคำขอ 6 รายการ และรันซ้ำได้โดยไม่สร้างรายการซ้ำ. คำสั่ง reset ลบฐานข้อมูลเดิม

| Role | Username | Password |
|---|---|---|
| Admin | admin | DemoAdmin!2026 |
| Manager | manager | DemoManager!2026 |
| Staff | staff | DemoStaff!2026 |

บัญชีข้างต้นใช้สาธิตในเครื่องเท่านั้น โหมด production ปฏิเสธรหัสเดโมทั้งหมด ให้เปลี่ยนผ่าน `python -m flask --app run.py set-password admin` และทำซ้ำสำหรับ manager กับ staff ตาม [คู่มือ](SECURITY.md)

## โมดูลและสิทธิ์

เว็บไซต์หน้าบ้านเปิดที่ `/` และ `/catalog` ให้ลูกค้าดูสินค้าและจำนวนพร้อมจำหน่าย ส่งคำขอผ่าน `/request-quote`; หน้าสำเร็จแสดงเฉพาะหมายเลขอ้างอิง ไม่แสดงข้อมูลลูกค้าหรือคำสั่งซื้อภายใน. พนักงานเข้าสู่ระบบที่ `/login` และจัดการคำขอที่ `/erp/quote-requests`.

หลังบ้านมี Dashboard, Employees, Inventory, Customers, Sales & Orders, Documents, Users & Roles และ Activity Log. CRUD พนักงาน สินค้า ลูกค้า และคำสั่งซื้อใช้การตรวจสิทธิ์ที่ backend; Staff จัดการสินค้า ลูกค้า และคำสั่งซื้อได้ ส่วน Employees จำกัด Manager/Admin และการลบจำกัด Manager/Admin. คำขอใบเสนอราคาอ่านได้เฉพาะผู้ใช้ที่เข้าสู่ระบบ และจำกัดการเปลี่ยนสถานะไว้ที่ Manager/Admin. Users & Roles เป็นรายการอ่านอย่างเดียวสำหรับ Admin. Documents เป็นรายการสมมติ ไม่มีอัปโหลดไฟล์.

ใช้ parameterized SQL, password hash, CSRF token และ validation ฝั่ง server. Event logger เก็บ structured metadata ใน `activity_logs` โดยไม่บันทึกรหัสผ่านหรือ body ของฟอร์ม.

ตารางใหม่ `quote_requests` และ `quote_request_items` เก็บคำขอและ snapshot ชื่อ/SKU/ราคา ณ เวลาที่ส่ง โดยผูกกับสินค้าและตรวจจำนวนกับ stock ฝั่ง Server. เมื่อนำโค้ดอัปเดตมาใช้กับฐานข้อมูลเดิม ให้รัน `python -m flask --app run.py init-db` เพื่อสร้างตารางใหม่ โดยไม่ลบข้อมูลเดิม.

Monitoring API แยก prefix `/api/v1`: `GET /health`, `/summary`, `/events`. Health/summary ต้อง login เป็น Manager/Admin; events จำกัด Admin. API ใช้ session authentication ของแอปในการเดโม; ต้องกำหนดกลไก authentication สำหรับ service-to-service โดยเฉพาะก่อนเชื่อม Dashboard monitoring จริง. ไม่มี risk scoring ในแอป.

## โครงสร้างและข้อจำกัด

- `app/__init__.py` factory, `app/db.py` schema/seed/reset, `app/auth.py`, `app/erp.py`, `app/monitoring.py` routes
- `app/events.py`, `app/permissions.py`, `app/templates/`, `app/static/`
- `tests/` ครอบคลุม login, roles, CRUD/validation และการไม่เปิดเผยข้อมูลลับ

ยังไม่มี CRUD สำหรับบัญชีผู้ใช้/role, order item editor, pagination เต็มรูปแบบ, file upload, ชำระเงินออนไลน์ หรือบัญชีลูกค้าและหน้าติดตามสถานะด้วยตนเอง. คำขอใบเสนอราคาเป็นการเก็บความสนใจและไม่จองหรือตัด stock. ข้อมูลสรุปบน Dashboard อ่านจากฐานข้อมูลจริงและมีป้ายข้อมูลตัวอย่างสำหรับ seed data.

รันทดสอบด้วย `python -m pytest`.

## ภาพสินค้าและการแสดงผล

ภาพตัวอย่างสินค้าแยกตาม SKU อยู่ใน `app/static/images/products/` รวม 17 ภาพสำหรับ NS-100, NS-200, NS-300 และ NS-401 ถึง NS-414 หน้าแค็ตตาล็อกและหน้ารายละเอียดใช้ภาพเดียวกันสำหรับ SKU เดียวกัน หากยังไม่มีภาพจะใช้โลโก้ Northstar แทน

หลังแก้โค้ดหรือเทมเพลตให้กด `Ctrl+C` แล้วเริ่ม Waitress ใหม่ จากนั้นรีเฟรชหน้าเว็บ
