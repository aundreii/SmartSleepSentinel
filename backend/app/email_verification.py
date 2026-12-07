"""Send short-lived email verification links through the configured SMTP relay."""

import hashlib
import logging
import os
import secrets
import smtplib
import ssl
from datetime import timedelta
from email.message import EmailMessage
from urllib.parse import urlsplit

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, update
from sqlalchemy.exc import IntegrityError

from app.account_email_template import render_account_email
from app.privacy import utc_now

logger = logging.getLogger(__name__)
LINK_LIFETIME = timedelta(hours=24)
RESEND_INTERVAL = timedelta(minutes=1)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_token() -> str:
    return secrets.token_urlsafe(32)


def send_link(recipient: str, token: str) -> bool:
    return send_account_email(
        recipient, 'Verify your Smart Sleep Sentinel email', 'verify-email', token,
        'Open this link in the browser where you signed up, then select Verify email. '
        'If necessary, sign in with the account you just created.',
        'This link expires in 24 hours. If you did not create this account, you can ignore this email.',
        action='Verify email',
    )


def send_account_email(recipient, subject, fragment, token, instructions, expiry_notice, *, action):
    try:
        host = os.environ['SMTP_HOST']
        sender = os.environ['SMTP_FROM']
        origin = os.environ['APP_PUBLIC_ORIGIN'].rstrip('/')
        url = urlsplit(origin)
        loopback = url.scheme == 'http' and url.hostname in {'localhost', '127.0.0.1', '::1'}
        if not url.hostname or url.username or url.password or url.path or url.query or url.fragment:
            raise ValueError('APP_PUBLIC_ORIGIN must be a site origin.')
        if url.scheme != 'https' and not loopback:
            raise ValueError('APP_PUBLIC_ORIGIN requires HTTPS.')
        mode = os.getenv('SMTP_SECURITY', 'starttls')
        if mode not in {'ssl', 'starttls'}:
            raise ValueError('Unsupported SMTP security mode.')
        port = int(os.getenv('SMTP_PORT', '465' if mode == 'ssl' else '587'))
        message = EmailMessage()
        message['From'] = sender
        message['To'] = recipient
        message['Subject'] = subject
        link = f'{origin}/#{fragment}={token}'
        message.set_content(f'{instructions}\n\n{link}\n\n{expiry_notice}')
        message.add_alternative(render_account_email(action, instructions, expiry_notice, link), subtype='html')
        context = ssl.create_default_context()
        connection = (
            smtplib.SMTP_SSL(host, port, timeout=8, context=context) if mode == 'ssl'
            else smtplib.SMTP(host, port, timeout=8)
        )
        with connection as relay:
            if mode == 'starttls':
                relay.starttls(context=context)
            username = os.getenv('SMTP_USERNAME')
            if username:
                relay.login(username, os.environ['SMTP_PASSWORD'])
            relay.send_message(message)
    except (KeyError, ValueError, OSError, smtplib.SMTPException):
        logger.warning('Account email delivery failed. Check the SMTP and public origin settings.')
        return False
    return True


class VerificationInput(BaseModel):
    token: str = Field(min_length=43, max_length=43, pattern=r'^[A-Za-z0-9_-]+$')


def install_routes(app):
    from app.main import (PendingEmailVerification, VerifiedEmail, db,
                          email_verification_required, public_user, signed_in_user)

    @app.post('/api/auth/verify-email')
    def verify(data: VerificationInput, user=Depends(signed_in_user), session=Depends(db)):
        now = utc_now()
        result = session.execute(delete(PendingEmailVerification).where(
            PendingEmailVerification.user_id == user.id,
            PendingEmailVerification.token_hash == token_hash(data.token),
            PendingEmailVerification.expires_at > now,
        ))
        if result.rowcount != 1:
            raise HTTPException(400, 'This link is expired, already used, or belongs to another account.')
        session.merge(VerifiedEmail(user_id=user.id, email=user.email, verified_at=now))
        session.commit()
        return public_user(user, session)

    @app.post('/api/auth/resend-verification')
    def resend(user=Depends(signed_in_user), session=Depends(db)):
        if not email_verification_required(user, session):
            raise HTTPException(409, 'Your email is already verified.')
        now = utc_now()
        token = new_token()
        values = {'token_hash': token_hash(token), 'expires_at': now + LINK_LIFETIME, 'sent_at': now}
        if session.get(PendingEmailVerification, user.id) is None:
            session.add(PendingEmailVerification(user_id=user.id, **values))
            try:
                session.flush()
            except IntegrityError:
                session.rollback()
                raise HTTPException(429, 'Wait at least one minute before requesting another link.')
            if not email_verification_required(user, session):
                session.rollback()
                raise HTTPException(409, 'Your email is already verified.')
        else:
            result = session.execute(update(PendingEmailVerification).where(
                PendingEmailVerification.user_id == user.id,
                PendingEmailVerification.sent_at <= now - RESEND_INTERVAL,
            ).values(**values))
            if result.rowcount != 1:
                raise HTTPException(429, 'Wait at least one minute before requesting another link.')
        session.commit()
        if not send_link(user.email, token):
            raise HTTPException(503, 'We could not send a verification email. Please try again later.')
        return {'sent': True}
