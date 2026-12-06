from datetime import date,timedelta
from app.monitoring import evaluate

START=date(2026,1,1)
def logs(offsets):
    return [{'log_id':i+1,'log_date':(START+timedelta(days=d)).isoformat()} for i,d in enumerate(offsets)]

def test_nonconsecutive_fourteen_and_thirty():
    offsets=[week*7+day for week in range(10) for day in [0,1,2,3,4]]
    state=evaluate(logs(offsets[:14]),START+timedelta(days=20))
    assert state['ready'] and state['valid_log_count']==14
    assert not state['resets']
    state=evaluate(logs(offsets),START+timedelta(days=67))
    assert state['valid_log_count']==30 and len(state['selected_log_ids'])==30

def test_one_log_resets_after_seven_full_days_and_restart():
    before=evaluate(logs([0]),START+timedelta(days=6))
    assert before['valid_log_count']==1 and not before['resets']
    after=evaluate(logs([0]),START+timedelta(days=7))
    assert after['valid_log_count']==0 and after['awaiting_restart']
    assert after['invalid_log_ids']==[1]
    restarted=evaluate(logs([0,10]),START+timedelta(days=10))
    assert restarted['period_start']=='2026-01-11'
    assert restarted['selected_log_ids']==[2]

def test_later_sparse_week_resets_entire_period_and_empty_week_counts():
    result=evaluate(logs([0,2,4,7,15]),START+timedelta(days=15))
    assert result['invalid_log_ids']==[1,2,3,4]
    assert result['selected_log_ids']==[5]
    empty=evaluate(logs([0,2,4]),START+timedelta(days=14))
    assert empty['awaiting_restart'] and empty['resets'][0]['log_count']==3

def test_unique_dates_cap_and_no_future_counting():
    data=logs(range(36))
    result=evaluate(data+[data[0]],START+timedelta(days=34))
    assert result['valid_log_count']==30 and result['total_active_logs']==35
    assert result['selected_log_ids']==list(range(1,31))


def test_exactly_four_logs_reset_only_after_full_week_then_restart():
    before=evaluate(logs([0,1,2,3]),START+timedelta(days=6))
    assert before['valid_log_count']==4 and not before['resets']
    after=evaluate(logs([0,1,2,3]),START+timedelta(days=7))
    assert after['valid_log_count']==0 and after['awaiting_restart']
    restarted=evaluate(logs([0,1,2,3,10]),START+timedelta(days=10))
    assert restarted['invalid_log_ids']==[1,2,3,4]
    assert restarted['selected_log_ids']==[5]
    assert restarted['period_start']=='2026-01-11'


def test_five_logs_keep_completed_week_valid():
    result=evaluate(logs([0,1,2,3,4,8]),START+timedelta(days=8))
    assert result['valid_log_count']==6 and not result['resets']
    assert result['period_start']==START.isoformat()
