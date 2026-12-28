import pytest
from app import create_app
from app.db import init_db, seed_db
@pytest.fixture()
def app(tmp_path):
    app=create_app({'TESTING':True, 'PRODUCTION':False, 'TRUSTED_HOSTS':['localhost'],
                    'SESSION_COOKIE_SECURE':False, 'SECRET_KEY':'test-secret',
                    'DATABASE':str(tmp_path/'test.sqlite3')})
    with app.app_context(): init_db(); seed_db()
    yield app
@pytest.fixture()
def client(app): return app.test_client()
