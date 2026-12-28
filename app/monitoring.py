from flask import Blueprint, abort, jsonify, request
from .db import get_db
from .permissions import roles_required
bp=Blueprint('monitoring',__name__,url_prefix='/api/v1')

@bp.before_request
def no_query_params():
    if request.args:
        abort(400)
@bp.get('/health')
@roles_required('admin','manager')
def health(): return jsonify(status='ok',service='northstar-erp')
@bp.get('/summary')
@roles_required('admin','manager')
def summary():
    db=get_db(); return jsonify({name:db.execute('SELECT COUNT(*) FROM '+table).fetchone()[0] for name,table in [('employees','employees'),('products','products'),('customers','customers'),('orders','orders'),('quote_requests','quote_requests'),('events','activity_logs')]})
@bp.get('/events')
@roles_required('admin')
def events():
    # Legacy records used raw paths, client IPs and session identifiers.
    rows=get_db().execute("""SELECT event_id,timestamp,source,interaction_id,method,endpoint,
        event_type,status_code,actor_role FROM activity_logs WHERE source='northstar'
        ORDER BY id DESC LIMIT 100""").fetchall()
    return jsonify(events=[dict(row) for row in rows])
