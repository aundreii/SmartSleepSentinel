"""Authenticated, read-only report assembled from one workbook snapshot."""
import json
from datetime import datetime,timezone,timedelta
from statistics import mean
from fastapi import APIRouter,Depends
from app import workbook_store as store
from app.baseline import snapshot
from app.monitoring import evaluate
from app.model_inputs import latest, LABELS, DICTIONARY, resolve
from app.questionnaires import latest_completed, SCHEMA

PROFILE_FIELDS=[('name','Full name'),('email','Email'),('birthdate','Birthdate'),('age','Current age'),('gender','Gender'),('height_cm','Height (cm)'),('weight_kg','Weight (kg)'),('bmi','BMI'),('work_schedule','Work schedule'),('smoking_status','Smoking frequency'),('caffeine_use','Caffeine use'),('alcohol_use','Alcohol use'),('physical_activity_level','Physical activity level'),('chronotype_score','Previously entered chronotype score'),('baseline_completed_at','Baseline confirmed')]

def parse(value,default):
    try: return json.loads(value)
    except (ValueError,TypeError): return default

def simulated(row):
    return bool(row.get('is_simulated') or row.get('simulation_id') or 'SIMULATED TRIAL' in str(row.get('notes','')))

def build(user):
    with store.transaction() as book:
        profile=next((r for r in store.rows(book,'Users_Baseline') if r.get('user_id')==user.id),{})
        assessment=latest_completed(book,user.id)
        inputs=latest(book,user.id)
        logs=[r for r in store.rows(book,'Daily_Sleep_Logs') if r.get('user_id')==user.id]
        predictions=[r for r in store.rows(book,'Prediction_History') if r.get('user_id')==user.id]
    progress=evaluate(logs)
    selected=set(progress['selected_log_ids'])
    active=sorted([store.log_record(r)|{'simulated':simulated(r)} for r in logs if r['log_id'] in selected],key=lambda r:r['date'])
    profile=profile|snapshot(profile)|{'name':user.name,'email':user.email}
    shifts=parse(profile.get('work_schedule'),None)
    if isinstance(shifts,list):
        profile['work_schedule']='; '.join(str(s.get('day',''))+' '+str(s.get('start',''))+' - '+str(s.get('end','')) for s in shifts) or 'No scheduled workdays recorded'
    answers=parse((inputs or {}).get('answers_json'),{})
    question_rows=[]
    for key,label in LABELS.items():
        code=answers.get(key)
        options={int(o['value']):o['display_name'] for o in DICTIONARY[key]['options']}
        value='Not represented / prefer not to say' if code==-1 else options.get(code,code)
        question_rows.append({'label':label,'value':value})
    values,missing=resolve(profile,inputs)
    questionnaire=None
    if assessment:
        ess=parse(assessment.get('ess_answers_json'),[])
        isi=parse(assessment.get('isi_answers_json'),[])
        questionnaire={k:assessment.get(k) for k in ['assessment_date','assessment_period_start','assessment_period_end','ess_score','isi_score','isi_band','completed_at']}
        questionnaire['ess_answers']=[{'label':q,'value':SCHEMA['ess']['options'][v]} for q,v in zip(SCHEMA['ess']['questions'],ess)]
        questionnaire['isi_answers']=[{'label':q['text'],'value':str(v)+' - '+q['options'][v]} for q,v in zip(SCHEMA['isi']['questions'],isi)]
    by_id={r['log_id']:r for r in logs}
    results=[]
    for r in sorted(predictions,key=lambda r:str(r.get('prediction_date','')),reverse=True)[:20]:
        evidence=parse(r.get('input_provenance_json'),{})
        ids=evidence.get('log_ids',[])
        result={k:r.get(k) for k in ['prediction_date','predicted_class','diary_log_count','monitoring_period_start','monitoring_period_end','model_version','ess_score','isi_score','assessment_date','healthy_probability','insomnia_probability','hypersomnia_risk_probability','circadian_risk_probability','top_contributing_factor_1','top_contributing_factor_2','top_contributing_factor_3']}
        result['simulated']=simulated(r) or any(simulated(by_id.get(i,{})) for i in ids)
        result['active_period']=bool(ids and set(ids).issubset(selected))
        results.append(result)
    return {'generated_at':datetime.now(timezone(timedelta(hours=8))).isoformat(),'timezone':'Asia/Manila',
        'profile':[{'label':label,'value':profile.get(key)} for key,label in PROFILE_FIELDS],
        'monitoring':progress,'logs':active,'other_log_count':len(logs)-len(active),
        'summary':{'logged_days':len(active),'average_duration_hours':round(mean(r['duration'] for r in active),2) if active else None,'simulated_log_count':sum(r['simulated'] for r in active)},
        'assessment':questionnaire,'prediction_questions':question_rows,'prediction_questions_date':(inputs or {}).get('assessment_date'),
        'modified_meq_score':values.get('hoostmeq5c'),'missing_inputs':missing,'results':results,'older_prediction_count':max(0,len(predictions)-len(results)),
        'contains_simulation':any(r['simulated'] for r in active+results)}

def install(app):
    from app.main import current_user
    router=APIRouter()
    @router.get('/api/specialist-report')
    def report(user=Depends(current_user)):
        return build(user)
    app.include_router(router)
