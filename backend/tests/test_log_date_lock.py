from datetime import date, timedelta
from types import SimpleNamespace
import pytest
from fastapi import HTTPException
from app.workbook_api import install
class Capture:
    def __init__(self): self.routes=[]
    def exception_handler(self,*args): return lambda fn:fn
    def on_event(self,*args): return lambda fn:fn
    def include_router(self,router): self.routes.extend(router.routes)
app=Capture()
install(app)
from app import questionnaires, workbook_store

@pytest.mark.parametrize('offset',[-30,-1,1])
def test_other_dates_never_reach_storage(monkeypatch,offset):
    today=date(2026,10,7)
    monkeypatch.setattr(questionnaires,'manila_today',lambda:today)
    monkeypatch.setattr(workbook_store,'save_log',lambda *args:pytest.fail('Invalid date reached storage'))
    endpoint=next(r.endpoint for r in app.routes if getattr(r,'path','')=='/api/logs' and 'PUT' in r.methods)
    with pytest.raises(HTTPException) as exc:
        endpoint(SimpleNamespace(date=today+timedelta(days=offset)),SimpleNamespace(id=4),None)
    assert exc.value.status_code==422

def test_today_reaches_storage(monkeypatch):
    today=date(2026,10,7)
    monkeypatch.setattr(questionnaires,'manila_today',lambda:today)
    class ReachedStorage(Exception):pass
    def save(*args):raise ReachedStorage()
    monkeypatch.setattr(workbook_store,'save_log',save)
    endpoint=next(r.endpoint for r in app.routes if getattr(r,'path','')=='/api/logs' and 'PUT' in r.methods)
    with pytest.raises(ReachedStorage):endpoint(SimpleNamespace(date=today),SimpleNamespace(id=4),None)
