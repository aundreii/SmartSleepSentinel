import csv
import json
import io
import math
from datetime import date, timedelta
from statistics import mean
from app import workbook_store as store
from app.baseline import snapshot, complete
from app.questionnaires import latest_completed, renewal_status

def circular_mean(values):
    x = mean(math.cos(v*2*math.pi/1440) for v in values)
    y = mean(math.sin(v*2*math.pi/1440) for v in values)
    if math.hypot(x,y) < 1e-8:
        raise ValueError('Sleep times are too dispersed to calculate a representative clock time.')
    return math.atan2(y,x)*1440/(2*math.pi)%1440

def difference(a,b):
    delta=abs(a-b)
    return min(delta,1440-delta)

def midpoint(bed,wake):
    return (bed+((wake+1440 if wake<bed else wake)-bed)/2)%1440

def build_user_features(user_id, features):
    with store.transaction(write=True) as book:
        baseline=next((r for r in store.rows(book,'Users_Baseline') if r.get('user_id')==user_id),None)
        assessment=latest_completed(book,user_id)
        from app.model_inputs import latest, resolve
        supplemental=latest(book,user_id)
        logs=[r for r in store.rows(book,'Daily_Sleep_Logs') if r.get('user_id')==user_id]
        from app.monitoring import sync
        sync(book,user_id)
    if assessment and renewal_status(assessment)['renewal_required']:
        raise ValueError('Monthly ESS and ISI renewal is due. Complete both questionnaires before predicting.')
    if not complete(baseline) or assessment is None:
        raise ValueError('Complete and confirm this user?s baseline profile and ESS/ISI first.')
    from app.monitoring import evaluate
    monitoring=evaluate(logs)
    if not monitoring['ready']:
        raise ValueError(f"This user has {monitoring['valid_log_count']} of 14 required valid logged days. Non-consecutive dates are allowed; a completed seven-day week with four or fewer logs resets the active period.")
    milestone=30 if monitoring['valid_log_count']>=30 else 14
    selected=set(monitoring['selected_log_ids'][:milestone])
    logs=sorted([r for r in logs if r['log_id'] in selected],key=lambda r:store.as_date(r['log_date']))
    start=date.fromisoformat(store.as_date(logs[0]['log_date']))
    end=date.fromisoformat(store.as_date(logs[-1]['log_date']))
    values={key:None for key in features}
    profile=snapshot(baseline)
    values.update(sleepage5c=profile['age'],bmi5c=profile['bmi'],epslpscl5c=assessment['ess_score'])
    mapped,missing=resolve(baseline,supplemental)
    if missing:
        raise ValueError('Prediction inputs incomplete. Open Profile & assessments > Prediction questions: '+ '; '.join(missing))
    values.update({key:value for key,value in mapped.items() if key in features})

    for weekend, prefix, short in [(False,'weekday','wkday'),(True,'weekend','wkend')]:
        group=[r for r in logs if (date.fromisoformat(store.as_date(r['log_date'])).weekday()>=5)==weekend]
        if not group:
            raise ValueError('The active diary needs both weekday and weekend logs to supply the trained model inputs.')
        def minutes(value):
            h,m=str(value).split(':')[:2]
            return int(h)*60+int(m)
        bed=circular_mean([minutes(r['bedtime']) for r in group])
        wake=circular_mean([minutes(r['wake_time']) for r in group])
        values[f'bedtm{short}5c_minutes']=bed
        values[f'waketm{short}5c_minutes']=wake
        values[f'{prefix}_sleep_hours']=mean(float(r['sleep_duration_hours']) for r in group)
        values[f'{prefix}_sleep_midpoint']=midpoint(bed,wake)
    values['bedtime_shift_minutes']=difference(values['bedtmwkday5c_minutes'],values['bedtmwkend5c_minutes'])
    values['wake_time_shift_minutes']=difference(values['waketmwkday5c_minutes'],values['waketmwkend5c_minutes'])
    values['maximum_schedule_shift']=max(values['bedtime_shift_minutes'],values['wake_time_shift_minutes'])
    values['social_jetlag_minutes']=mean([values['bedtime_shift_minutes'],values['wake_time_shift_minutes']])
    values['average_sleep_duration']=mean([values['weekday_sleep_hours'],values['weekend_sleep_hours']])
    values['sleep_duration_difference']=abs(values['weekday_sleep_hours']-values['weekend_sleep_hours'])
    values['sleep_midpoint_shift']=difference(values['weekday_sleep_midpoint'],values['weekend_sleep_midpoint'])
    output=io.StringIO(newline='')
    writer=csv.DictWriter(output,fieldnames=features)
    writer.writeheader()
    writer.writerow(values)
    evidence={'period_start':start.isoformat(),'period_end':end.isoformat(),'log_ids':[r['log_id'] for r in logs],
        'milestone':milestone, 'monitoring':monitoring, 'imputed_features':[], 'model_input_record_id':supplemental['id'], 'model_input_answers':json.loads(supplemental['answers_json']), 'mapping_source':'https://github.com/nsrr/mesa-data-dictionary',
        'method':'diary-14-to-30-nonconsecutive-v5: first 14 valid logged days at the first milestone, all first 30 at the second milestone; completed anchored seven-day weeks require at least five logs; four or fewer reset the active period; calendar weekdays/weekends by log date; circular mean clock times; mean logged durations; derived formulas from the supplied 80/20 training script. Additional inputs use verified MESA codes and modified MEQ scoring; missing inputs block prediction. Diary aggregation was not validated in the training script.'}
    return output.getvalue(), evidence
