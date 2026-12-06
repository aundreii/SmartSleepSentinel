"""Create an admin only in the isolated browser-test database."""
import json
import os
from pathlib import Path
import sys
import time

backend = Path(__file__).resolve().parents[2] / 'backend'
os.environ['DATABASE_URL'] = 'sqlite:///' + (backend / 'e2e.db').as_posix()
sys.path.insert(0, str(backend))

from app.main import SessionLocal, StaffAuthenticator, User, password_hash
from app.security import totp

credentials = json.load(sys.stdin)
with SessionLocal() as session:
    admin = User(name='Browser Test Admin', email=credentials['email'], password=password_hash.hash(credentials['password']), role='admin')
    session.add(admin)
    session.flush()
    secret = 'JBSWY3DPEHPK3PXP'
    session.add(StaffAuthenticator(user_id=admin.id, secret=secret, last_counter=-1))
    session.commit()
    print(totp(secret, int(time.time()) // 30))
