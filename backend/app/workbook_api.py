from app.numeric_validation import whole_number
"""HTTP endpoints for direct workbook records."""
import csv
import io
import json
import uuid
from collections import Counter
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import JSONResponse
from pydantic import field_validator, BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select, func, or_
from sqlalchemy.exc import IntegrityError

from app import email_verification, security
from app import workbook_store as store

from app.baseline import ProfileInput

class AssessmentInput(BaseModel):
    validate_numbers = field_validator('isi_score', 'ess_score', 'chronotype_score', mode='before')(whole_number)
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    assessment_date: date
    assessment_period_start: date
    assessment_period_end: date
    isi_score: int | None = Field(default=None, ge=0, le=28)
    ess_score: int | None = Field(default=None, ge=0, le=24)
    chronotype_score: float | None = None
    remarks: str = Field(default='', max_length=2000)

    @model_validator(mode='after')
    def check_dates(self):
        if not self.assessment_period_start <= self.assessment_period_end <= self.assessment_date <= date.today():
            raise ValueError('Use a valid assessment period ending on or before the assessment date; future dates are not allowed.')
        if self.isi_score is None and self.ess_score is None and self.chronotype_score is None:
            raise ValueError('Enter at least one completed assessment score.')
        return self

def install(app):
    from app.main import (User, SleepLog, Report, Consent, PendingEmailVerification, AuditEvent, SessionLocal, db, current_user, admin,
                          Registration, LogInput, ReportInput, care_staff, password_hash, set_session, public_user, authenticated_user, email_verification_required, privacy_required)
    from app.privacy import validate_version
    from app.inference import analyze_csv, ModelUnavailable, ModelBusy

    @app.exception_handler(store.WorkbookError)
    async def workbook_error(request, exc):
        return JSONResponse(status_code=503, content={'detail': str(exc)})

    @app.on_event('startup')
    def migrate_workbook():
        # Fail explicitly at startup if the configured workbook is missing/corrupt.
        with SessionLocal() as session:
            store.migrate_existing(session, User, SleepLog, Report)

    router = APIRouter()

    @router.post('/api/auth/register', status_code=201)
    def register(data: Registration, response: Response, session=Depends(db)):
        validate_version(data.notice_version)
        email = str(data.email).lower()
        if session.scalar(select(User).where(User.email == email)):
            raise HTTPException(409, 'An account with this email already exists.')
        if len(data.name.strip()) < 2:
            raise HTTPException(422, 'Please enter your name.')
        user = User(name=data.name.strip(), email=email, password=password_hash.hash(data.password), role='user')
        session.add(user)
        token = email_verification.new_token()
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        try:
            session.flush()
            store.ensure_account(user, onboarding_required=True)
            session.add(Consent(user_id=user.id, notice_version=data.notice_version))
            session.add(PendingEmailVerification(
                user_id=user.id, token_hash=email_verification.token_hash(token),
                expires_at=now + email_verification.LINK_LIFETIME, sent_at=now,
            ))
            session.commit()
        except IntegrityError:
            session.rollback()
            raise HTTPException(409, 'An account with this email already exists.')
        set_session(response, user, session)
        sent = email_verification.send_link(email, token)
        return public_user(user, session) | {'verification_email_sent': sent}

    @router.get('/api/profile')
    def profile(user=Depends(authenticated_user)):
        store.ensure_account(user)
        with store.transaction() as book:
            return next(r for r in store.rows(book, 'Users_Baseline') if r['user_id'] == user.id)

    @router.put('/api/profile')
    def save_profile(data: ProfileInput, user=Depends(authenticated_user), session=Depends(db)):
        values = data.model_dump(mode='json', exclude={'baseline_confirmed'})
        values['name']=data.name if data.name is not None else user.name
        from app.baseline import VERSION
        values['baseline_version'] = VERSION if data.baseline_confirmed else None
        values['baseline_completed_at'] = datetime.now(timezone.utc).isoformat() if data.baseline_confirmed else None
        if data.birthdate:
            today = date.today()
            values['age'] = today.year - data.birthdate.year - ((today.month, today.day) < (data.birthdate.month, data.birthdate.day))
        values['bmi'] = round(data.weight_kg / (data.height_cm / 100) ** 2, 2) if data.weight_kg and data.height_cm else None
        store.ensure_account(user)
        with store.transaction(write=True) as book:
            old=next((r for r in store.rows(book,'Users_Baseline') if r.get('user_id')==user.id),{})
            if old.get('baseline_completed_at'):
                supplied=data.model_dump(mode='json')
                for key in data.model_fields_set-{'work_schedule','baseline_confirmed'}:
                    previous=store.as_date(old.get(key)) if key=='birthdate' else old.get(key)
                    if supplied[key]!=previous:
                        raise HTTPException(409,'Baseline profile is already saved. Only work schedule can be changed.')
                values=old | ({'work_schedule':data.work_schedule} if 'work_schedule' in data.model_fields_set else {})
            store.upsert(book, 'Users_Baseline', values | {'user_id': user.id}, ['user_id'])
        if user.name != values['name']:
            user.name=values['name']
            session.commit()
        return values | {'user_id': user.id}

    @router.get('/api/assessments')
    def assessments(user=Depends(current_user)):
        with store.transaction() as book:
            result = [r for r in store.rows(book, 'Assessment_Records') if r['user_id'] == user.id]
        return sorted(result, key=lambda r: store.as_date(r['assessment_date']), reverse=True)

    @router.put('/api/assessments')
    def save_assessment(data: AssessmentInput, user=Depends(current_user)):
        values = data.model_dump(mode='json') | {'user_id': user.id}
        keys = ['user_id', 'assessment_date', 'assessment_period_start', 'assessment_period_end']
        with store.transaction(write=True) as book:
            old = next((r for r in store.rows(book, 'Assessment_Records')
                        if r.get('record_type') != 'questionnaire' and all(store.as_date(r[k]) == values[k] for k in keys)), None)
            values['assessment_id'] = old['assessment_id'] if old else store.next_id(book, 'Assessment_Records', 'assessment_id')
            store.upsert(book, 'Assessment_Records', values, ['assessment_id'])
        return values

    @router.get('/api/monitoring')
    def monitoring(user=Depends(current_user)):
        from app.monitoring import status
        return status(user.id)

    @router.get('/api/logs')
    def logs(user=Depends(current_user), limit: int = Query(30, ge=1, le=100), offset: int = Query(0, ge=0)):
        return store.logs_for(user.id)[offset:offset + limit]

    @router.put('/api/logs')
    def save_log(data: LogInput, user=Depends(current_user), session=Depends(db)):
        from app.questionnaires import manila_today
        if data.date != manila_today():
            raise HTTPException(422, 'Sleep logs can only be added or edited for today (Asia/Manila). Past logs are read-only.')
        saved=store.save_log(user.id, data)
        return saved | {'prediction_status': automatic_prediction(user, session)}

    @router.post('/api/monitoring/predict')
    def retry_milestone(user=Depends(current_user),session=Depends(db)):
        return automatic_prediction(user,session)

    def report_json(book, row, session):
        owner = session.get(User, row['user_id'])
        entries = sorted((r for r in store.rows(book, 'Report_Entries') if r['report_id'] == row['id']), key=lambda r: r['entry_index'])
        return row | {'name': owner.name if owner else 'Unavailable',
                      'snapshot': [json.loads(r['snapshot']) for r in entries]}

    @router.post('/api/reports', status_code=201)
    def submit_report(data: ReportInput, user=Depends(current_user), session=Depends(db)):
        cutoff = (date.today() - timedelta(days=data.period - 1)).isoformat()
        with store.transaction(write=True) as book:
            snapshot = sorted([store.log_record(r) for r in store.rows(book, 'Daily_Sleep_Logs')
                              if r['user_id'] == user.id and store.as_date(r['log_date']) >= cutoff],
                              key=lambda r: r['date'])
            if not snapshot:
                raise HTTPException(400, 'Add a sleep log in this period before submitting a report.')
            record = dict(id=store.next_id(book, 'Submitted_Reports', 'id'), user_id=user.id,
                          submitted=datetime.now(timezone.utc).isoformat(), period=data.period, status='Submitted')
            store.upsert(book, 'Submitted_Reports', record, ['id'])
            for index, entry in enumerate(snapshot):
                store.upsert(book, 'Report_Entries', dict(report_id=record['id'], entry_index=index, snapshot=json.dumps(entry)),
                             ['report_id', 'entry_index'])
            result = report_json(book, record, session)
        return result

    @router.get('/api/reports')
    def reports(response: Response, user=Depends(current_user), session=Depends(db),
                limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0)):
        scoped_ids = None
        if user.role == 'staff':
            scoped_ids = set(session.scalars(security.scope_users(select(User.id).where(User.role == 'user'), user)))
        with store.transaction() as book:
            records = store.rows(book, 'Submitted_Reports')
            if scoped_ids is not None:
                records = [r for r in records if r['user_id'] in scoped_ids]
            elif user.role != 'admin':
                records = [r for r in records if r['user_id'] == user.id]
            records.sort(key=lambda r: r['id'], reverse=True)
            response.headers['X-Total-Count'] = str(len(records))
            page = records[offset:offset + limit]
            result = [report_json(book, r, session) for r in page]
        if user.role in security.PRIVILEGED_ROLES:
            session.add_all(AuditEvent(actor_id=user.id, action='report.read',
                                       subject_id=r['user_id'], resource_id=r['id']) for r in page)
            session.commit()
        return result

    @router.put('/api/admin/reports/{report_id}/review')
    def review(report_id: int, user=Depends(care_staff), session=Depends(db)):
        with store.transaction() as book:
            record = next((r for r in store.rows(book, 'Submitted_Reports') if r['id'] == report_id), None)
        if not record or not session.scalar(security.scope_users(
            select(User.id).where(User.id == record['user_id'], User.role == 'user'), user,
        )):
            raise HTTPException(404, 'Report not found.')
        subject_id = record['user_id']
        security.record_audit(session, user, 'report.review_requested', (subject_id,), report_id)
        with store.transaction(write=True) as book:
            record = next((r for r in store.rows(book, 'Submitted_Reports')
                           if r['id'] == report_id and r['user_id'] == subject_id), None)
            if not record or not session.scalar(security.scope_users(
                select(User.id).where(User.id == subject_id, User.role == 'user'), user,
            )):
                raise HTTPException(404, 'Report not found.')
            record['status'] = 'Reviewed'
            store.upsert(book, 'Submitted_Reports', record, ['id'])
            result = report_json(book, record, session)
        security.record_audit(session, user, 'report.reviewed', (subject_id,), report_id)
        return result

    @router.get('/api/admin/users')
    def users(response: Response, user=Depends(care_staff), session=Depends(db),
              limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0), search: str = Query('', max_length=100)):
        query = security.scope_users(select(User).where(User.role == 'user'), user)
        if search.strip():
            query = query.where(or_(User.name.icontains(search.strip(), autoescape=True), User.email.icontains(search.strip(), autoescape=True)))
        response.headers['X-Total-Count'] = str(session.scalar(select(func.count()).select_from(query.subquery())))
        accounts = list(session.scalars(query.order_by(User.id.desc()).offset(offset).limit(limit)))
        counts = Counter(r['user_id'] for r in store.logs_for())
        result = [public_user(account, session) | {'log_count': counts[account.id], 'logs': []} for account in accounts]
        security.record_audit(session, user, 'user.directory_read', (account.id for account in accounts))
        return result

    @router.get('/api/admin/users/{user_id}/logs')
    def user_logs(user_id: int, user=Depends(care_staff), session=Depends(db)):
        if not session.scalar(security.scope_users(select(User.id).where(User.id == user_id, User.role == 'user'), user)):
            raise HTTPException(404, 'User not found.')
        cutoff = (date.today() - timedelta(days=29)).isoformat()
        result = [r for r in store.logs_for(user_id) if r['date'] >= cutoff]
        security.record_audit(session, user, 'sleep_log.read', (user_id,))
        return result

    @router.get('/api/admin/summary')
    def summary(user=Depends(care_staff), session=Depends(db)):
        ids = set(session.scalars(security.scope_users(select(User.id).where(User.role == 'user'), user)))
        with store.transaction() as book:
            reports = [r for r in store.rows(book, 'Submitted_Reports') if r['user_id'] in ids]
            logs = sum(r['user_id'] in ids for r in store.rows(book, 'Daily_Sleep_Logs'))
            result = {'users': len(ids), 'logs': logs, 'reports': len(reports),
                      'pending': sum(r['status'] == 'Submitted' for r in reports)}
        security.record_audit(session, user, 'care_summary.read')
        return result

    class ModelDataset(BaseModel):
        csv_text: str = Field(min_length=1, max_length=2_000_000)
        user_id: int | None = None

    @router.post('/api/admin/analysis/predict')
    def analyze_dataset(data: ModelDataset, user=Depends(admin), session=Depends(db)):
        return run_analysis(data, user, session)

    def run_analysis(data, user, session, evidence=None):
        if data.user_id is not None:
            subject = session.get(User, data.user_id)
            if subject is None:
                raise HTTPException(422, 'Selected user does not exist.')
            if email_verification_required(subject, session):
                raise HTTPException(403, 'The selected user must verify their email before predictions can run.')
            if privacy_required(subject, session):
                raise HTTPException(403, 'The selected user must consent before predictions can run.')
        security.record_audit(session, user, 'prediction.inputs_read', (data.user_id,))
        from app.questionnaires import latest_completed, summary as assessment_summary
        supporting = None
        supporting_baseline = None
        effective_csv = data.csv_text
        try:
            original_inputs = list(csv.DictReader(io.StringIO(data.csv_text.lstrip('\ufeff'), newline=''), strict=True))
        except csv.Error:
            raise HTTPException(422, 'Invalid CSV formatting. Export the worksheet as CSV UTF-8 and try again.')
        if data.user_id is not None:
            with store.transaction() as book:
                supporting = assessment_summary(latest_completed(book, data.user_id))
                from app.baseline import complete, snapshot
                baseline = next((r for r in store.rows(book, 'Users_Baseline') if r.get('user_id') == data.user_id), None)
                if not complete(baseline):
                    raise HTTPException(422, 'This user must complete and confirm their baseline profile before a linked prediction.')
                supporting_baseline = snapshot(baseline)
            if supporting and supporting['renewal_required']:
                raise HTTPException(422, 'Monthly ESS and ISI renewal is due. The user must complete both questionnaires before prediction.')
            if supporting is None:
                raise HTTPException(422, 'This user must complete the ESS and ISI questionnaires before a linked prediction.')
            reader = csv.DictReader(io.StringIO(data.csv_text.lstrip('\ufeff'), newline=''))
            columns = reader.fieldnames or []
            if not columns or len(set(columns)) != len(columns) or any(not column.strip() for column in columns):
                raise HTTPException(422, 'Use unique, non-empty CSV column names.')
            if any(None in row or any(value is None for value in row.values()) for row in original_inputs):
                raise HTTPException(422, 'A CSV row does not match the header.')
            if 'epslpscl5c' not in columns:
                columns = columns + ['epslpscl5c']
            output = io.StringIO()
            writer = csv.DictWriter(output, fieldnames=columns)
            writer.writeheader()
            for row in original_inputs:
                writer.writerow(row | {'epslpscl5c': supporting['ess_score']})
            effective_csv = output.getvalue()
        try:
            result = analyze_csv(effective_csv)
        except ValueError as exc:
            raise HTTPException(422, str(exc))
        except ModelUnavailable as exc:
            raise HTTPException(503, str(exc))
        except ModelBusy as exc:
            raise HTTPException(429, str(exc), headers={'Retry-After': '3'})
        from app.inference import load_bundle
        _, features, _, _ = load_bundle()
        inputs = list(csv.DictReader(io.StringIO(effective_csv.lstrip('\ufeff'), newline='')))
        batch = uuid.uuid4().hex
        now = datetime.now(timezone.utc).isoformat()
        with store.transaction(write=True) as book:
            if evidence and evidence.get('milestone_key'):
                existing=next((r for r in store.rows(book,'Prediction_History') if r.get('milestone_key')==evidence['milestone_key']),None)
                if existing:
                    return result | {'saved':True,'batch_id':existing['batch_id'],'supporting_assessment':supporting,'supporting_baseline':supporting_baseline,'input_provenance':evidence}
            for source, prediction in zip(inputs, result['predictions']):
                feature_id = uuid.uuid4().hex
                record = {name: float(source[name]) if source[name].strip() else None for name in features}
                record.update(feature_record_id=feature_id, user_id=data.user_id, feature_date=now,
                              batch_id=batch, source_row=prediction['row'], source_fields_json=json.dumps(original_inputs[prediction['row'] - 1]))
                if supporting:
                    record.update(baseline_snapshot_json=json.dumps(supporting_baseline, default=str), assessment_id=supporting['assessment_id'], ess_score=supporting['ess_score'], isi_score=supporting['isi_score'], assessment_date=supporting['assessment_date'], isi_used_by_model=False)
                if evidence:
                    record['input_provenance_json'] = json.dumps(evidence)
                store.upsert(book, 'Model_Ready_Features', record, ['feature_record_id'])
                probabilities = prediction.get('probabilities', {})
                explanation = prediction.get('explanation') or {}
                factors = explanation.get('factors', [])
                history = dict(prediction_id=uuid.uuid4().hex, user_id=data.user_id,
                               prediction_date=now, predicted_class=prediction['label'], model_version=result['version'],
                               feature_record_id=feature_id, batch_id=batch, source_row=prediction['row'],
                               healthy_probability=probabilities.get('Healthy'),
                               insomnia_probability=probabilities.get('Insomnia'),
                               hypersomnia_risk_probability=probabilities.get('Hypersomnia Risk'),
                               circadian_risk_probability=probabilities.get('Circadian Rhythm Sleep-Wake Disorder Risk'),
                               top_contributing_factor_1=(factors[0].get('text') if len(factors) > 0 else None),
                               top_contributing_factor_2=(factors[1].get('text') if len(factors) > 1 else None),
                               top_contributing_factor_3=(factors[2].get('text') if len(factors) > 2 else None),
                               explanation_json=json.dumps(explanation) if explanation else None)
                if supporting:
                    history.update(baseline_snapshot_json=json.dumps(supporting_baseline, default=str), assessment_id=supporting['assessment_id'], assessment_date=supporting['assessment_date'], ess_score=supporting['ess_score'], isi_score=supporting['isi_score'], isi_band=supporting['isi_band'], ess_used_by_model=True, isi_used_by_model=False)
                if evidence:
                    history['milestone_key']=evidence.get('milestone_key')
                    history['diary_log_count']=len(evidence['log_ids'])
                    history['input_provenance_json'] = json.dumps(evidence)
                    history['monitoring_period_start'] = evidence['period_start']
                    history['monitoring_period_end'] = evidence['period_end']
                store.upsert(book, 'Prediction_History', history, ['prediction_id'])
        return result | {'saved': True, 'batch_id': batch, 'supporting_assessment': supporting, 'supporting_baseline': supporting_baseline, 'input_provenance': evidence}

    def automatic_prediction(user, session):
        from app.monitoring import status
        from app.workbook_features import build_user_features
        from app.inference import load_bundle
        try:
            progress=status(user.id)
            if not progress['ready']:
                return {'state':'collecting','message':f"{progress['valid_log_count']} valid logged days; 14 needed for the first prediction."}
            milestone=30 if progress['valid_log_count']>=30 else 14
            key=f"{user.id}:{progress['period_start']}:{milestone}"
            with store.transaction() as book:
                existing=next((r for r in store.rows(book,'Prediction_History') if r.get('milestone_key')==key),None)
            if existing:
                return {'state':'complete','milestone':milestone,'message':f'{milestone}-log prediction is available on your Predictions page.'}
            _,features,_,_=load_bundle()
            csv_text,evidence=build_user_features(user.id,features)
            evidence['milestone_key']=key
            run_analysis(ModelDataset(csv_text=csv_text,user_id=user.id),user,session,evidence)
            return {'state':'complete','milestone':milestone,'message':f'{milestone}-log prediction saved. View it on your Predictions page.'}
        except (ValueError,ModelUnavailable,ModelBusy,store.WorkbookError,HTTPException) as exc:
            return {'state':'blocked','message':getattr(exc,'detail',str(exc))}

    @router.post('/api/admin/analysis/users/{user_id}/predict')
    def analyze_saved_user(user_id: int, user=Depends(admin), session=Depends(db)):
        from app.workbook_features import build_user_features
        from app.inference import load_bundle
        subject = session.get(User, user_id)
        if subject is None:
            raise HTTPException(404, 'User not found.')
        if email_verification_required(subject, session):
            raise HTTPException(403, 'The selected user must verify their email before predictions can run.')
        if privacy_required(subject, session):
            raise HTTPException(403, 'The selected user must consent before predictions can run.')
        security.record_audit(session, user, 'prediction.diary_read', (user_id,))
        try:
            _, features, _, _ = load_bundle()
            csv_text, evidence = build_user_features(user_id, features)
        except ValueError as exc:
            raise HTTPException(422, str(exc))
        except ModelUnavailable as exc:
            raise HTTPException(503, str(exc))
        return run_analysis(ModelDataset(csv_text=csv_text, user_id=user_id), user, session, evidence)

    class WorkbookDataset(BaseModel):
        workbook_base64: str = Field(min_length=1, max_length=13_333_336)
        user_id: int | None = None

    @router.post('/api/admin/analysis/workbook')
    def analyze_workbook(data: WorkbookDataset, user=Depends(admin), session=Depends(db)):
        from app.workbook_upload import workbook_csv
        try:
            csv_text = workbook_csv(data.workbook_base64, data.user_id)
        except ValueError as exc:
            if ('no rows for this selection' in str(exc) or 'Rebuild diary-derived' in str(exc)) and data.user_id is not None:
                return analyze_saved_user(data.user_id, user, session)
            raise HTTPException(422, str(exc))
        return analyze_dataset(ModelDataset(csv_text=csv_text, user_id=data.user_id), user, session)

    @router.get('/api/predictions')
    def predictions(user=Depends(current_user)):
        with store.transaction() as book:
            rows = [r for r in store.rows(book, 'Prediction_History') if r.get('user_id') == user.id]
            features = {r.get('feature_record_id'): r for r in store.rows(book, 'Model_Ready_Features')
                        if r.get('user_id') == user.id}
            diary_logs = {str(r.get('log_id')): r for r in store.rows(book, 'Daily_Sleep_Logs')
                          if r.get('user_id') == user.id}
        labels = {
            'sleepage5c': 'Age', 'gender1': 'Gender code', 'race1c': 'Race/ethnicity code',
            'bmi5c': 'BMI', 'smkstat5': 'Smoking history code', 'cursmk5': 'Current smoking code',
            'wrksched5': 'Work schedule code', 'extrahrs5': 'Extra work-days value',
            'nap5': 'Nap-frequency code', 'epslpscl5c': 'ESS total', 'hoostmeq5c': 'Modified MEQ total',
            'trbleslpng5': 'Difficulty falling asleep', 'wakeup5': 'Waking during the night',
            'wakeearly5': 'Waking earlier than planned', 'sleepy5': 'Excessive daytime sleepiness',
            'tired5': 'Feeling after waking', 'bedtmwkday5c_minutes': 'Weekday bedtime',
            'bedtmwkend5c_minutes': 'Weekend bedtime', 'waketmwkday5c_minutes': 'Weekday wake-up time',
            'waketmwkend5c_minutes': 'Weekend wake-up time', 'weekday_sleep_hours': 'Weekday average sleep duration',
            'weekend_sleep_hours': 'Weekend average sleep duration', 'average_sleep_duration': 'Average sleep duration',
            'sleep_duration_difference': 'Sleep-duration difference', 'bedtime_shift_minutes': 'Bedtime shift',
            'wake_time_shift_minutes': 'Wake-time shift', 'maximum_schedule_shift': 'Maximum schedule shift',
            'social_jetlag_minutes': 'Average bedtime/wake-time shift', 'weekday_sleep_midpoint': 'Weekday sleep midpoint',
            'weekend_sleep_midpoint': 'Weekend sleep midpoint', 'sleep_midpoint_shift': 'Sleep-midpoint shift'
        }
        probability_keys = {'Healthy': 'healthy_probability', 'Insomnia': 'insomnia_probability',
                            'Hypersomnia Risk': 'hypersomnia_risk_probability',
                            'Circadian Rhythm Sleep-Wake Disorder Risk': 'circadian_risk_probability'}
        for row in rows:
            feature = features.get(row.get('feature_record_id'))
            probability = row.get(probability_keys.get(row.get('predicted_class'), ''))
            provenance = {}
            try:
                provenance = json.loads(row.get('input_provenance_json') or '{}')
            except (TypeError, ValueError):
                pass
            ebm_explanation = {}
            try:
                ebm_explanation = json.loads(row.get('explanation_json') or '{}')
            except (TypeError, ValueError):
                pass
            def number(name, digits=2):
                value = feature.get(name) if feature else None
                return 'not recorded' if value is None else f'{float(value):.{digits}f}'
            period = provenance.get('period_start') or row.get('monitoring_period_start') or 'the recorded period'
            period_end = provenance.get('period_end') or row.get('monitoring_period_end') or 'the recorded period'
            logs = row.get('diary_log_count') or len(provenance.get('log_ids', [])) or 'the saved dataset'
            diary_times = [
                {'date': log.get('log_date'), 'bedtime': log.get('bedtime'), 'wake_time': log.get('wake_time')}
                for log_id in provenance.get('log_ids', [])
                if (log := diary_logs.get(str(log_id))) and log.get('bedtime') and log.get('wake_time')
            ]
            ess = row.get('ess_score')
            isi = row.get('isi_score')
            chance = 'not available' if probability is None else f'{float(probability) * 100:.1f}%'
            duration_difference = float(feature.get('sleep_duration_difference') or 0) if feature else 0
            bedtime_shift = float(feature.get('bedtime_shift_minutes') or 0) if feature else 0
            wake_shift = float(feature.get('wake_time_shift_minutes') or 0) if feature else 0
            midpoint_shift = float(feature.get('sleep_midpoint_shift') or 0) if feature else 0
            inconsistent = duration_difference >= 0.5 or bedtime_shift >= 30 or wake_shift >= 30 or midpoint_shift >= 30
            pattern = 'a non-consistent sleeping pattern' if inconsistent else 'a fairly consistent sleeping pattern'
            average_sleep = float(feature.get('average_sleep_duration') or 0) if feature else 0
            if average_sleep and average_sleep < 7:
                duration_note = 'Your average estimated sleep was below 7 hours.'
            elif average_sleep and average_sleep > 9:
                duration_note = 'Your average estimated sleep was above 9 hours.'
            else:
                duration_note = f'Your average estimated sleep was {number("average_sleep_duration")} hours.'
            pattern_details = []
            if duration_difference >= 0.5:
                pattern_details.append(f'weekday and weekend sleep duration differed by {number("sleep_duration_difference")} hours')
            if bedtime_shift >= 30:
                pattern_details.append(f'bedtime shifted by {number("bedtime_shift_minutes")} minutes')
            if wake_shift >= 30:
                pattern_details.append(f'wake time shifted by {number("wake_time_shift_minutes")} minutes')
            if midpoint_shift >= 30:
                pattern_details.append(f'sleep midpoint shifted by {number("sleep_midpoint_shift")} minutes')
            detail_sentence = ('The system also noticed ' + ', '.join(pattern_details) + '.') if pattern_details else 'Your bedtime, wake time, and sleep duration were relatively similar across the recorded days.'
            summary = (
                f'The system noticed that during the {logs} days you logged, you had {pattern}. '
                f'{duration_note} {detail_sentence} '
                f'Your daytime sleepiness questionnaire score was {ess if ess is not None else "not recorded"}, and your sleep-difficulty questionnaire score was {isi if isi is not None else "not recorded"}. '
                f'The system also looked at your age, body measurements, profile and lifestyle answers, sleep symptoms, morning/evening preference, and the sleep pattern shown by your logs. '
                f'When all of this was considered together, the closest result was {row.get("predicted_class")} ({chance}). '
                f'Use this result as a guide to discuss your sleep with a specialist. It is not a diagnosis.'
            )
            row['explanation'] = {
                'predicted_class': row.get('predicted_class'),
                'winning_probability': probability,
                'model_pipeline': 'The system combines the saved profile, questionnaire answers, and sleep-log patterns.',
                'diary_log_count': row.get('diary_log_count'),
                'diary_period': [row.get('monitoring_period_start'), row.get('monitoring_period_end')],
                'summary': summary,
                'ess_role': 'ESS total is a direct model input.',
                'isi_role': 'ISI total is supporting assessment information; it is not a classifier feature.',
                'model_features': [
                    {'label': labels[name], 'name': name, 'value': feature.get(name)}
                    for name in labels if feature and feature.get(name) is not None
                ],
                'source_log_ids': provenance.get('log_ids', []),
                'diary_times': diary_times,
                'limitation': 'This is an input-based explanation of the saved model snapshot, not a causal medical explanation. The model does not prove that any single input caused the result.'
            }
            if ebm_explanation:
                row['explanation']['ebm_method'] = ebm_explanation.get('method')
                row['explanation']['ebm_factors'] = ebm_explanation.get('factors', [])
                row['explanation']['ebm_summary'] = ebm_explanation.get('summary', '')
        return rows

    app.include_router(router)
    from app.model_inputs import install as install_model_inputs
    install_model_inputs(app)
    from app.specialist_report import install as install_specialist_report
    install_specialist_report(app)

