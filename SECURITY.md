# Northstar ERP และ Business Supplies

รายงานนี้ใช้ [OWASP Top 10 ปี 2025](https://top10.owasp.org/2025/) จัดกลุ่มงานปรับปรุง ผลครอบคลุมเฉพาะโค้ดและกรณีทดสอบที่ระบุ ไม่มีการรับรองความปลอดภัยของระบบทั้งหมด

## ขอบเขตและข้อมูลสำคัญ

- เบราว์เซอร์ลูกค้าส่งข้อมูลผ่านหน้าร้านสาธารณะ เซิร์ฟเวอร์อนุญาตเฉพาะสินค้าที่มีสต็อก แบบฟอร์มรับข้อมูลติดต่อ รหัสสินค้า และจำนวน ตรวจราคาและสต็อกจาก SQLite อีกครั้ง หน้ายืนยันแสดงเฉพาะเลขอ้างอิงล่าสุดของ session นั้น
- เบราว์เซอร์พนักงานใช้คุกกี้ที่ Flask ลงลายเซ็นและตรวจ session กับ SQLite ทุกคำขอที่เกี่ยวข้อง ข้อมูลที่ต้องป้องกันได้แก่รหัสผ่าน สิทธิ์ รายชื่อพนักงาน ข้อมูลติดต่อ ยอดขาย และประวัติการทำงาน
- ระบบ Monitoring อ่านข้อมูลผ่าน API โดยมีการตรวจบทบาท ใช้ session พนักงานสำหรับการสาธิต ก่อนเชื่อม Dashboard จริงให้กำหนดการยืนยันตัวตนระหว่างบริการ แยกสิทธิ์อ่าน และเชื่อมระบบแจ้งเตือนภายนอก
- เครื่องที่รัน Waitress เป็นขอบเขตที่เชื่อถือได้ ผู้ที่อ่านไฟล์ SQLite ได้สามารถเข้าถึงข้อมูลภายในโดยตรง จำกัดสิทธิ์โฟลเดอร์ instance และไฟล์สำรองไว้กับบัญชีที่จำเป็น ใช้ข้อมูลสมมติเท่านั้น

| การทำงาน | Guest | Staff | Manager | Admin |
|---|---|---|---|---|
| ดูสินค้าและส่งคำขอ | ได้ | ได้ | ได้ | ได้ |
| Dashboard รวมจำนวนและยอดขาย | — | ได้ | ได้ | ได้ |
| สินค้า ลูกค้า คำสั่งซื้อ | — | อ่าน เพิ่ม แก้ | รวมลบ | รวมลบ |
| พนักงาน | — | — | CRUD | CRUD |
| เอกสาร | — | อ่าน | อ่าน | อ่าน |
| ใบเสนอราคาใน ERP | — | อ่าน | อ่านและเปลี่ยนสถานะ | อ่านและเปลี่ยนสถานะ |
| โปรไฟล์และรหัสผ่าน | — | เฉพาะตนเอง | เฉพาะตนเอง | เฉพาะตนเอง |
| Users | — | — | — | สร้าง เปลี่ยนสิทธิ์ เปิดปิด และรีเซ็ตรหัส |
| Activity | — | — | — | อ่าน |
| /api/v1/health และ /api/v1/summary | — | — | อ่าน | อ่าน |
| /api/v1/events | — | — | — | อ่าน |

บัญชีใหม่ต้องผูกกับพนักงานที่ยังทำงานอยู่และยังไม่มีบัญชี บัญชีเดิมและ Admin คนแรกอาจยังไม่ผูกพนักงาน ผู้จัดการแก้ไขทะเบียนพนักงานที่เชื่อมกับ Admin ไม่ได้ ผู้ใช้ปิดสถานะพนักงานของตนเองไม่ได้ และ Admin ไม่สามารถลดสิทธิ์ ปิดบัญชี หรือรีเซ็ตรหัสตนเองผ่านหน้าผู้ใช้ได้

รหัสชั่วคราวอายุ 24 ชั่วโมง เก็บเฉพาะแฮชและเวลาหมดอายุในฐานข้อมูล หน้าแสดงรหัสตอบกลับเฉพาะ POST พร้อม Cache-Control no-store ให้ส่งรหัสผ่านช่องทางส่วนตัว ช่วงที่ยังใช้รหัสชั่วคราว หน้าหลังบ้านอนุญาตเฉพาะเปลี่ยนรหัสผ่านและออกจากระบบ การเปลี่ยนรหัส รีเซ็ต เปลี่ยนบทบาท และปิดบัญชียกเลิก session เดิมทั้งหมด การจัดการบัญชีผ่านเว็บบันทึก ID ผู้ทำรายการและ ID บัญชีเป้าหมายใน Activity โดยไม่ส่ง ID เหล่านี้ผ่าน Monitoring API

เมื่อเปลี่ยนสถานะพนักงานเป็น inactive ระบบจะเพิกถอน session ของบัญชีที่เกี่ยวข้องทันที การลบพนักงานที่ผูกกับบัญชีจะตอบ 409 เพื่อรักษาความสัมพันธ์กับบัญชี ให้ปิดสถานะเมื่อพนักงานออกจากงาน

ERP เป็นพื้นที่ทำงานร่วมกันทั้งบริษัท ข้อมูลพนักงานรายบุคคลจำกัดตามตาราง ส่วน Dashboard ยังแสดงจำนวนรวม ไม่มีการกำหนดเจ้าของคำสั่งซื้อ ลูกค้า หรือคำขอตามแผนก หากต้องแยกทีม ต้องเพิ่มข้อมูลการมอบหมายและเงื่อนไขในทุก query ที่เกี่ยวข้อง

## หลักฐานก่อนและหลัง

ก่อนปรับชุดเดิมผ่าน 9 ข้อ หลังปรับผ่าน 28 ข้อ รวมชุดเดิมทั้งหมด มีการตรวจโค้ดและเพิ่มกรณีทดสอบหลังแก้ ผลก่อนแก้ในตารางมาจากการอ่านโค้ดเดิมกับผลตรวจแพ็กเกจ ไม่มีการจำลองผลทดสอบย้อนหลัง

| หมวด | ก่อนแก้ | หลังแก้ | หลักฐาน | ข้อจำกัดและงานต่อ |
|---|---|---|---|---|
| A01 สิทธิ์ | Staff เปิดรายชื่อพนักงานได้ และบางหน้าค้นหา ID ก่อนตรวจสิทธิ์ | ใช้รายการหน้าสาธารณะ ปฏิเสธ route ที่ไม่มีนโยบาย ตรวจบทบาทก่อนอ่านรายรายการ API ตอบ JSON 401 หรือ 403 | test_access_matrix ทั้งสี่บทบาท, test_default_deny_and_event_types | ตรวจตามบทบาทในองค์กรเดียว |
| A02 การตั้งค่า | ยังไม่บังคับ host และ secret ใน production ไม่มีเพดานขนาดคำขอ | แยกโหมด ปิด debug จำกัด host และ body 64 KiB เพิ่ม CSP, HSTS ใน production, no-store และคุกกี้ Secure | test_production_settings, test_input_limits_and_escaping | ตรวจ TLS และ proxy จริงตอนติดตั้ง ไม่มีการเปิด CORS ข้ามโดเมน |
| A03 ซอฟต์แวร์ที่นำมาใช้ | ใช้ช่วงเวอร์ชัน pytest 8.4.2 มีประกาศ PYSEC-2026-1845 | ตรึงเวอร์ชันที่ใช้ อัปเดต pytest และ Bootstrap | pip check ผ่าน และ pip-audit หลังแก้ไม่พบรายการที่ทราบ | ยังไม่ได้ล็อกทุก dependency ทางอ้อมด้วย hash ต้องตรวจซ้ำเมื่ออัปเดต |
| A04 การคุ้มครองความลับ | มี Werkzeug password hash อยู่แล้ว แต่รหัสเดโมใช้ได้ทุกโหมด | บังคับ secret ใน production ปฏิเสธรหัสเดโม มี CLI เปลี่ยนรหัสผ่านและเพิกถอน session | test_production_password_change_and_migration, test_audit_redaction | SQLite ไม่มีการเข้ารหัสทั้งไฟล์จากแอป ควรใช้การเข้ารหัสดิสก์และระบบจัดเก็บ secret |
| A05 การรับข้อมูล | มี SQL parameters และ Jinja escaping อยู่แล้ว ยังรับตัวเลขนอกขอบเขตได้ | จำกัด ID ข้อความ input ซ้ำ อีเมลและจำนวนเงิน ใช้ชื่อคอลัมน์จากรายการในโค้ด | test_input_limits_and_escaping, test_crud_validation | ตรวจทุกฟิลด์ใหม่ที่เพิ่มใน TABLES |
| A06 การออกแบบ | ส่งคำขอเดิมซ้ำได้และหน้าอ้างอิงตรวจเพียงรูปแบบ | ตรวจคำขอซ้ำ 120 วินาทีใน session เดียว แสดงเลขอ้างอิงล่าสุดเฉพาะ session เจ้าของ | test_quote_integrity_and_duplicate, test_quote_limit_and_public_privacy | ใบเสนอราคาไม่จองสต็อก ข้าม session ยังส่งซ้ำได้ |
| A07 การเข้าสู่ระบบ | เชื่อ role ใน cookie ไม่มีการเพิกถอนฝั่ง server หรือจำกัดความถี่ | สุ่ม session ใหม่ เก็บ digest ตรวจวันหมดอายุ บทบาทและสถานะพนักงาน จำกัดความถี่ login และอายุ CSRF | test_revocation_and_role_refresh, test_login_rotation_and_expiry, test_login_failures_and_throttle, test_employee_permissions_and_disabled_account, test_invalid_and_expired_csrf | ยังไม่มี MFA และการจำกัดแบบกระจายหลายเครื่อง |
| A08 ความถูกต้องของข้อมูล | ตรวจสต็อกก่อนเริ่ม transaction และแก้ยอดรวมแยกจากรายการได้ | ใช้ BEGIN IMMEDIATE อ่านสต็อกและบันทึก snapshot ใน transaction เดียว คำนวณยอดจากบรรทัดคำสั่งซื้อเดิม ตรวจไฟล์ Bootstrap ด้วย SRI | test_order_lines_and_invalid_status, test_quote_integrity_and_duplicate | คำสั่งซื้อแบบกรอกเองที่ไม่มีรายการยังใช้ยอดจากพนักงานที่มีสิทธิ์ ตรวจรูปแบบและช่วงแล้ว |
| A09 บันทึกและแจ้งเตือน | ใช้ค่าเดียวกับใน session เก็บ path และชื่อ query ตามที่ส่งมา | สร้าง interaction แยก ใช้ชื่อ route ที่ระบบกำหนด แยก login สำเร็จ ล้มเหลว ปฏิเสธ และการแก้ไข | test_audit_redaction, test_default_deny_and_event_types | ต้องกำหนดอายุเก็บ log และต่อ SIEM ภายนอก ไม่มีการจัดระดับความเสี่ยงในเว็บ |
| A10 การจัดการข้อผิดพลาด | บางเส้นทางจับ exception กว้าง และ logger อาจ commit งานที่ค้าง | rollback เมื่อเขียนไม่ครบ แยกการเขียน log ส่งข้อความทั่วไปหรือ JSON ที่ไม่แสดงรายละเอียดภายใน | test_atomic_failure, test_logging_failure | เมื่อ SQLite ล้มเหลวใช้ application logger สำรอง ต้องจัดเก็บ log นี้แยกต่างหาก |

## การรันและตรวจซ้ำบน Windows

ใช้ Python 3.10 ขึ้นไป ใน PowerShell จากโฟลเดอร์ SIS สร้าง .venv ครั้งแรกตาม README แล้วรัน

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip check
python -m flask --app run.py init-db
python -m pytest -q
waitress-serve --listen=127.0.0.1:8080 run:app
```

ฐานใหม่สำหรับเดโมให้รัน `python -m flask --app run.py seed-db` หลัง init-db ก่อนเปิดเว็บ ฐานเดิมใช้ init-db เพื่อเพิ่ม login_sessions, request_limits และ quote_submissions รวมถึงฟิลด์ is_active, display_name, temporary_until และ last_login_at ของ users โดยคงข้อมูลเดิมไว้ เข้าสู่ระบบใหม่หลังอัปเดต ห้ามใช้ reset-db กับฐานที่ต้องการเก็บ

ทดสอบด้วย Flask test client และ SQLite ใน tmp_path เท่านั้น การจำลองเขียนล้มเหลวและการขาดตาราง log ทำในฐานชั่วคราว ชุดทดสอบอยู่ที่ [test_app.py](tests/test_app.py) และ [test_security.py](tests/test_security.py)

### การตรวจแพ็กเกจ

แยก pip-audit ออกจากแพ็กเกจของแอป คำสั่งตรวจส่งชื่อและเวอร์ชันแพ็กเกจไปเทียบกับข้อมูล PyPI

```powershell
python -m venv .venv\audit
.\.venv\audit\Scripts\python.exe -m pip install pip-audit==2.10.1
.\.venv\audit\Scripts\python.exe -m pip_audit --path .venv\Lib\site-packages --cache-dir .venv\audit-cache
```

- pip-audit แสดงสองแถวที่มีรหัส [PYSEC-2026-1845](https://github.com/pypa/advisory-database/blob/main/vulns/pytest/PYSEC-2026-1845.yaml) เดียวกันสำหรับ pytest 8.4.2 ปัญหานี้เกี่ยวกับไดเรกทอรีชั่วคราวบน UNIX จึงอัปเดตเครื่องมือทดสอบเป็น 9.2.0 สำหรับเพื่อนที่รันข้ามระบบ หลังอัปเดตตรวจ .venv ซ้ำแล้วไม่พบรายการที่ทราบ
- Flask 3.1.3, Flask-WTF 1.3.0 และ Waitress 3.0.2 ตรึงตามรุ่นที่ติดตั้ง เพิ่ม Werkzeug 3.1.9 ในรายการโดยตรงเพราะโค้ดนำเข้าเอง แพ็กเกจนี้ติดตั้งอยู่แล้ว ไม่พบรายการซ้ำใน requirements.txt
- หน้าเว็บใช้ Bootstrap 5.3.9 จากเดิม 5.3.3 พร้อมค่าตรวจความถูกต้อง CSS และ JS ตาม [เอกสาร Bootstrap](https://getbootstrap.com/docs/5.3/getting-started/introduction/) หากเปลี่ยนเวอร์ชันให้ปรับทั้งสอง base templates และ CSP ใน app/security.py พร้อมกัน การตรวจ pip-audit ครอบคลุมแพ็กเกจ Python เท่านั้น

### การตั้งค่าและข้อจำกัดเมื่อเปิดให้เข้าถึงผ่าน HTTPS

ค่าเริ่มต้นเป็น development สำหรับ localhost, 127.0.0.1 และ [::1] ถ้าไม่ตั้ง NORTHSTAR_SECRET_KEY จะสุ่มใหม่เมื่อเริ่มโปรเซส โหมด production ต้องมี secret อย่างน้อย 32 ตัวอักษร สร้างด้วยตัวสุ่มที่ปลอดภัย ตัวอย่างนี้ใช้สำหรับหนึ่งรอบการรัน เมื่อติดตั้งจริงให้ระบบจัดเก็บ secret ส่งค่าเดิมให้ทุกโปรเซส ห้าม commit หรือพิมพ์ค่าออก log

```powershell
$env:NORTHSTAR_ENV = 'production'
$env:NORTHSTAR_TRUSTED_HOSTS = 'erp.example.test'
$env:NORTHSTAR_SECRET_KEY = python -c "import secrets; print(secrets.token_urlsafe(48))"
python -m flask --app run.py init-db
python -m flask --app run.py set-password admin
python -m flask --app run.py set-password manager
python -m flask --app run.py set-password staff
waitress-serve --listen=127.0.0.1:8080 run:app
```

- เปลี่ยน host ตัวอย่างเป็นชื่อที่รับจริง คั่นหลายชื่อด้วย comma ตั้ง NORTHSTAR_DATABASE หากต้องการระบุไฟล์ฐาน ตัวอย่างนี้ใช้ฐานที่มีบัญชีอยู่แล้ว ถ้าเป็นฐานใหม่ให้แทนที่คำสั่ง set-password ทั้งสามบรรทัดด้วย `python -m flask --app run.py create-admin first.admin` คำสั่ง set-password รับรหัสผ่านแบบซ่อน 15–256 ตัวอักษรและยกเลิก session เดิมของบัญชีนั้น โหมด production ปิดคำสั่ง seed และ reset
- ตั้ง TLS ที่ reverse proxy ส่ง Host ที่อนุญาตไปยัง Waitress และให้เข้าถึง Waitress ได้จาก proxy ที่ไว้ใจเท่านั้น โหมด production บังคับ Secure และ HSTS ต้องเปิดผ่าน HTTPS ดู [คำแนะนำ Flask](https://flask.palletsprojects.com/en/stable/web-security/)
- Session มีอายุสูงสุด 30 นาที CSRF 30 นาที การส่งฟอร์มที่ผ่าน CSRF จำกัดต่อ IP ในช่วง 60 วินาที นับ login 5 ครั้ง รวมที่สำเร็จ เปลี่ยนรหัสผ่าน 5 ครั้ง และส่งใบเสนอราคา 10 ครั้ง เมื่อเกินจะตอบ 429 พร้อม Retry-After ระบบใช้ remote_addr หาก proxy ส่ง IP เดียวให้ทุกคน ผู้ใช้จะแชร์โควตา ตั้งค่า trusted proxy และจำกัดคำขอที่ proxy ให้เหมาะกับเครือข่าย
- /api/v1/events แสดง 100 เหตุการณ์ล่าสุดจาก logger ใหม่เท่านั้น ข้อมูลเดิมยังอยู่ใน Activity ของ Admin โดยอาจมี path หรือ metadata รุ่นเก่า ให้ตรวจนโยบายจัดเก็บก่อนส่งออก ดู [แนวทาง OWASP Logging](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html)
