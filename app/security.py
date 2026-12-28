import hmac
import time

from flask import abort, current_app, g, request
from flask_wtf.csrf import validate_csrf
from werkzeug.exceptions import HTTPException, TooManyRequests
from werkzeug.routing import IntegerConverter, ValidationError as RouteError
from wtforms.validators import ValidationError

from .db import get_db
from .events import record_event
from .permissions import authorize

MAX_ID = 2**63 - 1


class RecordId(IntegerConverter):
    def to_python(self, value):
        if len(value) > 19 or not value.isascii() or not 1 <= int(value) <= MAX_ID:
            raise RouteError()
        return int(value)


def fingerprint(value):
    key = current_app.secret_key
    return hmac.digest(key.encode() if isinstance(key, str) else key, value.encode(), 'sha256').hex()


def limit_submissions():
    # Login has its own rolling IP window and per-account backoff.
    limit = {'accounts.password': 5, 'storefront.request_quote': 10}.get(request.endpoint)
    if not limit:
        return
    now = int(time.time())
    bucket = fingerprint(f'{request.endpoint}:{request.remote_addr}')
    db = get_db()
    with db:
        db.execute('DELETE FROM request_limits WHERE expires<=?', (now,))
        db.execute('''INSERT INTO request_limits(bucket,hits,expires) VALUES (?,1,?)
                      ON CONFLICT(bucket) DO UPDATE SET hits=hits+1''', (bucket, now + 60))
        hits, expires = db.execute('SELECT hits,expires FROM request_limits WHERE bucket=?',
                                   (bucket,)).fetchone()
    if hits > limit:
        raise TooManyRequests(retry_after=expires - now)


def check_request():
    if request.routing_exception:
        return
    denied = authorize()
    if denied is not None:
        return denied
    if len(request.query_string) > 4096 or any(len(values) != 1 for _, values in request.args.lists()):
        abort(400)
    if request.method in {'POST', 'PUT', 'PATCH', 'DELETE'}:
        token = request.form.get('csrf_token') or request.headers.get('X-CSRFToken')
        try:
            validate_csrf(token)
        except ValidationError:
            g.event_type = 'csrf_rejected'
            abort(400)
        limit_submissions()
        repeated = {'product_id', 'quantity'} if request.endpoint == 'storefront.request_quote' else set()
        if request.files or any(len(values) > 1 and key not in repeated
                                for key, values in request.form.lists()):
            abort(400)


def handle_error(error):
    if 'db' in g and g.db.in_transaction:
        g.db.rollback()
    if isinstance(error, HTTPException):
        response = error.get_response()
    else:
        response = current_app.response_class(status=500)
        current_app.logger.error('request_failed endpoint=%s error=%s',
                                 request.endpoint, type(error).__name__)
    status = response.status_code
    message = {
        400: 'คำขอไม่ถูกต้อง กรุณาโหลดหน้าใหม่',
        401: 'กรุณาเข้าสู่ระบบ',
        403: 'คุณไม่มีสิทธิ์เข้าถึงข้อมูลนี้',
        404: 'ไม่พบรายการ',
        409: 'ข้อมูลขัดแย้งกับรายการเดิม',
        413: 'ข้อมูลมีขนาดใหญ่เกินกำหนด',
        429: 'ส่งคำขอบ่อยเกินไป กรุณารอสักครู่',
    }.get(status, 'ไม่สามารถดำเนินการได้ กรุณาลองใหม่')
    if request.path.startswith('/api/') or request.endpoint == 'erp.dashboard_metrics':
        response.set_data(current_app.json.dumps(dict(error=message, status=status)))
        response.mimetype = 'application/json'
    else:
        response.set_data(message)
        response.mimetype = 'text/plain'
    return response


def secure_response(response):
    response.headers.update({
        'X-Content-Type-Options': 'nosniff',
        'X-Frame-Options': 'DENY',
        'Referrer-Policy': 'no-referrer',
        'Content-Security-Policy': (
            "default-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'; "
            "object-src 'none'; img-src 'self' data:; "
            "script-src 'self' https://cdn.jsdelivr.net/npm/bootstrap@5.3.9/dist/js/bootstrap.bundle.min.js; "
            "style-src 'self' https://cdn.jsdelivr.net/npm/bootstrap@5.3.9/dist/css/bootstrap.min.css "
            "https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com"
        )
    })
    if current_app.config['PRODUCTION']:
        response.headers['Strict-Transport-Security'] = 'max-age=31536000'
    if request.endpoint != 'static':
        response.headers['Cache-Control'] = 'no-store'
        record_event(response.status_code)
    return response


def install_security(app):
    app.url_map.converters['int'] = RecordId
    app.before_request(check_request)
    app.register_error_handler(Exception, handle_error)
    app.after_request(secure_response)
