import json
import sqlite3
import uuid
from datetime import datetime, timezone

from flask import current_app, g, request

from .db import close_db, get_db


def event_type(status):
    if status >= 500:
        return 'server_error'
    if status == 403:
        return 'permission_denied'
    if status == 429:
        return 'rate_limited'
    if 'event_type' in g:
        return g.event_type
    if status >= 400:
        return 'request_rejected'
    if request.blueprint == 'monitoring':
        return 'api'
    return 'request'


def record_event(status):
    # Only router metadata and server-defined names, never the supplied URL.
    endpoint = request.endpoint or 'unmatched'
    section = (request.view_args or {}).get('section')
    if section in ('employees', 'products', 'orders', 'customers', 'documents', 'users', 'activity'):
        endpoint += '.' + section
    method = request.method if request.method in ('GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD', 'OPTIONS') else 'OTHER'
    interaction = str(uuid.uuid4())
    try:
        # Close (rolling back any pending application writes) before opening the audit transaction.
        close_db()
        db = get_db()
        with db:
            db.execute('''INSERT INTO activity_logs
                (event_id,timestamp,source,interaction_id,method,endpoint,event_type,status_code,actor_id,actor_role,details)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)''',
                (str(uuid.uuid4()), datetime.now(timezone.utc).isoformat(), 'northstar',
                 interaction, method, endpoint, event_type(status), status,
                 g.get('actor_id'), g.get('actor_role'),
                 json.dumps({'target_user_id': g.target_user_id}) if 'target_user_id' in g else None))
    except sqlite3.Error:
        current_app.logger.error('audit_write_failed interaction=%s event=%s status=%s',
                                 interaction, event_type(status), status)
