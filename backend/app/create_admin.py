"""Run python -m app.create_admin. Password input is hidden."""
from getpass import getpass
from pydantic import TypeAdapter, EmailStr
from sqlalchemy import select
from app.main import SessionLocal, User, password_hash

def main():
    email = str(TypeAdapter(EmailStr).validate_python(input('Admin email: ').strip())).lower()
    name = input('Admin name: ').strip()
    password = getpass('Password (at least 12 characters): ')
    if len(name) < 2 or len(password) < 12: raise SystemExit('Name must have 2 characters and password at least 12.')
    if password != getpass('Confirm password: '): raise SystemExit('Passwords do not match.')
    with SessionLocal() as session:
        if session.scalar(select(User).where(User.email == email)): raise SystemExit('Email already exists; no changes made.')
        session.add(User(email=email, name=name, password=password_hash.hash(password), role='admin'))
        session.commit()
    print('Super Admin created. Run python -m app.manage_staff enroll with the admin email before signing in.')

if __name__ == '__main__': main()
