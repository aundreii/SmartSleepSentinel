import json
from pathlib import Path
from datetime import date, datetime, timedelta, timezone
from pydantic import BaseModel, ConfigDict, StrictInt, model_validator
from app import security
from fastapi import APIRouter, Depends, HTTPException
from app import workbook_store as store

VERSION='mesa-inputs-v1'
SOURCE='https://github.com/nsrr/mesa-data-dictionary'
SCORING_SOURCE='https://www.sleepdata.org/datasets/mesa/files/documentation/dataset-descriptions/MESAe5a113SleepQuestionnaire_20140617.pdf'
DICTIONARY=json.loads(Path(__file__).with_name('mesa_dictionary.json').read_text())
LABELS={
'race1c':'Race/ethnicity represented in the training study',
'smkstat5':'Cigarette smoking history',
'cursmk5':'Have you smoked cigarettes in the last 30 days?',
'wrksched5':'Which pattern best describes your usual work schedule?',
'extrahrs5':'Days per month you work beyond your usual schedule',
'nap5':'Number of naps lasting at least 5 minutes in a usual week',
'trbleslpng5':'Past 4 weeks: difficulty falling asleep',
'wakeup5':'Past 4 weeks: waking several times during the night',
'wakeearly5':'Past 4 weeks: waking earlier than planned',
'sleepy5':'Past 4 weeks: excessive daytime sleepiness',
'feelngbstr5':'If free to plan your day, when would you prefer to get up?',
'tired5':'How do you feel in the first half hour after waking?',
'mosttired4':'When in the evening do you feel most ready for sleep?',
'feelngbstpk5':'At what time of day do you feel at your best?',
'types5':'Which morning/evening preference describes you?'
}
SCHEMA=[{'key':k,'label':label,'options':[{'value':int(o['value']),'label':o['display_name']} for o in DICTIONARY[k]['options']]} for k,label in LABELS.items()]
def valid_code(key,value):
    if value is None or value == -1: return True
    if type(value) is not int: return False
    options=DICTIONARY[key]['options']
    if options: return value in [int(o['value']) for o in options]
    return 0<=value<=(31 if key=='extrahrs5' else 100)
class Submission(BaseModel):
    model_config=ConfigDict(extra='forbid')
    answers: dict[str,StrictInt|None]
    @model_validator(mode='after')
    def validate_answers(self):
        if set(self.answers)!=set(LABELS):
            raise ValueError('Submit every question, leaving unknown answers blank.')
        if any(not valid_code(k,v) for k,v in self.answers.items()):
            raise ValueError('An answer has an invalid response code or count.')
        return self
def latest(book,user_id):
    entries=[r for r in store.rows(book,'Model_Input_Answers') if r.get('user_id')==user_id and r.get('version')==VERSION]
    return max(entries,key=lambda r:r['id'],default=None)
def resolve(profile,row):
    from app.baseline import snapshot
    p=snapshot(profile) if profile else {}
    values={'gender1':{'female':0,'male':1}.get(str(p.get('gender','')).lower())}
    missing=[]
    if values['gender1'] is None:
        missing.append('Baseline gender: the trained model supports only Female/Male; other or withheld responses cannot be coded accurately.')
    answers={}
    if row:
        try: answers=Submission(answers=json.loads(row['answers_json'])).answers
        except (ValueError,TypeError,KeyError): pass
    for k in LABELS:
        v=answers.get(k)
        values[k]=None if v in (None,-1) or (k=='smkstat5' and v==4) else v
        if values[k] is None: missing.append('Race/ethnicity: choose a represented category if applicable; unrepresented or withheld responses cannot support this model.' if k=='race1c' else LABELS[k])
    meq=['feelngbstr5','tired5','mosttired4','feelngbstpk5','types5']
    values['hoostmeq5c']=None
    if all(values[k] is not None for k in meq):
        values['hoostmeq5c']=sum(6-values[k] for k in ['feelngbstr5','mosttired4','feelngbstpk5'])+values['tired5']+{1:6,2:4,3:2,4:0,5:3}[values['types5']]
    if p.get('bmi') is None: missing.append('Baseline height and weight to calculate BMI')
    return values,missing
def questions_complete(row):
    if not row:
        return False
    try:
        answers=json.loads(row['answers_json'])
        return all(k in answers and answers[k] is not None and (answers[k]!=-1 or k=='race1c') and type(answers[k]) is int and valid_code(k,answers[k]) for k in LABELS)
    except (KeyError,TypeError,ValueError):
        return False


def status(user_id):
    with store.transaction() as book:
        profile=next((r for r in store.rows(book,'Users_Baseline') if r.get('user_id')==user_id),{})
        row=latest(book,user_id)
    values,missing=resolve(profile,row)
    answers=json.loads(row['answers_json']) if row else {}
    return {'answers':answers,'missing':missing,
        'questions_complete':questions_complete(row), 'locked':questions_complete(row),
        'ready':not missing,'chronotype_score':values['hoostmeq5c'],
        'assessment_date':row.get('assessment_date') if row else None,
        'message':'These answers are saved once. Baseline, ESS/ISI and 14-30 valid non-consecutive logged days are also required. A category not represented by this model cannot be replaced with a guessed answer.'}
def install(app):
    from app.main import authenticated_user, admin, db, User
    router=APIRouter()
    @router.get('/api/model-inputs')
    def read(user=Depends(authenticated_user)):
        return status(user.id)|{'questions':SCHEMA,'source':SOURCE}
    @router.put('/api/model-inputs')
    def save(data:Submission,user=Depends(authenticated_user)):
        with store.transaction(write=True) as book:
            if questions_complete(latest(book,user.id)):
                raise HTTPException(409,'This questionnaire has already been completed and cannot be changed.')
            record={'id':store.next_id(book,'Model_Input_Answers','id'),'user_id':user.id,
                'version':VERSION,'assessment_date':date.today().isoformat(),
                'completed_at':datetime.now(timezone.utc).isoformat(),'answers_json':json.dumps(data.answers),
                'source':SOURCE,'scoring_source':SCORING_SOURCE}
            profile=next((r for r in store.rows(book,'Users_Baseline') if r.get('user_id')==user.id),{})
            values,_=resolve(profile,record)
            record.update({k:values[k] for k in LABELS})
            record['hoostmeq5c']=values['hoostmeq5c']
            store.upsert(book,'Model_Input_Answers',record,['id'])
        return status(user.id)
    @router.get('/api/admin/users/{user_id}/model-readiness')
    def readiness(user_id:int,user=Depends(admin),session=Depends(db)):
        if not session.get(User,user_id): raise HTTPException(404,'User not found.')
        result = status(user_id)
        security.record_audit(session, user, 'prediction.readiness_read', (user_id,))
        return result
    app.include_router(router)
