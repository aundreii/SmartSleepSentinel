"""Email account recovery for regular users with verified addresses."""

from datetime import timedelta

from fastapi import BackgroundTasks, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import delete, select, update

from app import email_verification, security
from app.privacy import utc_now


class RecoveryRequest(BaseModel):
    email: EmailStr


class PasswordChange(email_verification.VerificationInput):
    password: str = Field(min_length=12, max_length=128)


def send_reset(email, token):
    return email_verification.send_account_email(
        email, 'Reset your Smart Sleep Sentinel password', 'reset-password', token,
        'Open the link and choose a new password for your Smart Sleep Sentinel account.',
        'This link expires in 30 minutes. You can ignore this email if you did not request it.',
        action='Reset password',
    )


def install_routes(app):
    from app.main import (LoginSession, PasswordReset, SECURE, User, VerifiedEmail, db,
                          email_verification_required, password_hash, signed_in_user)

    def queue_reset(user, tasks, session):
        now = utc_now()
        email = user.email
        token = email_verification.new_token()
        session.execute(delete(PasswordReset).where(PasswordReset.expires_at <= now))
        session.add(PasswordReset(
            token_hash=email_verification.token_hash(token), user_id=user.id,
            email=email, expires_at=now + timedelta(minutes=30),
        ))
        session.commit()
        tasks.add_task(send_reset, email, token)

    @app.post('/api/auth/recovery', status_code=202)
    def request_reset(data: RecoveryRequest, request: Request, tasks: BackgroundTasks, session=Depends(db)):
        email = str(data.email).lower()
        security.reserve_attempt(session, request, 'recovery', email, account_limit=3, ip_limit=20)
        user = session.scalar(select(User).join(VerifiedEmail, VerifiedEmail.user_id == User.id).where(
            User.email == email, User.role == 'user', VerifiedEmail.email == email,
        ))
        if user:
            queue_reset(user, tasks, session)
        return {'message': 'If the address is eligible for recovery, a password reset link will be sent.'}

    @app.post('/api/auth/change-password', status_code=202)
    def request_change(request: Request, tasks: BackgroundTasks, user=Depends(signed_in_user), session=Depends(db)):
        if user.role != 'user' or email_verification_required(user, session):
            raise HTTPException(403, 'A verified user email is required to change your password.')
        security.reserve_attempt(session, request, 'recovery', user.email, account_limit=3, ip_limit=20)
        queue_reset(user, tasks, session)
        return {'message': 'Check your account email for the link to choose a new password.'}

    @app.post('/api/auth/reset-password')
    def reset_password(data: PasswordChange, request: Request, response: Response, session=Depends(db)):
        key = email_verification.token_hash(data.token)
        security.reserve_attempt(session, request, 'reset', key, account_limit=5, ip_limit=30)
        record = session.get(PasswordReset, key)
        invalid = 'This password reset link is invalid or has expired.'
        if record is None or record.expires_at <= utc_now():
            raise HTTPException(400, invalid)
        user_id, email = record.user_id, record.email
        verified = session.get(VerifiedEmail, user_id)
        if verified is None or verified.email != email:
            raise HTTPException(400, invalid)
        new_password = password_hash.hash(data.password)
        # The account update serializes concurrent resets and sign-ins for this account.
        changed = session.execute(update(User).where(
            User.id == user_id, User.email == email, User.role == 'user',
        ).values(password=new_password))
        if changed.rowcount != 1:
            raise HTTPException(400, invalid)
        consumed = session.execute(delete(PasswordReset).where(
            PasswordReset.token_hash == key, PasswordReset.expires_at > utc_now(),
        ))
        if consumed.rowcount != 1:
            raise HTTPException(400, invalid)
        session.execute(delete(PasswordReset).where(PasswordReset.user_id == user_id))
        cookie = request.cookies.get('sleep_session')
        current = session.get(LoginSession, security.session_token_hash(cookie)) if cookie else None
        signed_out = current is not None and current.user_id == user_id
        security.revoke_sessions(session, user_id)
        session.commit()
        if signed_out:
            response.delete_cookie('sleep_session', secure=SECURE, httponly=True, samesite='lax')
        return {'ok': True, 'signed_out': signed_out}
