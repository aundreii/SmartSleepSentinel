import calendar
import json
from datetime import date, datetime, timedelta, timezone
from typing import Annotated
from app import security
from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, StrictInt
from app import workbook_store as store

VERSION = 'ess-isi-pdf-v1'

EssItem = Annotated[StrictInt, Field(ge=0, le=3)]
IsiItem = Annotated[StrictInt, Field(ge=0, le=4)]

class Answers(BaseModel):
    model_config = ConfigDict(extra='forbid')
    ess_answers: list[EssItem] = Field(min_length=8, max_length=8)
    isi_answers: list[IsiItem] = Field(min_length=7, max_length=7)

def isi_band(score):
    if score <= 7: return '0-7: no clinically significant insomnia range'
    if score <= 14: return '8-14: subthreshold range'
    if score <= 21: return '15-21: moderate range'
    return '22-28: severe range'

def latest_completed(book, user_id):
    valid = []
    for row in store.rows(book, 'Assessment_Records'):
        if row.get('user_id') != user_id or row.get('questionnaire_version') != VERSION:
            continue
        try:
            answers = Answers(ess_answers=json.loads(row['ess_answers_json']),
                              isi_answers=json.loads(row['isi_answers_json']))
            if sum(answers.ess_answers) != row.get('ess_score') or sum(answers.isi_answers) != row.get('isi_score'):
                continue
        except (ValueError, TypeError, KeyError):
            continue
        valid.append(row)
    return max(valid, key=lambda r: (str(r.get('completed_at') or ''), r['assessment_id']), default=None)

def manila_today():
    return datetime.now(timezone(timedelta(hours=8))).date()

def renewal_status(row, today=None):
    today = today or manila_today()
    if row is None:
        return {'next_due_date': None, 'renewal_required': False}
    completed = date.fromisoformat(str(store.as_date(row['assessment_date']))[:10])
    year = completed.year + (completed.month == 12)
    month = completed.month % 12 + 1
    due = date(year, month, min(completed.day, calendar.monthrange(year, month)[1]))
    return {'next_due_date': due.isoformat(), 'renewal_required': today >= due}


def setup_status(user):
    from app.baseline import complete
    with store.transaction() as book:
        profile = next((r for r in store.rows(book, 'Users_Baseline') if r.get('user_id') == user.id), {})
        assessment = latest_completed(book, user.id)
        baseline_required = not complete(profile)
        renewal = renewal_status(assessment)
        questionnaire_required = assessment is None or renewal['renewal_required']
        from app.model_inputs import latest, questions_complete
        prediction_questions_required = not questions_complete(latest(book,user.id))
    return {'required': user.role not in security.PRIVILEGED_ROLES and (baseline_required or questionnaire_required or prediction_questions_required),
            'baseline_required': baseline_required, 'questionnaire_required': questionnaire_required,
            'prediction_questions_required':prediction_questions_required,
            'assessment': summary(assessment), **renewal}

def required(user):
    return False if user.role in security.PRIVILEGED_ROLES else setup_status(user)['required']


def summary(row):
    if row is None:
        return None
    return {key: row.get(key) for key in ['assessment_id', 'assessment_date', 'completed_at', 'ess_score',
        'isi_score', 'isi_band', 'questionnaire_version']} | {'ess_used_by_model': True, 'isi_used_by_model': False, **renewal_status(row)}

def install(app):
    from app.main import authenticated_user, admin, db, User
    router = APIRouter()

    @router.get('/api/onboarding/schema')
    def schema(user=Depends(authenticated_user)):
        return SCHEMA

    @router.get('/api/onboarding')
    def status(user=Depends(authenticated_user)):
        return setup_status(user)

    @router.post('/api/onboarding')
    def submit(data: Answers, user=Depends(authenticated_user)):
        today = manila_today()
        with store.transaction(write=True) as book:
            # Repeated submission of identical answers on the same date is idempotent.
            old = latest_completed(book, user.id)
            if old and store.as_date(old.get('assessment_date')) == today.isoformat() and json.loads(old['ess_answers_json']) == data.ess_answers and json.loads(old['isi_answers_json']) == data.isi_answers:
                saved = old
            else:
                saved = {
                    'assessment_id': store.next_id(book, 'Assessment_Records', 'assessment_id'), 'user_id': user.id,
                    'assessment_date': today.isoformat(), 'assessment_period_start': (today - timedelta(days=13)).isoformat(),
                    'assessment_period_end': today.isoformat(), 'ess_score': sum(data.ess_answers), 'isi_score': sum(data.isi_answers),
                    'ess_answers_json': json.dumps(data.ess_answers), 'isi_answers_json': json.dumps(data.isi_answers),
                    'isi_band': isi_band(sum(data.isi_answers)), 'record_type': 'questionnaire',
                    'questionnaire_version': VERSION, 'completed_at': datetime.now(timezone.utc).isoformat(),
                    'ess_recall': 'Usual recent life', 'isi_recall': 'Last two weeks',
                    'remarks': 'Self-reported questionnaire responses; screening information, not a diagnosis.'}
                store.upsert(book, 'Assessment_Records', saved, ['assessment_id'])
        return setup_status(user)
    @router.get('/api/admin/users/{user_id}/assessment')
    def user_assessment(user_id: int, user=Depends(admin), session=Depends(db)):
        from fastapi import HTTPException
        if not session.get(User, user_id):
            raise HTTPException(404, 'User not found.')
        with store.transaction() as book:
            result = {'assessment': summary(latest_completed(book, user_id))}
        security.record_audit(session, user, 'assessment.read', (user_id,))
        return result
    app.include_router(router)

SCHEMA = json.loads("{\"version\":\"ess-isi-pdf-v1\",\"source\":\"Complete Logs of Sleep Disorders-1.pdf, pages 2 and 4\",\"ess\":{\"title\":\"Epworth Sleepiness Scale (ESS)\",\"instructions\":\"Rate your chance of dozing or falling asleep, rather than merely feeling tired. Think about your usual recent life; if a situation has not occurred recently, estimate how it would affect you.\",\"questions\":[\"Reading while seated\",\"Watching television\",\"Being seated and inactive in a public place, such as a theatre or meeting\",\"Riding as a car passenger for one hour without a break\",\"Resting while lying down in the afternoon when circumstances allow\",\"Having a conversation while seated\",\"Sitting quietly after lunch, without alcohol\",\"Being in a car stopped in traffic for several minutes\"],\"options\":[\"0 - No chance of dozing\",\"1 - Slight chance of dozing\",\"2 - Moderate chance of dozing\",\"3 - High chance of dozing\"]},\"isi\":{\"title\":\"Insomnia Severity Index (ISI)\",\"instructions\":\"Answer about your current sleep problems over the last two weeks.\",\"questions\":[{\"text\":\"How severe is your difficulty getting to sleep?\",\"options\":[\"None\",\"Mild\",\"Moderate\",\"Severe\",\"Very severe\"]},{\"text\":\"How severe is your difficulty remaining asleep?\",\"options\":[\"None\",\"Mild\",\"Moderate\",\"Severe\",\"Very severe\"]},{\"text\":\"How severe is your problem with waking earlier than intended?\",\"options\":[\"None\",\"Mild\",\"Moderate\",\"Severe\",\"Very severe\"]},{\"text\":\"How satisfied are you with your current pattern of sleep?\",\"options\":[\"Very satisfied\",\"Satisfied\",\"Moderately satisfied\",\"Dissatisfied\",\"Very dissatisfied\"]},{\"text\":\"How noticeable to other people is the effect of your sleep problem on your quality of life?\",\"options\":[\"Not noticeable\",\"A little\",\"Somewhat\",\"Much\",\"Very noticeable\"]},{\"text\":\"How much worry or distress does your current sleep problem cause?\",\"options\":[\"No worry\",\"A little\",\"Somewhat\",\"Much\",\"Very worried\"]},{\"text\":\"How much does your sleep problem interfere with everyday functioning, including fatigue, mood, work, chores, concentration, or memory?\",\"options\":[\"No interference\",\"A little\",\"Somewhat\",\"Much\",\"Very much interference\"]}]}}")
