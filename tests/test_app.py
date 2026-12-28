import re
from app.db import get_db
def token(client):
    page=client.get('/login').get_data(as_text=True)
    return re.search(r'name="csrf_token" value="([^"]+)"',page).group(1)
def login(client,user='admin',password='DemoAdmin!2026'):
    return client.post('/login',data={'username':user,'password':password,'csrf_token':token(client)},follow_redirects=True)
def test_login(client):
    assert login(client).status_code==200
    c=client.application.test_client(); r=c.post('/login',data={'username':'admin','password':'wrong','csrf_token':token(c)})
    assert 'ไม่ถูกต้อง'.encode() in r.data
def test_permissions(client):
    login(client,'staff','DemoStaff!2026')
    assert client.get('/users').status_code==403
    assert client.get('/api/v1/events').status_code==403
    assert client.get('/api/v1/health').status_code==403
def test_crud_validation(client):
    login(client); data={'csrf_token':token(client),'sku':'T-1','name':'ทดสอบ','category':'ทั่วไป','quantity':'-2','price':'10'}
    r=client.post('/products',data=data); assert 'จำนวนสินค้า'.encode() in r.data
    data['quantity']='3'; r=client.post('/products',data=data,follow_redirects=True); assert 'ทดสอบ'.encode() in r.data
    with client.application.app_context():
        item_id=get_db().execute('SELECT id FROM products WHERE sku=?',('T-1',)).fetchone()['id']
    r=client.post(f'/products/{item_id}/edit',data={'csrf_token':token(client),'sku':'T-1','name':'ปรับแล้ว','category':'ทั่วไป','quantity':'4','price':'12'},follow_redirects=True)
    assert 'ปรับแล้ว'.encode() in r.data
    r=client.post(f'/products/{item_id}/delete',data={'csrf_token':token(client)},follow_redirects=True)
    assert 'ปรับแล้ว'.encode() not in r.data
def test_monitoring_redaction(client):
    login(client); body=client.get('/api/v1/events').get_data(as_text=True)
    assert 'password_hash' not in body and 'DemoAdmin' not in body and 'secret' not in body
    assert client.get('/api/v1/summary').status_code==200
def test_order_detail_shows_order_items(client):
    login(client,'staff','DemoStaff!2026')
    page=client.get('/orders')
    assert 'item_summary'.encode() not in page.data
    detail=client.get('/orders/1')
    assert detail.status_code==200
    assert 'เก้าอี้สำนักงาน'.encode() in detail.data
    assert 'จอภาพ 24 นิ้ว'.encode() in detail.data
