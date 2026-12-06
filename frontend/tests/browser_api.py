"""Playwright API entry point with a test-only in-memory mailbox."""

from pathlib import Path
import sys

from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'backend'))

from app import account_recovery, email_verification
from app.main import app


mailbox = {}


def capture_link(recipient, token):
    mailbox[recipient] = token
    return True


email_verification.send_link = capture_link


@app.get('/api/test/verification-link')
def verification_link(email: str):
    token = mailbox.pop(email, None)
    if token is None:
        raise HTTPException(404, 'No verification email in test mailbox.')
    return {'location': '/#verify-email=' + token}


reset_mailbox = {}


def capture_reset(recipient, token):
    reset_mailbox[recipient] = token
    return True


account_recovery.send_reset = capture_reset


@app.get('/api/test/reset-link')
def reset_link(email: str):
    token = reset_mailbox.pop(email, None)
    if token is None:
        raise HTTPException(404, 'No reset email in test mailbox.')
    return {'location': '/#reset-password=' + token}
