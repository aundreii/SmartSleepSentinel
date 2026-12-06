from contextlib import nullcontext
from datetime import date
from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from app import questionnaires as q
from app import baseline, model_inputs
from app.main import current_user

@pytest.mark.parametrize('completed,due', [('2026-10-07','2026-11-07'),('2026-01-31','2026-02-28'),('2028-01-31','2028-02-29'),('2026-12-31','2027-01-31'),('2026-08-31','2026-09-30')])
def test_calendar_month_due(completed,due):
    row={'assessment_date':completed}
    d=date.fromisoformat(due)
    from datetime import timedelta
    assert q.renewal_status(row,d-timedelta(days=1)) == {'next_due_date':due,'renewal_required':False}
    assert q.renewal_status(row,d)['renewal_required']
    assert q.renewal_status(row,d+timedelta(days=60))['renewal_required']

def test_first_assessment():
    assert q.renewal_status(None) == {'next_due_date':None,'renewal_required':False}

def test_renewal_gates_only_assessments_and_restores_access(monkeypatch):
    user=SimpleNamespace(id=4,role='user')
    row={'assessment_date':'2026-09-07'}
    monkeypatch.setattr(q,'manila_today',lambda:date(2026,10,7))
    monkeypatch.setattr(q.store,'transaction',lambda **kw:nullcontext(object()))
    monkeypatch.setattr(q.store,'rows',lambda *args:[{'user_id':4}])
    monkeypatch.setattr(q,'latest_completed',lambda *args:row)
    monkeypatch.setattr(baseline,'complete',lambda *args:True)
    monkeypatch.setattr(model_inputs,'latest',lambda *args:{})
    monkeypatch.setattr(model_inputs,'questions_complete',lambda *args:True)
    status=q.setup_status(user)
    assert status['required'] and status['questionnaire_required'] and status['renewal_required']
    assert not status['baseline_required'] and not status['prediction_questions_required']
    with pytest.raises(HTTPException) as exc: current_user(user)
    assert exc.value.status_code==428
    assert not q.required(SimpleNamespace(id=4,role='admin'))
    row['assessment_date']='2026-10-07'
    assert not q.setup_status(user)['required']
    assert current_user(user) is user
    assert q.summary(row)['next_due_date']=='2026-11-07'
