import re
from flask import abort, request

from .security import MAX_ID

EMAIL = re.compile(r'[^\s@<>]+@[^\s@<>.]+(?:\.[^\s@<>.]+)+')
PHONE = re.compile(r'(?=.*[0-9])[+0-9(). -]{1,40}')
MONEY = re.compile(r'[0-9]{1,12}(?:\.[0-9]{1,2})?')


def valid_text(value, limit, multiline=False):
    return len(value) <= limit and all(
        ch.isprintable() or (multiline and ch in '\r\n\t') for ch in value)


def query_text(key, limit):
    value = request.args.get(key, '')
    if not valid_text(value, limit):
        abort(400)
    return value.strip()


def positive_id(value):
    return bool(re.fullmatch('[0-9]{1,19}', value)) and 0 < int(value) <= MAX_ID


def validate(section, values):
    if any(not x for x in values.values()):
        return 'กรุณากรอกข้อมูลให้ครบทุกช่อง'
    limits = {'email': 254, 'category': 80, 'phone': 40, 'sku': 64, 'order_no': 64}
    if any(not valid_text(value, limits.get(key, 160)) for key, value in values.items()):
        return 'ข้อมูลยาวเกินกำหนดหรือมีอักขระที่ไม่รองรับ'
    if 'email' in values and not EMAIL.fullmatch(values['email']):
        return 'รูปแบบอีเมลไม่ถูกต้อง'
    if section == 'employees' and values['status'] not in ('active', 'inactive'):
        return 'สถานะไม่ถูกต้อง'
    if section == 'customers' and not PHONE.fullmatch(values['phone']):
        return 'เบอร์โทรไม่ถูกต้อง'
    if section == 'products':
        if not re.fullmatch('[0-9]{1,9}', values['quantity']):
            return 'จำนวนสินค้าต้องเป็นเลขศูนย์หรือจำนวนเต็มบวกไม่เกิน 9 หลัก'
        if not MONEY.fullmatch(values['price']):
            return 'ราคาต้องเป็นเลขศูนย์หรือจำนวนบวก ทศนิยมไม่เกิน 2 ตำแหน่ง'
    if section == 'orders':
        if values['status'] not in ('pending', 'processing', 'completed', 'cancelled'):
            return 'สถานะคำสั่งซื้อไม่ถูกต้อง'
        if not positive_id(values['customer_id']) or not MONEY.fullmatch(values['total']):
            return 'ข้อมูลลูกค้าหรือยอดรวมไม่ถูกต้อง'
