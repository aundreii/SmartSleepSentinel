from app.numeric_validation import whole_number
import os
import secrets
from pathlib import Path
from datetime import date, datetime, timedelta, timezone
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Request, Response, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import field_validator, BaseModel, EmailStr, Field, model_validator
from pwdlib import PasswordHash
from sqlalchemy import JSON, Date, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint, create_engine, select, update, func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker
from app import email_verification, privacy, security

DATABASE_URL = os.getenv('DATABASE_URL', 'sqlite:///' + (Path(__file__).resolve().parents[1] / 'sleep.db').as_posix())
engine = create_engine(DATABASE_URL, pool_pre_ping=True, connect_args={'check_same_thread': False, 'timeout': 30} if DATABASE_URL.startswith('sqlite') else {})
SessionLocal = sessionmaker(engine)
password_hash = PasswordHash.recommended()
PRODUCTION = os.getenv('APP_ENV', 'development').lower() == 'production'
SECURE = PRODUCTION or os.getenv('COOKIE_SECURE', 'false').lower() == 'true'
ALLOWED_ORIGINS = [origin.strip().rstrip('/') for origin in os.getenv(
    'ALLOWED_ORIGINS',
    'http://127.0.0.1:5173,http://localhost:5173,http://127.0.0.1:5174,http://localhost:5174',
).split(',') if origin.strip()]

if PRODUCTION:
    from urllib.parse import urlsplit

    public_origin = os.getenv('APP_PUBLIC_ORIGIN', '').rstrip('/')
    public_url = urlsplit(public_origin)
    if (
        public_url.scheme != 'https' or not public_url.hostname
        or public_url.path or public_url.query or public_url.fragment or public_url.username
        or public_origin not in ALLOWED_ORIGINS
        or any(urlsplit(origin).scheme != 'https' for origin in ALLOWED_ORIGINS)
    ):
        raise RuntimeError('Production requires an HTTPS APP_PUBLIC_ORIGIN and HTTPS ALLOWED_ORIGINS.')
    if not all(os.getenv(key) for key in ('SMTP_HOST', 'SMTP_FROM')):
        raise RuntimeError('Production requires SMTP_HOST and SMTP_FROM for verification and recovery.')
    if os.getenv('SMTP_USERNAME') and not os.getenv('SMTP_PASSWORD'):
        raise RuntimeError('SMTP_PASSWORD is required with SMTP_USERNAME.')


class Base(DeclarativeBase): pass

class User(Base):
    __tablename__ = 'users'
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default='user')

class PendingEmailVerification(Base):
    __tablename__ = 'pending_email_verifications'
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime]
    sent_at: Mapped[datetime]

class VerifiedEmail(Base):
    __tablename__ = 'verified_emails'
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), primary_key=True)
    email: Mapped[str] = mapped_column(String(254))
    verified_at: Mapped[datetime]

class LoginSession(Base):
    __tablename__ = 'sessions'
    token: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'))
    expires: Mapped[datetime] = mapped_column(DateTime)

class SleepLog(Base):
    __tablename__ = 'sleep_logs'
    __table_args__ = (UniqueConstraint('user_id', 'date', name='uq_user_sleep_date'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), index=True)
    date: Mapped[date] = mapped_column(Date)
    bedtime: Mapped[str] = mapped_column(String(5))
    wake_time: Mapped[str] = mapped_column(String(5))
    latency: Mapped[int] = mapped_column(Integer)
    awakenings: Mapped[int] = mapped_column(Integer)
    quality: Mapped[int] = mapped_column(Integer)
    sleepiness: Mapped[int] = mapped_column(Integer)
    naps: Mapped[int] = mapped_column(Integer)
    caffeine: Mapped[int] = mapped_column(Integer)
    notes: Mapped[str] = mapped_column(String(2000))
    duration: Mapped[float] = mapped_column(Float)

class Report(Base):
    __tablename__ = 'reports'
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'))
    submitted: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None))
    period: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default='Submitted')
    snapshot: Mapped[list] = mapped_column(JSON)

class Consent(Base):
    __tablename__ = 'privacy_consents'
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), primary_key=True)
    notice_version: Mapped[str] = mapped_column(String(32), primary_key=True)
    accepted_at: Mapped[datetime] = mapped_column(default=privacy.utc_now)
    notice_snapshot: Mapped[dict] = mapped_column(JSON, default=privacy.notice)

class PrivacyRequest(Base):
    __tablename__ = 'privacy_requests'
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), index=True)
    kind: Mapped[str] = mapped_column(String(20))
    details: Mapped[str] = mapped_column(String(2000))
    status: Mapped[str] = mapped_column(String(20), default='submitted')
    created_at: Mapped[datetime] = mapped_column(default=privacy.utc_now)
    updated_at: Mapped[datetime | None]
    updated_by: Mapped[int | None] = mapped_column(ForeignKey('users.id'))

class AuthAttempt(Base):
    __tablename__ = 'auth_attempts'
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    window: Mapped[int] = mapped_column(index=True)
    count: Mapped[int]

class StaffAuthenticator(Base):
    __tablename__ = 'staff_authenticators'
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), primary_key=True)
    secret: Mapped[str] = mapped_column(String(32))
    last_counter: Mapped[int]

class CareAssignment(Base):
    __tablename__ = 'care_assignments'
    staff_id: Mapped[int] = mapped_column(ForeignKey('users.id'), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), primary_key=True)

class AuditEvent(Base):
    __tablename__ = 'audit_events'
    id: Mapped[int] = mapped_column(primary_key=True)
    actor_id: Mapped[int] = mapped_column(index=True)
    subject_id: Mapped[int | None]
    resource_id: Mapped[int | None]
    action: Mapped[str] = mapped_column(String(50))
    created_at: Mapped[datetime] = mapped_column(default=privacy.utc_now)

class PasswordReset(Base):
    __tablename__ = 'password_resets'
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id'), index=True)
    email: Mapped[str] = mapped_column(String(254))
    expires_at: Mapped[datetime]

if os.getenv('AUTO_CREATE_TABLES', 'true').lower() == 'true':
    Base.metadata.create_all(engine)
app = FastAPI(title='Smart Sleep Sentinel API', version='1.0.0')
app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS, allow_credentials=True, allow_methods=['GET', 'POST', 'PUT'], allow_headers=['Content-Type'])

@app.middleware('http')
async def protect_origin(request: Request, call_next):
    if PRODUCTION and request.url.scheme != 'https':
        return JSONResponse({'detail': 'HTTPS is required.'}, status_code=400,
                            headers={'Cache-Control': 'no-store'})
    if request.method in ('POST', 'PUT', 'DELETE') and request.headers.get('origin') and request.headers['origin'] not in ALLOWED_ORIGINS:
        return JSONResponse({'detail': 'Please open http://127.0.0.1:5173 to sign in. This website address is not connected to your workspace.'}, status_code=403)
    response = await call_next(request)
    response.headers['Cache-Control'] = 'no-store'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    if PRODUCTION:
        response.headers['Strict-Transport-Security'] = 'max-age=31536000'
    return response

def db():
    with SessionLocal() as session: yield session

def signed_in_user(request: Request, session: Session = Depends(db)):
    raw_token = request.cookies.get('sleep_session', '')
    for role in ('user', *security.PRIVILEGED_ROLES):
        login = session.get(LoginSession, security.session_token_hash(raw_token, role))
        if login and login.expires > privacy.utc_now():
            user = session.get(User, login.user_id)
            if user and user.role == role:
                return user
            break
    raise HTTPException(401, 'Please log in with the credentials required for your role.')

def privacy_required(user, session):
    return user.role not in security.PRIVILEGED_ROLES and session.get(Consent, (user.id, privacy.VERSION)) is None

def email_verification_required(user, session):
    if user.role in security.PRIVILEGED_ROLES:
        return False
    verified = session.get(VerifiedEmail, user.id)
    return verified is None or verified.email != user.email

def authenticated_user(user: User = Depends(signed_in_user), session: Session = Depends(db)):
    if email_verification_required(user, session):
        raise HTTPException(403, 'Verify your email before opening the sleep workspace.')
    if privacy_required(user, session):
        raise HTTPException(403, 'Review the privacy notice and consent before using sleep features.')
    return user

def current_user(user: User = Depends(authenticated_user)):
    from app.questionnaires import required
    if required(user):
        raise HTTPException(428, 'Complete your required setup or monthly ESS/ISI renewal before using your workspace.')
    return user

def care_staff(user: User = Depends(current_user)):
    if user.role not in security.PRIVILEGED_ROLES:
        raise HTTPException(403, 'Care workspace access required.')
    return user

def admin(user: User = Depends(current_user)):
    if user.role != 'admin': raise HTTPException(403, 'Super Admin access required.')
    return user

def public_user(user, session):
    from app.questionnaires import required
    verification_required = email_verification_required(user, session)
    consent_required = privacy_required(user, session)
    return {'id': user.id, 'name': user.name, 'email': user.email, 'role': user.role,
            'email_verification_required': verification_required, 'privacy_required': consent_required,
            'assessment_required': not verification_required and not consent_required and required(user)}
def log_json(log):
    return {key: (getattr(log, key).isoformat() if key == 'date' else getattr(log, key)) for key in ['id', 'date', 'bedtime', 'wake_time', 'latency', 'awakenings', 'quality', 'sleepiness', 'naps', 'caffeine', 'notes', 'duration']}

class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)

class Registration(Credentials, privacy.ConsentInput):
    name: str = Field(min_length=2, max_length=100)
    password: str = Field(min_length=8, max_length=128)

class LoginInput(Credentials):
    mfa_code: str | None = Field(default=None, pattern=r'^[0-9]{6}$')

def set_session(response, user, session):
    token = secrets.token_urlsafe(32)
    privileged = user.role in security.PRIVILEGED_ROLES
    lifetime = timedelta(hours=8) if privileged else timedelta(days=7)
    session.add(LoginSession(
        token=security.session_token_hash(token, user.role), user_id=user.id,
        expires=privacy.utc_now() + lifetime,
    ))
    session.commit()
    response.set_cookie('sleep_session', token, httponly=True, secure=SECURE,
                        samesite='lax', max_age=int(lifetime.total_seconds()))


DUMMY_PASSWORD_HASH = password_hash.hash(secrets.token_urlsafe(32))

@app.post('/api/auth/login')
def login(data: LoginInput, request: Request, response: Response, session: Session = Depends(db)):
    email = str(data.email).lower()
    security.reserve_attempt(session, request, 'login', email)
    user = session.scalar(select(User).where(User.email == email))
    valid_password = password_hash.verify(data.password, user.password if user else DUMMY_PASSWORD_HASH)
    if not user or not valid_password:
        raise HTTPException(401, 'Email or password is incorrect.')
    current = session.execute(update(User).where(
        User.id == user.id, User.password == user.password, User.role == user.role,
    ).values(password=user.password))
    if current.rowcount != 1:
        raise HTTPException(401, 'Email or password is incorrect.')
    if user.role in security.PRIVILEGED_ROLES:
        security.require_mfa(session, user, data.mfa_code)
    set_session(response, user, session)
    return public_user(user, session)

@app.get('/api/auth/me')
def me(user: User = Depends(signed_in_user), session: Session = Depends(db)): return public_user(user, session)

@app.post('/api/auth/logout')
def logout(request: Request, response: Response, session: Session = Depends(db)):
    raw_token = request.cookies.get('sleep_session', '')
    for role in ('user', *security.PRIVILEGED_ROLES):
        login = session.get(LoginSession, security.session_token_hash(raw_token, role))
        if login:
            session.delete(login)
    session.commit()
    response.delete_cookie('sleep_session', secure=SECURE, httponly=True, samesite='lax')
    return {'ok': True}

class LogInput(BaseModel):
    validate_numbers = field_validator('screen_time_before_bed_minutes', 'stress_level', 'alcohol_intake_servings', 'physical_activity_minutes', 'latency', 'awakenings', 'quality', 'sleepiness', 'naps', 'caffeine', mode='before')(whole_number)
    model_config = {"allow_inf_nan": False}
    screen_time_before_bed_minutes: int | None = Field(default=None, ge=0, le=1440)
    stress_level: int | None = Field(default=None, ge=0, le=10)
    alcohol_intake_servings: float | None = Field(default=None, ge=0, le=100)
    physical_activity_minutes: int | None = Field(default=None, ge=0, le=1440)
    date: date
    bedtime: str = Field(pattern=r'^([01]\d|2[0-3]):[0-5]\d$')
    wake_time: str = Field(pattern=r'^([01]\d|2[0-3]):[0-5]\d$')
    latency: int = Field(ge=0, le=600)
    awakenings: int = Field(ge=0, le=50)
    quality: int = Field(ge=1, le=5)
    sleepiness: int = Field(ge=1, le=5)
    naps: int = Field(ge=0, le=600)
    caffeine: int = Field(ge=0, le=20)
    notes: str = Field(default='', max_length=2000)

    @model_validator(mode='after')
    def validate_sleep(self):
        from app.questionnaires import manila_today
        if self.date > manila_today(): raise ValueError('Sleep logs cannot be dated in the future.')
        if self.duration() <= 0: raise ValueError('Time asleep must be greater than zero. Check your times and sleep latency.')
        return self

    def duration(self):
        def minutes(t): return int(t[:2]) * 60 + int(t[3:])
        return round(((minutes(self.wake_time) - minutes(self.bedtime)) % 1440 - self.latency) / 60, 2)



class ReportInput(BaseModel): period: Literal[1, 14, 30]

def report_json(report, session):
    user = session.get(User, report.user_id)
    return {'id': report.id, 'user_id': report.user_id, 'name': user.name if user else 'Unavailable', 'submitted': report.submitted.isoformat() + 'Z', 'period': report.period, 'status': report.status, 'snapshot': report.snapshot}






class DatasetPreview(BaseModel):
    csv_text: str = Field(min_length=1, max_length=500_000)

@app.post('/api/admin/analysis/preview')
def preview_dataset(data: DatasetPreview, user: User = Depends(admin)):
    from app.model_service import preview_csv
    try: return preview_csv(data.csv_text)
    except ValueError as exc: raise HTTPException(422, str(exc))


@app.get('/api/health')
def health():
    from app import inference
    return {'status': 'ok', 'model_connected': inference._bundle is not None}

@app.get('/api/admin/analysis/model')
def analysis_model(user: User = Depends(admin)):
    from app.inference import model_status
    return model_status()

class ModelDataset(BaseModel):
    csv_text: str = Field(min_length=1, max_length=2_000_000)


from app.workbook_api import install as install_workbook_routes
install_workbook_routes(app)

from app.questionnaires import install as install_questionnaires
install_questionnaires(app)
privacy.install_routes(app)

email_verification.install_routes(app)

from app.account_recovery import install_routes as install_recovery_routes
install_recovery_routes(app)
