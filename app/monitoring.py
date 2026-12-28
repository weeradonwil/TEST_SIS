from flask import Blueprint, jsonify
from .db import get_db
from .permissions import roles_required
bp=Blueprint('monitoring',__name__,url_prefix='/api/v1')
@bp.get('/health')
@roles_required('admin','manager')
def health(): return jsonify(status='ok',service='northstar-erp')
@bp.get('/summary')
@roles_required('admin','manager')
def summary():
    db=get_db(); return jsonify({name:db.execute('SELECT COUNT(*) FROM '+table).fetchone()[0] for name,table in [('employees','employees'),('products','products'),('customers','customers'),('orders','orders'),('events','activity_logs')]})
@bp.get('/events')
@roles_required('admin')
def events():
    rows=get_db().execute('SELECT event_id,timestamp,source,interaction_id,method,endpoint,event_type,status_code,actor_role FROM activity_logs ORDER BY id DESC LIMIT 100').fetchall()
    return jsonify(events=[dict(row) for row in rows])
