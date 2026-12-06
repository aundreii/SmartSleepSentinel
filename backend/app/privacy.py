"""Versioned privacy notice, consent and data-rights request workflow."""

import os
from datetime import datetime, timezone
from typing import Literal

from fastapi import Depends, HTTPException, Query
from pydantic import BaseModel, Field, StrictBool, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

VERSION = '2'
CONSENT_TEXT = (
    'I consent to the collection and use of my health and demographic information '
    'for my sleep diary, assessments, experimental predictions and reports as described above.'
)


def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def notice():
    controller = os.getenv('PRIVACY_CONTROLLER') or 'The organization operating this Smart Sleep Sentinel workspace'
    contact = os.getenv('PRIVACY_CONTACT_EMAIL')
    backup_retention = os.getenv('PRIVACY_BACKUP_RETENTION') or 'This deployment has not published a backup expiry schedule.'
    return {
        'version': VERSION,
        'consent_text': CONSENT_TEXT,
        'sections': [
            {'title': 'Who handles your information', 'text': f'{controller} is responsible for handling your information. Use Account → Privacy and data rights to contact the workspace operator through a privacy request.' + (f' You can also email {contact}.' if contact else '')},
            {'title': 'Account and requests', 'text': 'We use your name, email, password hash, session records, and email verification and recovery records to provide and secure the account you request. We use your request details and related records to verify and respond to privacy requests.'},
            {'title': 'Sleep and demographic information', 'text': 'With your consent, we process your age or birthdate, gender, race or ethnicity response, height, weight, lifestyle and work patterns, sleep diary and notes, questionnaire answers and scores, and related records. We use them to track sleep, calculate assessments, generate experimental predictions and prepare reports you can review or share.'},
            {'title': 'Automated predictions', 'text': 'The model uses relevant diary summaries, questionnaire answers and scores, and demographic and lifestyle inputs to estimate sleep-pattern categories. It runs when eligible milestones are reached or when an authorized Super Admin runs an analysis. Results can be inaccurate and are intended for discussion with a healthcare professional. You can withhold your race or ethnicity, which permits diary access and prevents the diary model from running.'},
            {'title': 'Who can access it', 'text': 'You can view your records. Authorized Super Admins can view user records and submitted reports and run analyses. Care staff can view diaries and submitted reports for users assigned to them. The workspace records who accessed these records and who reviewed reports. The operator stores account and privacy records in its database and sleep records in a connected workbook. If you download and share a specialist report, the recipient gets a copy you control.'},
            {'title': 'How long we keep it', 'text': 'The app currently keeps account and sleep records while your account is open and has no automatic expiry. The operator reviews deletion requests for the live database, workbook, report snapshots and backups. Records may need to be retained where legally required. ' + backup_retention},
            {'title': 'Your choices and rights', 'text': 'You can request a copy, correction or deletion of your information, object to processing, or ask to withdraw consent. Use Account → Privacy and data rights, which is also available before setting up your diary. We may verify your identity before acting. If Philippine law applies, you can also lodge a complaint with the National Privacy Commission.'},
        ],
    }


class ConsentInput(BaseModel):
    notice_version: str = Field(max_length=32)
    health_consent: StrictBool

    @field_validator('health_consent')
    @classmethod
    def require_consent(cls, value):
        if not value:
            raise ValueError('Consent is required to use sleep features.')
        return value


class RequestInput(BaseModel):
    kind: Literal['access', 'correction', 'deletion', 'withdrawal', 'objection']
    details: str = Field(default='', max_length=2000)


class ResolutionInput(BaseModel):
    status: Literal['in_review', 'completed', 'declined']


def install_routes(app):
    from app import security
    from app.main import Consent, PrivacyRequest, User, admin, db, public_user, signed_in_user

    @app.get('/api/privacy/notice')
    def get_notice():
        return notice()

    @app.put('/api/privacy/consent')
    def accept(data: ConsentInput, user=Depends(signed_in_user), session=Depends(db)):
        validate_version(data.notice_version)
        if user.role not in security.PRIVILEGED_ROLES and not session.get(Consent, (user.id, VERSION)):
            session.add(Consent(user_id=user.id, notice_version=VERSION))
            try:
                session.commit()
            except IntegrityError:
                session.rollback()
                if not session.get(Consent, (user.id, VERSION)):
                    raise
        return public_user(user, session)

    def serialize(record):
        return {
            'id': record.id, 'kind': record.kind, 'details': record.details,
            'status': record.status, 'created_at': record.created_at.isoformat() + 'Z',
        }

    @app.get('/api/privacy/requests')
    def own_requests(user=Depends(signed_in_user), session=Depends(db)):
        statement = select(PrivacyRequest).where(PrivacyRequest.user_id == user.id)
        return [serialize(record) for record in session.scalars(statement.order_by(PrivacyRequest.id.desc()))]

    @app.post('/api/privacy/requests', status_code=201)
    def submit(data: RequestInput, user=Depends(signed_in_user), session=Depends(db)):
        record = PrivacyRequest(user_id=user.id, kind=data.kind, details=data.details.strip())
        session.add(record)
        session.commit()
        return serialize(record)

    @app.get('/api/admin/privacy/requests')
    def queue(offset: int = Query(0, ge=0), user=Depends(admin), session=Depends(db)):
        statement = select(PrivacyRequest, User).join(User, User.id == PrivacyRequest.user_id)
        statement = statement.order_by(PrivacyRequest.id.desc()).offset(offset).limit(50)
        records = list(session.execute(statement))
        response = [serialize(record) | {'account': account.email} for record, account in records]
        security.record_audit(session, user, 'privacy_queue.read', (account.id for _, account in records))
        return response

    @app.put('/api/admin/privacy/requests/{request_id}')
    def resolve(request_id: int, data: ResolutionInput, user=Depends(admin), session=Depends(db)):
        record = session.get(PrivacyRequest, request_id)
        if not record:
            raise HTTPException(404, 'Privacy request not found.')
        record.status = data.status
        record.updated_at = utc_now()
        record.updated_by = user.id
        security.record_audit(session, user, 'privacy_request.updated', (record.user_id,), record.id)
        return serialize(record)


def validate_version(version):
    if version != VERSION:
        raise HTTPException(409, 'The privacy notice has changed. Reload it and review the current version.')
