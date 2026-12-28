import os
import secrets
from datetime import timedelta

from flask import Flask
from flask_wtf.csrf import generate_csrf

from .db import init_app as init_db_app
from .security import install_security


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    mode = os.getenv('NORTHSTAR_ENV', 'development')
    if mode not in {'production', 'development'}:
        raise RuntimeError('Invalid NORTHSTAR_ENV')
    hosts = os.getenv('NORTHSTAR_TRUSTED_HOSTS', '' if mode == 'production' else 'localhost,127.0.0.1,[::1]')
    app.config.from_mapping(
        PRODUCTION=mode == 'production',
        DEBUG=False,
        SECRET_KEY=os.getenv('NORTHSTAR_SECRET_KEY'),
        TRUSTED_HOSTS=[h.strip() for h in hosts.split(',') if h.strip()],
        DATABASE=os.getenv('NORTHSTAR_DATABASE', os.path.join(app.instance_path, 'northstar.sqlite3')),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE='Lax',
        SESSION_COOKIE_SECURE=os.getenv('NORTHSTAR_COOKIE_SECURE') == '1',
        SESSION_REFRESH_EACH_REQUEST=False,
        PERMANENT_SESSION_LIFETIME=timedelta(minutes=30),
        WTF_CSRF_TIME_LIMIT=1800,
        MAX_CONTENT_LENGTH=65536,
        MAX_FORM_MEMORY_SIZE=65536,
        MAX_FORM_PARTS=64,
    )
    if test_config:
        app.config.update(test_config)
    if app.config['PRODUCTION']:
        if len(app.secret_key or '') < 32 or not app.config['TRUSTED_HOSTS']:
            raise RuntimeError('Configure NORTHSTAR_SECRET_KEY and NORTHSTAR_TRUSTED_HOSTS')
        app.config.update(DEBUG=False, SESSION_COOKIE_SECURE=True)
    elif not app.secret_key:
        app.secret_key = secrets.token_hex(32)
    app.jinja_env.globals['csrf_token'] = generate_csrf
    os.makedirs(app.instance_path, exist_ok=True)
    init_db_app(app)
    install_security(app)

    from .accounts import bp as accounts_bp
    from .auth import bp as auth_bp
    from .erp import bp as erp_bp
    from .monitoring import bp as monitoring_bp
    from .storefront import bp as storefront_bp
    for blueprint in (auth_bp, accounts_bp, storefront_bp, erp_bp, monitoring_bp):
        app.register_blueprint(blueprint)
    return app
