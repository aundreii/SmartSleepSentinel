"""Reset an existing admin password locally without exposing it in command history."""
from getpass import getpass

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import delete, select

from app.main import LoginSession, SessionLocal, User, password_hash


def main():
    try:
        email = str(TypeAdapter(EmailStr).validate_python(input('Admin email: ').strip())).lower()
    except ValidationError:
        raise SystemExit('Enter a valid email address. No changes made.')

    with SessionLocal() as session:
        user = session.scalar(select(User).where(User.email == email, User.role.in_({'admin', 'staff'})))
        if user is None:
            raise SystemExit('No staff or Super Admin account found for that email. No changes made.')

        password = getpass('New password (12 to 128 characters; typing is hidden): ')
        if not 12 <= len(password) <= 128:
            raise SystemExit('Password must contain 12 to 128 characters. No changes made.')
        if password != getpass('Confirm new password: '):
            raise SystemExit('Passwords do not match. No changes made.')

        user.password = password_hash.hash(password)
        session.execute(delete(LoginSession).where(LoginSession.user_id == user.id))
        session.commit()

    print('Admin password updated. Previous sessions signed out.')
    print('Sign in using the new password and your authenticator code.')


if __name__ == '__main__':
    main()
