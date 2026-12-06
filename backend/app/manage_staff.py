"""Provision scoped staff, enroll authenticators, and inspect audit records locally."""

import argparse
import base64
from getpass import getpass
import json
import secrets

from pydantic import EmailStr, TypeAdapter
from sqlalchemy import select, update

from app.main import AuditEvent, CareAssignment, SessionLocal, StaffAuthenticator, User, password_hash
from app.security import PRIVILEGED_ROLES, matched_counter, revoke_sessions


def user_by_email(session, email):
    return session.scalar(select(User).where(User.email == email.strip().lower()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('create', 'enroll'):
        commands.add_parser(name).add_argument('email')
    for name in ('assign', 'unassign'):
        command = commands.add_parser(name)
        command.add_argument('staff_email')
        command.add_argument('user_email')
    audit = commands.add_parser('audit')
    audit.add_argument('--limit', type=int, default=100)
    args = parser.parse_args()

    with SessionLocal() as session:
        if args.command == 'audit':
            for event in session.scalars(select(AuditEvent).order_by(AuditEvent.id.desc()).limit(max(1, min(args.limit, 1000)))):
                print(json.dumps({'id': event.id, 'actor_id': event.actor_id, 'subject_id': event.subject_id,
                                  'resource_id': event.resource_id, 'action': event.action,
                                  'created_at': event.created_at.isoformat() + 'Z'}))
        elif args.command == 'create':
            email = str(TypeAdapter(EmailStr).validate_python(args.email)).lower()
            if user_by_email(session, email):
                raise SystemExit('Email already exists.')
            name = input('Staff name: ').strip()
            password = getpass('Staff password (12 to 128 characters): ')
            if not 2 <= len(name) <= 100 or not 12 <= len(password) <= 128:
                raise SystemExit('Enter a valid name and password.')
            if getpass('Confirm password: ') != password:
                raise SystemExit('Passwords do not match.')
            session.add(User(email=email, name=name, password=password_hash.hash(password), role='staff'))
            session.commit()
            print('Staff account created. Enroll an authenticator before signing in.')
        elif args.command == 'enroll':
            account = user_by_email(session, args.email)
            if not account or account.role not in PRIVILEGED_ROLES:
                raise SystemExit('No staff or Super Admin account found.')
            secret = base64.b32encode(secrets.token_bytes(20)).decode()
            print('In a private terminal, add this setup key to your authenticator app as a time-based account:')
            print(secret)
            counter = matched_counter(secret, getpass('Current six-digit code: ').strip())
            if counter is None:
                raise SystemExit('Code did not match. No enrollment changes saved.')
            session.execute(update(User).where(User.id == account.id).values(role=account.role))
            session.merge(StaffAuthenticator(user_id=account.id, secret=secret, last_counter=counter))
            revoke_sessions(session, account.id)
            session.commit()
            print('Authenticator enrolled. Existing sessions were signed out. Sign in with the next code.')
        else:
            staff = user_by_email(session, args.staff_email)
            subject = user_by_email(session, args.user_email)
            if not staff or staff.role != 'staff' or not subject or subject.role != 'user':
                raise SystemExit('Provide a care staff email and a regular user email.')
            assignment = session.get(CareAssignment, (staff.id, subject.id))
            if args.command == 'assign' and not assignment:
                session.add(CareAssignment(staff_id=staff.id, user_id=subject.id))
            elif args.command == 'unassign' and assignment:
                session.delete(assignment)
            session.commit()
            print('Assignment updated.')


if __name__ == '__main__':
    main()
