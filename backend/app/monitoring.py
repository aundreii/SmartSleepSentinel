"""Non-consecutive diary eligibility, using seven-day blocks from each start."""
from datetime import date, timedelta
from app import workbook_store as store

MIN_LOGS_TO_KEEP_WEEK = 5

def evaluate(logs, today=None):
    today = today or date.today()
    # One diary date counts once, including when an entry is edited.
    by_date = {store.as_date(r['log_date']): r for r in logs
               if store.as_date(r['log_date']) <= today.isoformat()}
    remaining = [by_date[d] for d in sorted(by_date)]
    invalid, resets, active = [], [], []
    start = week_start = None
    while remaining:
        start = date.fromisoformat(store.as_date(remaining[0]['log_date']))
        week_start = start
        active = []
        while True:
            boundary = week_start + timedelta(days=7)
            week = [r for r in remaining if store.as_date(r['log_date']) < boundary.isoformat()]
            remaining = [r for r in remaining if store.as_date(r['log_date']) >= boundary.isoformat()]
            active.extend(week)
            if today < boundary:
                remaining = []
                break
            if len(week) < MIN_LOGS_TO_KEEP_WEEK:
                invalid.extend(active)
                resets.append({'period_start': start.isoformat(), 'week_start': week_start.isoformat(),
                               'week_end': (boundary-timedelta(days=1)).isoformat(),
                               'log_count': len(week), 'reset_date': boundary.isoformat()})
                active = []
                start = week_start = None
                break
            week_start = boundary
        if active:
            break
    selected = active[:30]
    return {'period_start': start.isoformat() if start else None,
            'week_start': week_start.isoformat() if week_start else None,
            'week_end': (week_start+timedelta(days=6)).isoformat() if week_start else None,
            'valid_log_count': len(selected), 'total_active_logs': len(active),
            'ready': len(selected)>=14, 'remaining_logs': max(0,14-len(selected)),
            'awaiting_restart': bool(resets and not active),
            'selected_log_ids': [r['log_id'] for r in selected],
            'invalid_log_ids': [r['log_id'] for r in invalid],
            'invalid_dates': [store.as_date(r['log_date']) for r in invalid],
            'resets': resets, 'minimum_logs':14, 'maximum_logs':30}


def sync(book, user_id):
    import json
    logs=[r for r in store.rows(book,'Daily_Sleep_Logs') if r.get('user_id')==user_id]
    result=evaluate(logs)
    invalid=set(result['invalid_log_ids'])
    selected=set(result['selected_log_ids'])
    for row in logs:
        state='Invalidated by weekly reset' if row['log_id'] in invalid else ('Active prediction period' if row['log_id'] in selected else 'Outside first 30 valid logs')
        if row.get('monitoring_status')!=state:
            store.upsert(book,'Daily_Sleep_Logs',row|{'monitoring_status':state},['log_id'])
    store.upsert(book,'Monitoring_Status',{'user_id':user_id,'evaluated_date':date.today().isoformat(),
        'period_start':result['period_start'],'valid_log_count':result['valid_log_count'],
        'awaiting_restart':result['awaiting_restart'],'status_json':json.dumps(result)},['user_id'])
    return result


def status(user_id):
    with store.transaction(write=True) as book:
        result=sync(book,user_id)
        ids=set(result['selected_log_ids'])
        active=[store.log_record(row) for row in store.rows(book,'Daily_Sleep_Logs') if row.get('user_id')==user_id and row['log_id'] in ids]
        return result | {'active_logs':sorted(active,key=lambda row:row['date'],reverse=True)}
