"""Shared authentication and care access controls."""

import base64
import hashlib
import hmac
import time

from fastapi import HTTPException
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError

from app.privacy import utc_now

PRIVILEGED_ROLES = ('admin', 'staff')


def session_token_hash(token, role='user'):
    prefix = f'{role}-session:' if role in PRIVILEGED_ROLES else ''
    return hashlib.sha256((prefix + token).encode()).hexdigest()


def reserve_attempt(session, request, purpose, account, account_limit=8, ip_limit=60):
    """Reserve attempts in SQL so all workers enforce the same limits."""
    from app.main import AuthAttempt

    now = int(time.time())
    window = now // 900
    retry_after = str((window + 1) * 900 - now)
    address = request.client.host if request.client else 'unknown'
    for scope, value, limit in (('ip', address, ip_limit), ('account', account, account_limit)):
        key = hashlib.sha256(f'{purpose}:{scope}:{window}:{value}'.encode()).hexdigest()
        statement = update(AuthAttempt).where(AuthAttempt.key == key, AuthAttempt.count < limit)
        statement = statement.values(count=AuthAttempt.count + 1)
        changed = session.execute(statement).rowcount
        if not changed and session.get(AuthAttempt, key) is None:
            session.add(AuthAttempt(key=key, window=window, count=1))
            try:
                session.flush()
                changed = 1
            except IntegrityError:
                session.rollback()
                changed = session.execute(statement).rowcount
        if not changed:
            session.rollback()
            raise HTTPException(429, 'Too many attempts. Please try again later.', headers={'Retry-After': retry_after})
        session.execute(delete(AuthAttempt).where(AuthAttempt.window < window - 1))
        session.commit()


def totp(secret, counter):
    key = base64.b32decode(secret)
    digest = hmac.digest(key, counter.to_bytes(8, 'big'), 'sha1')
    offset = digest[-1] & 15
    value = int.from_bytes(digest[offset:offset + 4], 'big') & 0x7fffffff
    return f'{value % 1_000_000:06d}'


def matched_counter(secret, code):
    if not code or len(code) != 6 or not code.isascii() or not code.isdigit():
        return None
    step = int(time.time()) // 30
    for counter in (step, step - 1, step + 1):
        if hmac.compare_digest(totp(secret, counter), code):
            return counter
    return None


def require_mfa(session, user, code):
    from app.main import StaffAuthenticator

    enrolled = session.get(StaffAuthenticator, user.id)
    if enrolled is None:
        raise HTTPException(403, 'An operator must enroll an authenticator for this account.')
    counter = matched_counter(enrolled.secret, code)
    if counter is None:
        raise HTTPException(401, 'Enter a current code from your authenticator app.')
    result = session.execute(update(StaffAuthenticator).where(
        StaffAuthenticator.user_id == user.id, StaffAuthenticator.last_counter < counter,
    ).values(last_counter=counter))
    if result.rowcount != 1:
        raise HTTPException(401, 'This authenticator code was already used. Wait for the next code.')


def scope_users(statement, staff):
    from app.main import CareAssignment, User

    if staff.role == 'staff':
        statement = statement.where(User.id.in_(
            select(CareAssignment.user_id).where(CareAssignment.staff_id == staff.id)
        ))
    return statement


def record_audit(session, actor, action, targets=(None,), resource_id=None):
    from app.main import AuditEvent

    if actor.role not in PRIVILEGED_ROLES:
        return
    session.add_all(AuditEvent(
        actor_id=actor.id, action=action, subject_id=subject_id, resource_id=resource_id,
    ) for subject_id in targets)
    session.commit()


def revoke_sessions(session, user_id):
    from app.main import LoginSession

    session.execute(delete(LoginSession).where(LoginSession.user_id == user_id))
