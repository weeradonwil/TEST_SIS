import os
import secrets
from flask import Flask, g, request, session
from .db import get_db, close_db, init_app as init_db_app
from .events import record_event

def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get('NORTHSTAR_SECRET_KEY') or secrets.token_hex(32),
        DATABASE=os.environ.get('NORTHSTAR_DATABASE', os.path.join(app.instance_path, 'northstar.sqlite3')),
        SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax',
        SESSION_COOKIE_SECURE=os.environ.get('NORTHSTAR_COOKIE_SECURE', '0') == '1',
        WTF_CSRF_TIME_LIMIT=None,
    )
    if test_config: app.config.update(test_config)
    from flask_wtf.csrf import generate_csrf
    app.jinja_env.globals['csrf_token'] = generate_csrf
    os.makedirs(app.instance_path, exist_ok=True)
    init_db_app(app)
    from .auth import bp as auth_bp
    from .erp import bp as erp_bp
    from .monitoring import bp as monitoring_bp
    app.register_blueprint(auth_bp)
    app.register_blueprint(erp_bp)
    app.register_blueprint(monitoring_bp)

    @app.before_request
    def csrf_check():
        if request.method in {'POST', 'PUT', 'PATCH', 'DELETE'}:
            from flask_wtf.csrf import validate_csrf
            from wtforms.validators import ValidationError
            try: validate_csrf(request.form.get('csrf_token') or request.headers.get('X-CSRFToken'))
            except (ValidationError, Exception):
                return ('คำขอไม่ผ่านการตรวจสอบ CSRF', 400)

    @app.after_request
    def event_response(response):
        if request.endpoint and not request.endpoint.startswith('static'):
            record_event(get_db(), request, response.status_code, session.get('role'),
                         session.get('user_id'), session.get('_id'))
        return response
    @app.teardown_appcontext
    def close(error=None): close_db(error)
    return app
