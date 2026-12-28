import json, uuid
from datetime import datetime, timezone
def record_event(db, request, status, role=None, actor_id=None, interaction_id=None):
    endpoint=request.endpoint or request.path
    event_type='auth' if endpoint in {'auth.login','auth.logout'} else ('api' if endpoint and endpoint.startswith('monitoring.') else 'request')
    details=json.dumps({'query_keys': sorted(request.args.keys())}, ensure_ascii=False)
    db.execute('INSERT INTO activity_logs(event_id,timestamp,source,interaction_id,method,endpoint,event_type,status_code,actor_id,actor_role,details) VALUES (?,?,?,?,?,?,?,?,?,?,?)',
      (str(uuid.uuid4()),datetime.now(timezone.utc).isoformat(),request.remote_addr or 'local',interaction_id,request.method,request.path,event_type,status,actor_id,role,details))
    db.commit()
