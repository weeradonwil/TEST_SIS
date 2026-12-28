from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from werkzeug.security import check_password_hash
from .db import get_db
bp=Blueprint('auth',__name__)
@bp.route('/')
def home():
    if session.get('user_id'): return redirect(url_for('erp.dashboard'))
    return render_template('login.html', landing=True)
@bp.route('/login', methods=['GET','POST'])
def login():
    if request.method=='POST':
        username=request.form.get('username','').strip(); password=request.form.get('password','')
        user=get_db().execute('SELECT * FROM users WHERE username=?',(username,)).fetchone()
        if user and check_password_hash(user['password_hash'],password):
            session.clear(); session['user_id']=user['id']; session['username']=user['username']; session['role']=user['role']; session['_id']=__import__('secrets').token_hex(12)
            flash('เข้าสู่ระบบสำเร็จ','success'); return redirect(url_for('erp.dashboard'))
        flash('ชื่อผู้ใช้หรือรหัสผ่านไม่ถูกต้อง','danger')
    return render_template('login.html')
@bp.post('/logout')
def logout():
    session.clear(); flash('ออกจากระบบแล้ว','success'); return redirect(url_for('auth.login'))
