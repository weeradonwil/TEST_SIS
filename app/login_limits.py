"""Login controls shared by all Waitress threads using the same SQLite database."""
from math import ceil
from time import time

from flask import g, request

from .db import get_db
from .security import fingerprint

IP_LIMIT = 15
WINDOW = 60
COOLDOWN = 60
DELAYS = {5: 60, 10: 300, 15: 900, 20: 1800}


def ip_wait(*, submit=False):
    """Reserve a slot before password verification. GET only reads the deadline."""
    db = get_db()
    bucket = fingerprint(f'login-ip:{request.remote_addr}')
    with db:
        if submit:
            db.execute('BEGIN IMMEDIATE')
        now = time()
        row = db.execute('SELECT expires FROM request_limits WHERE bucket=?', (bucket,)).fetchone()
        if row and row['expires'] > now:
            return ceil(row['expires'] - now)
        if not submit:
            return 0
        db.execute('DELETE FROM request_limits WHERE expires<=?', (now,))
        db.execute('DELETE FROM login_ip_attempts WHERE attempted_at<=?', (now - WINDOW,))
        hits = db.execute('SELECT COUNT(*) FROM login_ip_attempts WHERE bucket=?', (bucket,)).fetchone()[0]
        if hits >= IP_LIMIT:
            db.execute('INSERT INTO request_limits(bucket,hits,expires) VALUES (?,?,?)',
                       (bucket, hits + 1, now + COOLDOWN))
            return COOLDOWN
        db.execute('INSERT INTO login_ip_attempts(bucket,attempted_at) VALUES (?,?)', (bucket, now))
    return 0


def account_wait(db, user_id, username, success):
    """Run within the same BEGIN IMMEDIATE transaction as session creation."""
    now = time()
    # Unknown or unavailable usernames get the same responses without storing their text.
    subject = f'user:{user_id}' if user_id else fingerprint('login-name:' + username)
    db.execute('DELETE FROM login_failures WHERE user_id IS NULL AND updated_at<=?', (now - 86400,))
    state = db.execute('SELECT failures,locked_until FROM login_failures WHERE subject=?',
                       (subject,)).fetchone()
    if state and state['locked_until'] > now:
        g.event_type = 'login_blocked'
        return ceil(state['locked_until'] - now)
    if state and state['locked_until'] and user_id:
        # No background task. Record expiry once, when the user next tries to sign in.
        g.expired_lock_user_id = user_id
    if success:
        db.execute('DELETE FROM login_failures WHERE subject=?', (subject,))
        return 0

    failures = (state['failures'] if state else 0) + 1
    delay = DELAYS.get(min(failures, 20), 0)
    db.execute("""INSERT INTO login_failures(subject,user_id,failures,locked_until,updated_at)
               VALUES (?,?,?,?,?) ON CONFLICT(subject) DO UPDATE SET failures=excluded.failures,
               locked_until=excluded.locked_until,updated_at=excluded.updated_at""",
               (subject, user_id, failures, now + delay if delay else 0, now))
    if delay and user_id:
        g.target_user_id = user_id
        g.event_type = 'account_locked'
    else:
        g.event_type = 'login_failed'
    return delay
