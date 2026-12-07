import os
import tempfile
import pytest
from datetime import date

_folder = tempfile.TemporaryDirectory()
os.environ['DATABASE_URL'] = 'sqlite:///' + _folder.name.replace('\\', '/') + '/test.db'

os.environ['WORKBOOK_PATH'] = _folder.name + '/test-workbook.xlsx'
os.environ['WORKBOOK_CREATE'] = '1'

from fastapi.testclient import TestClient
from sqlalchemy import select
from app.main import app, engine, SessionLocal, User

@pytest.fixture(scope='session', autouse=True)
def cleanup_database():
    yield
    engine.dispose()
    _folder.cleanup()

def complete_baseline(client):
    return client.put('/api/profile', json={'age': 21, 'gender':'Unknown', 'work_schedule':'Unknown',
        'smoking_status':'Unknown','caffeine_use':'Unknown','alcohol_use':'Unknown',
        'physical_activity_level':'Unknown','baseline_confirmed':True})

def complete_prediction_questions(client):
    schema=client.get('/api/model-inputs').json()['questions']
    assert client.put('/api/model-inputs',json={'answers':{q['key']:1 for q in schema}}).status_code==200

def register_verified(client, *, json):
    from unittest.mock import patch

    with patch('app.email_verification.send_link', return_value=True) as mailer:
        response = client.post('/api/auth/register', json=json)
    if response.status_code == 201:
        token = mailer.call_args.args[1]
        assert client.post('/api/auth/verify-email', json={'token': token}).status_code == 200
    return response


def register(client, email='sleeper@example.com'):
    response = register_verified(client, json={'notice_version': '2', 'health_consent': True, 'name': 'Test Sleeper', 'email': email, 'password': 'a-valid-test-password'})
    if response.status_code == 201:
        assert complete_baseline(client).status_code == 200
        assert client.post('/api/onboarding', json={'ess_answers': [0]*8, 'isi_answers': [0]*7}).status_code == 200
        complete_prediction_questions(client)
    return response

def staff_code(email):
    import time
    from app.main import StaffAuthenticator
    from app.security import totp

    secret = 'JBSWY3DPEHPK3PXP'
    with SessionLocal() as session:
        account = session.scalar(select(User).where(User.email == email))
        session.merge(StaffAuthenticator(user_id=account.id, secret=secret, last_counter=-1))
        session.commit()
    return totp(secret, int(time.time()) // 30)


def sign_in_staff(client, email, password='a-valid-test-password', **kwargs):
    return client.post('/api/auth/login', json={'email': email, 'password': password, 'mfa_code': staff_code(email)}, **kwargs)


def entry():
    return {'date': date.today().isoformat(), 'bedtime': '23:00', 'wake_time': '07:00', 'latency': 30, 'awakenings': 1, 'quality': 4, 'sleepiness': 2, 'naps': 0, 'caffeine': 1, 'notes': 'A restful night'}

def test_complete_flow_and_isolation():
    with TestClient(app) as first, TestClient(app) as second, TestClient(app) as admin:
        assert first.get('/api/logs').status_code == 401
        assert register(first).status_code == 201
        assert first.get('/api/auth/me').json()['role'] == 'user'
        assert first.get('/api/admin/users').status_code == 403
        assert first.post('/api/reports', json={'period': 14}).status_code == 400
        saved = first.put('/api/logs', json=entry())
        assert saved.status_code == 200
        assert saved.json()['duration'] == 7.5
        report = first.post('/api/reports', json={'period': 14})
        assert report.status_code == 201
        report_id = report.json()['id']
        updated = entry(); updated['notes'] = 'Edited after submission'
        assert first.put('/api/logs', json=updated).status_code == 200
        assert len(first.get('/api/logs').json()) == 1
        assert first.get('/api/reports').json()[0]['snapshot'][0]['notes'] == 'A restful night'
        assert register(second, 'second@example.com').status_code == 201
        assert second.get('/api/logs').json() == []
        assert second.get('/api/reports').json() == []
        assert second.put(f'/api/admin/reports/{report_id}/review').status_code == 403
        assert register(admin, 'admin@example.com').status_code == 201
        with SessionLocal() as db:
            account = db.scalar(select(User).where(User.email == 'admin@example.com'))
            account.role = 'admin'; db.commit()
        assert admin.post('/api/auth/logout').status_code == 200
        signed_in = sign_in_staff(admin, 'admin@example.com', headers={'Origin': 'http://localhost:5174'})
        assert signed_in.status_code == 200
        assert signed_in.json()['role'] == 'admin'
        assert admin.get('/api/auth/me').json()['role'] == 'admin'
        assert len(admin.get('/api/admin/users').json()) == 2
        assert admin.get('/api/reports').json()[0]['user_id'] == first.get('/api/auth/me').json()['id']
        assert admin.put(f'/api/admin/reports/{report_id}/review').json()['status'] == 'Reviewed'
        assert first.get('/api/reports').json()[0]['status'] == 'Reviewed'
        assert first.post('/api/auth/logout').status_code == 200
        assert first.get('/api/logs').status_code == 401
        assert first.post('/api/auth/login', json={'email': 'sleeper@example.com', 'password': 'wrong-pass'}).status_code == 401
        assert first.post('/api/auth/login', json={'email': 'sleeper@example.com', 'password': 'a-valid-test-password'}).status_code == 200

def test_validation_and_origin_protection():
    with TestClient(app) as client:
        assert register(client, 'validation@example.com').status_code == 201
        bad = entry(); bad['quality'] = 6
        assert client.put('/api/logs', json=bad).status_code == 422
        bad = entry(); bad['bedtime'] = '99:00'
        assert client.put('/api/logs', json=bad).status_code == 422
        bad = entry(); bad['latency'] = 500
        assert client.put('/api/logs', json=bad).status_code == 422
        bad = entry(); bad['date'] = '2099-01-01'
        assert client.put('/api/logs', json=bad).status_code == 422
        assert client.post('/api/reports', json={'period': 7}).status_code == 422
        blocked = client.put('/api/logs', json=entry(), headers={'Origin': 'https://untrusted.example'})
        assert blocked.status_code == 403
        assert 'http://127.0.0.1:5173' in blocked.json()['detail']
        assert register(client, 'validation@example.com').status_code == 409

def test_local_frontend_origins_reach_login_and_other_origins_stay_blocked():
    with TestClient(app) as client:
        credentials = {'email': 'not-an-account@example.com', 'password': 'invalid-test-password'}
        for origin in ['http://127.0.0.1:5173', 'http://localhost:5173', 'http://127.0.0.1:5174', 'http://localhost:5174']:
            response = client.post('/api/auth/login', json=credentials, headers={'Origin': origin})
            assert response.status_code == 401
            assert response.json()['detail'] == 'Email or password is incorrect.'
        assert client.post('/api/auth/login', json=credentials, headers={'Origin': 'https://untrusted.example'}).status_code == 403

def test_admin_password_reset_preserves_records_and_revokes_sessions(monkeypatch):
    from app import reset_admin_password
    email = 'reset-admin@example.com'
    with TestClient(app) as client:
        assert register(client, email).status_code == 201
        with SessionLocal() as db:
            user = db.scalar(select(User).where(User.email == email))
            user.role = 'admin'
            db.commit()
        assert sign_in_staff(client, email).status_code == 200
        assert client.put('/api/logs', json=entry()).status_code == 200
        monkeypatch.setattr('builtins.input', lambda _: email)
        passwords = iter(['new-test-password-123', 'different-password-123'])
        monkeypatch.setattr(reset_admin_password, 'getpass', lambda _: next(passwords))
        with pytest.raises(SystemExit, match='Passwords do not match'):
            reset_admin_password.main()
        assert client.get('/api/auth/me').status_code == 200
        passwords = iter(['new-test-password-123', 'new-test-password-123'])
        reset_admin_password.main()
        assert client.get('/api/auth/me').status_code == 401
        assert client.post('/api/auth/login', json={'email': email, 'password': 'a-valid-test-password'}).status_code == 401
        logged_in = sign_in_staff(client, email, 'new-test-password-123')
        assert logged_in.status_code == 200
        assert logged_in.json()['role'] == 'admin'
        assert len(client.get('/api/logs').json()) == 1

def test_admin_password_reset_does_not_promote_users(monkeypatch):
    from app import reset_admin_password
    with TestClient(app) as client:
        assert register(client, 'reset-normal@example.com').status_code == 201
        monkeypatch.setattr('builtins.input', lambda _: 'reset-normal@example.com')
        with pytest.raises(SystemExit, match='No staff or Super Admin account found'):
            reset_admin_password.main()
        assert client.get('/api/auth/me').json()['role'] == 'user'

def test_admin_pagination_summary_and_preview_permissions():
    with TestClient(app) as admin, TestClient(app) as regular:
        assert register(admin, 'paging-admin@example.com').status_code == 201
        assert register(regular, 'preview-user@example.com').status_code == 201
        with SessionLocal() as db:
            account = db.scalar(select(User).where(User.email == 'paging-admin@example.com'))
            account.role = 'admin'
            db.add_all([User(name=f'Paging User {i}', email=f'paging-{i}@example.com', password='unused-test-account', role='user') for i in range(25)])
            db.commit()
        assert sign_in_staff(admin, 'paging-admin@example.com').status_code == 200
        first = admin.get('/api/admin/users?search=Paging%20User&limit=20')
        second = admin.get('/api/admin/users?search=Paging%20User&limit=20&offset=20')
        assert first.headers['X-Total-Count'] == '25'
        assert len(first.json()) == 20 and len(second.json()) == 5
        assert not set(row['id'] for row in first.json()) & set(row['id'] for row in second.json())
        assert all(row['logs'] == [] and 'log_count' in row for row in first.json())
        assert admin.get('/api/admin/users?limit=1000').status_code == 422
        assert regular.get('/api/admin/summary').status_code == 403
        assert admin.get('/api/admin/summary').json()['users'] >= 25
        user_id = regular.get('/api/auth/me').json()['id']
        assert regular.put('/api/logs', json=entry()).status_code == 200
        assert len(admin.get(f'/api/admin/users/{user_id}/logs').json()) == 1
        assert regular.get(f'/api/admin/users/{user_id}/logs').status_code == 403
        payload = {'csv_text': 'sleepage5c,bmi5c,insmnia5\n60,25,0\n62,,1\n'}
        assert regular.post('/api/admin/analysis/preview', json=payload).status_code == 403
        result = admin.post('/api/admin/analysis/preview', json=payload).json()
        assert result['model_connected'] is False
        assert result['row_count'] == 2 and result['blank_values']['bmi5c'] == 1
        assert 'prediction' not in result
        assert admin.post('/api/admin/analysis/preview', json={'csv_text': 'unknown\n1'}).status_code == 422
        assert admin.post('/api/admin/analysis/preview', json={'csv_text': 'sleepage5c\n' + '60\n' * 1001}).status_code == 422

def test_model_inference_and_permissions():
    from pathlib import Path
    from app import inference
    from app.main import password_hash
    source = (Path(__file__).parent / 'fixtures/model_smoke.csv').read_text()
    with TestClient(app) as client:
        assert client.get('/api/admin/analysis/model').status_code == 401
        assert client.post('/api/admin/analysis/predict', json={'csv_text': source}).status_code == 401
        register(client, 'model-reader@example.com')
        assert client.get('/api/admin/analysis/model').status_code == 403
        assert client.post('/api/admin/analysis/predict', json={'csv_text': source}).status_code == 403
        with SessionLocal() as session:
            user = session.scalar(select(User).where(User.email == 'model-reader@example.com'))
            user.role = 'admin'; session.commit()
        assert sign_in_staff(client, 'model-reader@example.com').status_code == 200
        status = client.get('/api/admin/analysis/model').json()
        assert status['available'] and len(status['features']) == 31
        assert status['name'] == 'Hybrid XGBoost + EBM'
        assert type(inference.load_bundle()[0].named_steps['model']).__name__ == 'StackingClassifier'
        result = client.post('/api/admin/analysis/predict', json={'csv_text': source})
        assert result.status_code == 200, result.text
        data = result.json()
        assert data['row_count'] == 3 and sum(data['counts'].values()) == 3
        import pandas as pd
        from threadpoolctl import threadpool_limits
        import io
        model, features, mapping, _ = inference.load_bundle()
        with threadpool_limits(limits=1):
            expected = [mapping[key] for key in model.predict(pd.read_csv(io.StringIO(source)))]
        assert [r['label'] for r in data['predictions']] == expected
        assert status['labels'] == ['Healthy', 'Insomnia', 'Hypersomnia Risk', 'Circadian Rhythm Sleep-Wake Disorder Risk']
        assert data['experimental'] and data['version'] == status['version']
        assert data['model'] == status['name']
        # Feature names, not CSV column position, determine inference. Ignore target values.
        import csv, io
        rows = list(csv.DictReader(io.StringIO(source)))[:3]
        out = io.StringIO(); writer = csv.DictWriter(out, fieldnames=list(reversed(status['features'])))
        writer.writeheader(); writer.writerows([{k: row[k] for k in status['features']} for row in rows])
        assert client.post('/api/admin/analysis/predict', json={'csv_text': out.getvalue()}).json()['predictions'] == data['predictions'][:3]
        assert client.post('/api/admin/analysis/predict', json={'csv_text': 'Age\n20\n'}).status_code == 422
        inference._inference_slot.acquire()
        try:
            assert client.post('/api/admin/analysis/predict', json={'csv_text': source}).status_code == 429
        finally: inference._inference_slot.release()


def test_model_csv_validation_and_missing_artifacts(monkeypatch, tmp_path):
    from app import inference
    for text in ['Age,Age\n1,2', 'Age\nNaN', 'Age\ninf', 'Age\nabc', 'Age\n1,2', 'Age', 'Age\n' + '1\n' * 5001]:
        with pytest.raises(ValueError): inference.parse_csv(text, ['Age'])
    assert inference.parse_csv('\ufeffAge\n20', ['Age']) == [[20.0]]
    monkeypatch.setattr(inference, '_bundle', None)
    monkeypatch.setattr(inference, 'ARTIFACT_DIR', tmp_path)
    assert not inference.model_status()['available']

def test_portable_booster_preserves_trees_and_predictions():
    import numpy as np
    from xgboost import XGBClassifier
    from app.hybrid_loader import InferenceBooster
    x = np.array([[0., 0.], [1., 1.], [2., 0.], [3., 1.], [4., 0.], [5., 1.]])
    estimator = XGBClassifier(n_estimators=2, max_depth=1, n_jobs=1).fit(x, [0, 0, 0, 1, 1, 1])
    original = estimator.get_booster()
    restored = InferenceBooster.__new__(InferenceBooster)
    restored.__setstate__(original.__getstate__())
    assert restored.save_raw() == original.save_raw()
    np.testing.assert_array_equal(restored.inplace_predict(x), original.inplace_predict(x))
    invalid = InferenceBooster.__new__(InferenceBooster)
    with pytest.raises(ValueError, match='Unsupported'):
        invalid.__setstate__({'handle': b'invalid'})


@pytest.mark.parametrize('metadata', ['features', 'classes'])
def test_model_rejects_mismatched_metadata(monkeypatch, metadata):
    from app import inference, hybrid_loader
    import joblib
    model, features, mapping, _ = inference.load_bundle()
    original_load = joblib.load
    def load(path):
        if metadata == 'features' and path.name == 'selected_features.pkl':
            return list(reversed(features))
        if metadata == 'classes' and path.name == 'class_mapping.pkl':
            return {0: 'Wrong'}
        return original_load(path)
    monkeypatch.setattr(inference, '_bundle', None)
    monkeypatch.setattr(hybrid_loader, 'load_hybrid', lambda _: model)
    monkeypatch.setattr(joblib, 'load', load)
    assert not inference.model_status()['available']


def test_workbook_profile_assessments_and_daily_inputs():
    from app import workbook_store as store
    from app.main import SleepLog
    from openpyxl import load_workbook
    with TestClient(app) as first, TestClient(app) as second:
        assert register(first, 'excel-first@example.com').status_code == 201
        assert register(second, 'excel-second@example.com').status_code == 201
        uid = first.get('/api/auth/me').json()['id']
        profile = {'birthdate': '2005-03-14', 'gender': 'Unspecified', 'height_cm': 170, 'weight_kg': 65,
                   'work_schedule': 'Daytime', 'smoking_status': 'Never', 'caffeine_use': 'One serving',
                   'alcohol_use': 'None', 'physical_activity_level': 'Moderate', 'chronotype_score': 16, 'baseline_confirmed': True}
        saved = first.put('/api/profile', json=profile)
        assert saved.status_code == 200, saved.text
        assert saved.json()['bmi'] == 22.49
        assert second.get('/api/profile').json().get('height_cm') is None
        assert first.put('/api/profile', json=profile | {'user_id': 999}).status_code == 422
        assessment = {'assessment_date': date.today().isoformat(), 'assessment_period_start': date.today().isoformat(),
                      'assessment_period_end': date.today().isoformat(), 'isi_score': 8, 'ess_score': 5,
                      'chronotype_score': 16, 'remarks': '=1+1'}
        assert first.put('/api/assessments', json=assessment).status_code == 200
        assert first.put('/api/assessments', json=assessment | {'ess_score': 6}).status_code == 200
        assert len([r for r in first.get('/api/assessments').json() if r.get('record_type') != 'questionnaire']) == 1
        assert all(r.get('record_type') == 'questionnaire' for r in second.get('/api/assessments').json())
        nightly = entry() | {'screen_time_before_bed_minutes': 45, 'stress_level': 4,
                             'alcohol_intake_servings': 0.5, 'physical_activity_minutes': 30, 'notes': '=1+1'}
        assert first.put('/api/logs', json=nightly).status_code == 200
        assert first.put('/api/logs', json=nightly | {'stress_level': 3}).status_code == 200
        with SessionLocal() as session:
            assert session.scalar(select(SleepLog).where(SleepLog.user_id == uid)) is None
        with store.transaction() as book:
            logs = [r for r in store.rows(book, 'Daily_Sleep_Logs') if r['user_id'] == uid]
            assert len(logs) == 1 and logs[0]['stress_level'] == 3
            assert logs[0]['screen_time_before_bed_minutes'] == 45
            assert logs[0]['alcohol_intake_servings'] == 0.5
            ws = book['Daily_Sleep_Logs']
            notes_col = [c.value for c in ws[1]].index('notes') + 1
            matches = [ws.cell(r, notes_col) for r in range(2, ws.max_row + 1) if ws.cell(r, notes_col).value == '=1+1']
            assert matches and all(c.data_type == 's' for c in matches)
        assert first.get('/api/logs').json()[0]['stress_level'] == 3
    # A new client/app lifespan still reads the saved Excel records.
    with TestClient(app) as reloaded:
        assert reloaded.post('/api/auth/login', json={'email': 'excel-first@example.com', 'password': 'a-valid-test-password'}).status_code == 200
        assert reloaded.get('/api/logs').json()[0]['screen_time_before_bed_minutes'] == 45
        assert any(r['ess_score'] == 6 and r.get('record_type') != 'questionnaire' for r in reloaded.get('/api/assessments').json())


def test_workbook_failed_save_leaves_original_unchanged(monkeypatch):
    from app import workbook_store as store
    with TestClient(app) as client:
        register(client, 'excel-lock@example.com')
        assert client.put('/api/logs', json=entry()).status_code == 200
        before = store.workbook_path().read_bytes()
        def locked(*args, **kwargs):
            raise PermissionError('Simulated Excel sharing lock')
        with monkeypatch.context() as patch:
            patch.setattr(store.os, 'replace', locked)
            failed = client.put('/api/logs', json=entry() | {'notes': 'This must not be saved'})
        assert failed.status_code == 503
        assert 'Close it in Excel' in failed.json()['detail']
        assert store.workbook_path().read_bytes() == before
        assert client.get('/api/logs').json()[0]['notes'] == entry()['notes']
        assert not list(store.workbook_path().parent.glob('.sleep-save-*.xlsx'))


def test_model_inputs_and_predictions_saved_together():
    from pathlib import Path
    from app import workbook_store as store
    source = (Path(__file__).parent / 'fixtures/model_smoke.csv').read_text()
    with TestClient(app) as admin_client, TestClient(app) as patient:
        register(admin_client, 'excel-model-admin@example.com')
        register(patient, 'excel-model-patient@example.com')
        uid = patient.get('/api/auth/me').json()['id']
        with SessionLocal() as session:
            account = session.scalar(select(User).where(User.email == 'excel-model-admin@example.com'))
            account.role = 'admin'
            session.commit()
        assert sign_in_staff(admin_client, 'excel-model-admin@example.com').status_code == 200
        response = admin_client.post('/api/admin/analysis/predict', json={'csv_text': source, 'user_id': uid})
        assert response.status_code == 200, response.text
        result = response.json()
        assert result['saved']
        with store.transaction() as book:
            features = [r for r in store.rows(book, 'Model_Ready_Features') if r['batch_id'] == result['batch_id']]
            predictions = [r for r in store.rows(book, 'Prediction_History') if r['batch_id'] == result['batch_id']]
            assert len(features) == len(predictions) == 3
            assert {r['feature_record_id'] for r in features} == {r['feature_record_id'] for r in predictions}
            assert all(r['user_id'] == uid for r in features + predictions)
            for row in predictions:
                assert abs(sum(row[k] for k in ['healthy_probability','insomnia_probability','hypersomnia_risk_probability','circadian_risk_probability']) - 1) < 1e-5
                assert row['risk_level'] is None
        assert len(patient.get('/api/predictions').json()) == 3
        assert admin_client.get('/api/predictions').json() == []


def test_new_user_cannot_skip_questionnaires():
    from app import workbook_store as store
    with TestClient(app) as client:
        result = register_verified(client, json={'notice_version': '2', 'health_consent': True, 'name':'New Sleeper','email':'required@example.com','password':'required-test-password'})
        assert result.status_code == 201 and result.json()['email_verification_required']
        assert client.get('/api/auth/me').json()['assessment_required']
        assert client.get('/api/onboarding/schema').status_code == 200
        for path in ['/api/logs','/api/reports','/api/assessments','/api/predictions']:
            assert client.get(path).status_code == 428
        assert client.put('/api/logs', json=entry()).status_code == 428
        assert client.put('/api/assessments', json={'assessment_date':date.today().isoformat(),'assessment_period_start':date.today().isoformat(),'assessment_period_end':date.today().isoformat(),'ess_score':0,'isi_score':0}).status_code == 428
        assert complete_baseline(client).status_code == 200
        payload = {'ess_answers':[0,1,2,3,0,1,2,3],'isi_answers':[0,1,2,3,4,0,1]}
        saved = client.post('/api/onboarding', json=payload)
        assert saved.status_code == 200, saved.text
        data = saved.json()['assessment']
        assert data['ess_score'] == 12 and data['isi_score'] == 11
        assert client.post('/api/onboarding', json=payload).json()['assessment']['assessment_id'] == data['assessment_id']
        assert client.get('/api/auth/me').json()['assessment_required']
        complete_prediction_questions(client)
        assert not client.get('/api/auth/me').json()['assessment_required']
        assert client.put('/api/logs', json=entry()).status_code == 200
        with store.transaction() as book:
            row = next(r for r in store.rows(book,'Assessment_Records') if r['assessment_id'] == data['assessment_id'])
            import json
            assert json.loads(row['ess_answers_json']) == payload['ess_answers']
            assert json.loads(row['isi_answers_json']) == payload['isi_answers']
        client.post('/api/auth/logout')
        client.post('/api/auth/login', json={'email':'required@example.com','password':'required-test-password'})
        assert not client.get('/api/auth/me').json()['assessment_required']


@pytest.mark.parametrize('changes', [
    {'ess_answers':[0]*7}, {'isi_answers':[0]*6}, {'ess_answers':[0]*9},
    {'ess_answers':[4]*8}, {'isi_answers':[5]*7}, {'ess_answers':[-1]*8},
    {'ess_answers':['0']*8}, {'ess_answers':[False]*8}, {'isi_answers':[0.5]*7},
    {'ess_score':24}, {'user_id':999},
])
def test_questionnaire_invalid_or_forged_submission(changes):
    import uuid
    with TestClient(app) as client:
        response = register_verified(client, json={'notice_version': '2', 'health_consent': True, 'name':'Invalid Test','email':f'items-{uuid.uuid4().hex}@example.com','password':'invalid-test-password'})
        assert response.status_code == 201
        result = client.post('/api/onboarding', json={'ess_answers':[0]*8,'isi_answers':[0]*7} | changes)
        assert result.status_code == 422, result.text
        assert client.get('/api/auth/me').json()['assessment_required']


@pytest.mark.parametrize('ess,isi,expected', [(0,0,(0,0)),(3,4,(24,28))])
def test_questionnaire_score_boundaries(ess,isi,expected):
    import uuid
    with TestClient(app) as client:
        register_verified(client, json={'notice_version': '2', 'health_consent': True, 'name':'Boundary Test','email':f'boundary-{uuid.uuid4().hex}@example.com','password':'boundary-test-password'})
        result=client.post('/api/onboarding', json={'ess_answers':[ess]*8,'isi_answers':[isi]*7})
        assert result.status_code == 200
        assert (result.json()['assessment']['ess_score'],result.json()['assessment']['isi_score']) == expected


def test_questionnaire_write_failure_does_not_unlock(monkeypatch):
    from app import workbook_store as store
    with TestClient(app) as client:
        register_verified(client, json={'notice_version': '2', 'health_consent': True, 'name':'Lock Test','email':'onboarding-lock@example.com','password':'lock-test-password'})
        before=store.workbook_path().read_bytes()
        def locked(*args,**kwargs): raise PermissionError('Excel locked')
        with monkeypatch.context() as patch:
            patch.setattr(store.os,'replace',locked)
            assert client.post('/api/onboarding',json={'ess_answers':[0]*8,'isi_answers':[0]*7}).status_code == 503
        assert store.workbook_path().read_bytes() == before
        assert client.get('/api/auth/me').json()['assessment_required']


def test_linked_prediction_uses_saved_ess_and_preserves_isi_evidence():
    import csv, io, json
    from pathlib import Path
    from app import workbook_store as store
    with TestClient(app) as admin_client, TestClient(app) as patient:
        register(admin_client,'evidence-admin@example.com')
        register(patient,'evidence-user@example.com')
        uid=patient.get('/api/auth/me').json()['id']
        with SessionLocal() as session:
            account=session.scalar(select(User).where(User.email=='evidence-admin@example.com'))
            account.role='admin'; session.commit()
        assert sign_in_staff(admin_client, 'evidence-admin@example.com').status_code == 200
        assessment=patient.post('/api/onboarding',json={'ess_answers':[2]*8,'isi_answers':[3]*7}).json()['assessment']
        source=(Path(__file__).parent/'fixtures/model_smoke.csv').read_text()
        result=admin_client.post('/api/admin/analysis/predict',json={'csv_text':source,'user_id':uid})
        assert result.status_code == 200, result.text
        supporting=result.json()['supporting_assessment']
        assert supporting['assessment_id']==assessment['assessment_id']
        assert supporting['ess_score']==16 and supporting['isi_score']==21
        assert supporting['ess_used_by_model'] and not supporting['isi_used_by_model']
        with store.transaction() as book:
            inputs=[r for r in store.rows(book,'Model_Ready_Features') if r.get('batch_id')==result.json()['batch_id']]
            assert all(r['epslpscl5c']==16 and r['isi_score']==21 for r in inputs)
            assert json.loads(inputs[0]['source_fields_json'])['epslpscl5c']=='5'
            history=[r for r in store.rows(book,'Prediction_History') if r.get('batch_id')==result.json()['batch_id']]
            assert all(r['assessment_id']==assessment['assessment_id'] and r['isi_score']==21 for r in history)
        # Missing ESS column is supplied by the saved questionnaire for linked users.
        reader=csv.DictReader(io.StringIO(source))
        fields=[f for f in reader.fieldnames if f!='epslpscl5c']
        out=io.StringIO(); writer=csv.DictWriter(out,fieldnames=fields,extrasaction='ignore')
        writer.writeheader(); writer.writerows(reader)
        assert admin_client.post('/api/admin/analysis/predict',json={'csv_text':out.getvalue(),'user_id':uid}).status_code==200
        with TestClient(app) as pending:
            pending_id=register_verified(pending, json={'notice_version': '2', 'health_consent': True, 'name':'Pending','email':'pending-evidence@example.com','password':'pending-password'}).json()['id']
            assert admin_client.post('/api/admin/analysis/predict',json={'csv_text':source,'user_id':pending_id}).status_code==422


def test_baseline_required_even_after_questionnaires_and_persists():
    with TestClient(app) as client:
        response = register_verified(client, json={'notice_version': '2', 'health_consent': True, 'name':'Baseline Test','email':'baseline-required@example.com','password':'baseline-test-password'})
        assert response.status_code == 201
        assert client.get('/api/profile').status_code == 200
        answered = client.post('/api/onboarding', json={'ess_answers':[1]*8,'isi_answers':[1]*7}).json()
        assert answered['required'] and answered['baseline_required']
        assert not answered['questionnaire_required']
        assert client.get('/api/logs').status_code == 428
        assert client.put('/api/profile', json={'age':21}).status_code == 200
        assert client.get('/api/logs').status_code == 428
        assert client.put('/api/profile', json={'baseline_confirmed':True}).status_code == 422
        assert client.put('/api/profile', json={'birthdate':'2999-01-01','baseline_confirmed':True}).status_code == 422
        saved = client.put('/api/profile', json={'age':21,'height_cm':170,'weight_kg':65,'baseline_confirmed':True})
        assert saved.status_code == 200, saved.text
        assert saved.json()['bmi'] == 22.49
        complete_prediction_questions(client)
        assert not client.get('/api/onboarding').json()['required']
        assert client.get('/api/logs').status_code == 200
        client.post('/api/auth/logout')
        client.post('/api/auth/login', json={'email':'baseline-required@example.com','password':'baseline-test-password'})
        assert not client.get('/api/auth/me').json()['assessment_required']
        assert client.get('/api/profile').json()['baseline_completed_at']


def test_work_schedule_days_times_and_excel_round_trip():
    import json
    shifts = [{'day':day,'start':'22:00','end':'06:00'} for day in ['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday']]
    with TestClient(app) as client:
        register(client, 'shift-profile@example.com')
        payload = {'age':21,'gender':'Non-binary','smoking_status':'Never','caffeine_use':'Often','alcohol_use':'Occasionally','physical_activity_level':'Somewhat','work_schedule':json.dumps(shifts),'baseline_confirmed':True}
        saved = client.put('/api/profile', json=payload)
        assert saved.status_code == 200, saved.text
        assert json.loads(client.get('/api/profile').json()['work_schedule']) == shifts
        assert not client.get('/api/onboarding').json()['required']
        for invalid in [[{'day':'Monday','start':'','end':'06:00'}], [shifts[0],shifts[0]], [{'day':'Funday','start':'09:00','end':'17:00'}], [{'day':'Monday','start':'25:00','end':'17:00'}]]:
            assert client.put('/api/profile', json=payload | {'work_schedule':json.dumps(invalid)}).status_code == 422
        assert json.loads(client.get('/api/profile').json()['work_schedule']) == shifts


def test_all_user_inputs_persist_separately_in_excel():
    import json
    from concurrent.futures import ThreadPoolExecutor
    from app import workbook_store as store
    from openpyxl import load_workbook
    with TestClient(app) as first, TestClient(app) as second:
        users = []
        for index, client in enumerate([first, second]):
            assert register(client, f'all-inputs-{index}@example.com').status_code == 201
            uid = client.get('/api/auth/me').json()['id']
            profile = {'age':25+index,'gender':['Female','Non-binary'][index], 'height_cm':165+index,'weight_kg':60+index,
                'work_schedule':json.dumps([{'day':['Monday','Tuesday'][index],'start':'22:00','end':'06:00'}]),
                'smoking_status':'Never','caffeine_use':'Often','alcohol_use':'Occasionally',
                'physical_activity_level':'Somewhat','chronotype_score':42+index,'baseline_confirmed':True}
            assert client.put('/api/profile',json=profile).status_code == 200
            answers = {'ess_answers':[index+1]*8,'isi_answers':[index+1]*7}
            assert client.post('/api/onboarding',json=answers).status_code == 200
            manual = {'assessment_date':date.today().isoformat(),'assessment_period_start':date.today().isoformat(),
                'assessment_period_end':date.today().isoformat(),'isi_score':8+index,'ess_score':6+index,
                'chronotype_score':42+index,'remarks':f'assessment-{index}'}
            assert client.put('/api/assessments',json=manual).status_code == 200
            nightly = entry() | {'notes':f'user-{index}', 'screen_time_before_bed_minutes':30+index,
                'stress_level':index,'alcohol_intake_servings':0.5,'physical_activity_minutes':45+index}
            users.append((client,uid,profile,answers,manual,nightly))
        # Two users saving simultaneously must not overwrite each other's rows.
        with ThreadPoolExecutor(max_workers=2) as pool:
            writes = [pool.submit(client.put,'/api/logs',json=nightly) for client,uid,profile,answers,manual,nightly in users]
            assert all(result.result().status_code == 200 for result in writes)
        for client,uid,profile,answers,manual,nightly in users:
            assert client.post('/api/reports',json={'period':14}).status_code == 201
        # Inspect the actual saved file independently of the API/store transaction.
        book = load_workbook(store.workbook_path())
        try:
            for client,uid,profile,answers,manual,nightly in users:
                baseline = next(r for r in store.rows(book,'Users_Baseline') if r['user_id']==uid)
                for key,value in profile.items():
                    if key != 'baseline_confirmed':
                        assert baseline[key] == value
                assert baseline['baseline_completed_at'] and baseline['email'].startswith('all-inputs-')
                assessment = next(r for r in store.rows(book,'Assessment_Records') if r['user_id']==uid and r.get('ess_answers_json')==json.dumps(answers['ess_answers']))
                assert json.loads(assessment['isi_answers_json']) == answers['isi_answers']
                assert assessment['ess_score']==sum(answers['ess_answers']) and assessment['isi_score']==sum(answers['isi_answers'])
                manual_row = next(r for r in store.rows(book,'Assessment_Records') if r['user_id']==uid and r.get('remarks')==manual['remarks'])
                assert all(manual_row[key]==value for key,value in manual.items())
                log = next(r for r in store.rows(book,'Daily_Sleep_Logs') if r['user_id']==uid)
                assert all(log[store.LOG_MAP[key]]==value for key,value in nightly.items())
                report = next(r for r in store.rows(book,'Submitted_Reports') if r['user_id']==uid)
                snapshot = next(r for r in store.rows(book,'Report_Entries') if r['report_id']==report['id'])
                assert json.loads(snapshot['snapshot'])['notes']==nightly['notes']
                assert len(client.get('/api/logs').json())==1
        finally:
            book.close()


@pytest.mark.parametrize('ending', ['\r', '\r\n', '\n'])
def test_prediction_accepts_csv_line_endings(ending):
    from pathlib import Path
    import uuid
    source = (Path(__file__).parent / 'fixtures/model_smoke.csv').read_text()
    with TestClient(app) as client:
        email = f'csv-endings-{uuid.uuid4().hex}@example.com'
        register(client, email)
        with SessionLocal() as session:
            account = session.scalar(select(User).where(User.email == email))
            account.role = 'admin'
            session.commit()
        assert sign_in_staff(client, email).status_code == 200
        response = client.post('/api/admin/analysis/predict', json={'csv_text':ending.join(source.splitlines())})
        assert response.status_code == 200, response.text
        assert response.json()['saved'] and response.json()['row_count'] == 3
        response = client.post('/api/admin/analysis/predict', json={'csv_text':'"unterminated header'})
        assert response.status_code == 422
        assert 'CSV formatting' in response.json()['detail']


def test_excel_upload_prediction_and_empty_sheet():
    import base64, csv, io
    from pathlib import Path
    from openpyxl import Workbook
    from app.workbook_upload import workbook_csv
    book = Workbook()
    sheet = book.active
    sheet.title = 'Model_Ready_Features'
    source = (Path(__file__).parent/'fixtures/model_smoke.csv').read_text()
    parsed = list(csv.reader(io.StringIO(source)))
    sheet.append(parsed[0])
    def encoded():
        output=io.BytesIO()
        book.save(output)
        return base64.b64encode(output.getvalue()).decode()
    with pytest.raises(ValueError,match='no rows'):
        workbook_csv(encoded())
    for row in parsed[1:]:
        sheet.append([float(value) for value in row])
    with TestClient(app) as client:
        assert client.post('/api/admin/analysis/workbook',json={'workbook_base64':encoded()}).status_code==401
        register(client,'excel-upload-admin@example.com')
        with SessionLocal() as session:
            user=session.scalar(select(User).where(User.email=='excel-upload-admin@example.com'))
            user.role='admin'
            session.commit()
        assert sign_in_staff(client, 'excel-upload-admin@example.com').status_code == 200
        result=client.post('/api/admin/analysis/workbook',json={'workbook_base64':encoded()})
        assert result.status_code==200,result.text
        assert result.json()['row_count']==3 and result.json()['saved']
        assert client.post('/api/admin/analysis/workbook',json={'workbook_base64':'not excel'}).status_code==422
    book.close()


def test_connected_workbook_two_week_prediction():
    from datetime import timedelta
    import json
    from app import workbook_store as store
    from app.workbook_features import circular_mean, midpoint, difference
    assert min(circular_mean([1430,10]),1440-circular_mean([1430,10])) < 1e-6
    assert midpoint(1380,420)==180
    assert difference(1430,10)==20
    with TestClient(app) as client:
        register(client,'diary-connected@example.com')
        uid=client.get('/api/auth/me').json()['id']
        with SessionLocal() as session:
            account=session.get(User,uid)
            account.role='admin'
            session.commit()
        assert sign_in_staff(client, 'diary-connected@example.com').status_code == 200
        assert client.post(f'/api/admin/analysis/users/{uid}/predict').status_code==422
        for offset in range(14):
            day=date.today()-timedelta(days=offset)
            log=entry() | {'date':day.isoformat(),'bedtime':'23:00','wake_time':'07:00'}
            assert client.put('/api/logs',json=log).status_code==200
        assert client.post(f'/api/admin/analysis/users/{uid}/predict').status_code==422
        assert client.put('/api/profile',json={'age':30,'gender':'Female','height_cm':170,'weight_kg':65,'baseline_confirmed':True}).status_code==200
        from app.model_inputs import LABELS
        answers={key:1 for key in LABELS}
        assert client.put('/api/model-inputs',json={'answers':answers}).status_code==200
        result=client.post(f'/api/admin/analysis/users/{uid}/predict')
        assert result.status_code==200,result.text
        output=result.json()
        assert output['row_count']==1 and output['saved']
        assert output['input_provenance']['imputed_features']==[]
        with store.transaction() as book:
            row=next(r for r in store.rows(book,'Model_Ready_Features') if r.get('batch_id')==output['batch_id'])
            assert row['race1c']==1 and row['gender1']==0 and row['hoostmeq5c']==22
            assert row['average_sleep_duration']==7.5
            assert row['bedtime_shift_minutes']==0
            assert row['sleep_midpoint_shift']==0
            assert len(json.loads(row['input_provenance_json'])['log_ids'])==14
            prediction=next(r for r in store.rows(book,'Prediction_History') if r.get('batch_id')==output['batch_id'])
            assert prediction['monitoring_period_end']==date.today().isoformat()
            assert prediction['input_provenance_json']==row['input_provenance_json']
        import base64
        uploaded=client.post('/api/admin/analysis/workbook',json={'user_id':uid,'workbook_base64':base64.b64encode(store.workbook_path().read_bytes()).decode()})
        assert uploaded.status_code==200,uploaded.text
        assert uploaded.json()['input_provenance']['method']==output['input_provenance']['method']



def test_model_questions_scoring_validation_and_privacy():
    from app.model_inputs import LABELS, resolve
    from app import workbook_store as store
    import json
    with TestClient(app) as first, TestClient(app) as second:
        register(first,'mapping-first@example.com')
        register(second,'mapping-second@example.com')
        uid=first.get('/api/auth/me').json()['id']
        assert first.put('/api/profile',json={'age':25,'gender':'Female','height_cm':160,'weight_kg':60,'baseline_confirmed':True}).status_code==200
        answers={k:1 for k in LABELS}
        saved=first.put('/api/model-inputs',json={'answers':answers})
        assert saved.status_code==200 and saved.json()['ready']
        assert saved.json()['chronotype_score']==22
        assert not second.get('/api/model-inputs').json()['ready']
        assert second.get('/api/model-inputs').json()['answers']['nap5']==1
        for bad in [answers|{'race1c':9},answers|{'nap5':-2},answers|{'extrahrs5':32},answers|{'tired5':True},answers|{'types5':0},answers|{'user_id':uid}]:
            assert first.put('/api/model-inputs',json={'answers':bad}).status_code==422
        with store.transaction() as book:
            r=max((r for r in store.rows(book,'Model_Input_Answers') if r['user_id']==uid),key=lambda r:r['id'])
            assert json.loads(r['answers_json'])==answers
            assert r['hoostmeq5c']==22
        for key in ['race1c','nap5','types5']:
            incomplete=first.put('/api/model-inputs',json={'answers':answers|{key:None}})
            assert incomplete.status_code==200 and not incomplete.json()['ready']
        unsupported=first.put('/api/model-inputs',json={'answers':answers|{'race1c':-1}})
        assert not unsupported.json()['ready']
        first.put('/api/model-inputs',json={'answers':answers})
        first.put('/api/profile',json={'age':25,'gender':'Non-binary','height_cm':160,'weight_kg':60,'baseline_confirmed':True})
        assert not first.get('/api/model-inputs').json()['ready']
        assert first.get('/api/profile').json()['gender']=='Non-binary'
        _,missing=resolve({'gender':'Female','bmi':23},{'assessment_date':'2000-01-01','answers_json':json.dumps(answers)})
        assert missing
        row={'assessment_date':date.today().isoformat(),'answers_json':json.dumps(answers|{'feelngbstr5':5,'mosttired4':5,'feelngbstpk5':5,'types5':4})}
        values,_=resolve({'gender':'Female','bmi':23},row)
        assert values['hoostmeq5c']==4


def test_diary_assessment_snapshot_and_monitoring_isolation():
    with TestClient(app) as first, TestClient(app) as second:
        register(first,'monitor-first@example.com')
        register(second,'monitor-second@example.com')
        saved=first.put('/api/logs',json=entry())
        assert saved.status_code==200
        assert saved.json()['ess_score']==0 and saved.json()['isi_score']==0
        first.post('/api/onboarding',json={'ess_answers':[2]*8,'isi_answers':[3]*7})
        edited=first.put('/api/logs',json=entry()|{'notes':'edited'})
        assert edited.json()['ess_score']==0 and edited.json()['isi_score']==0
        assert first.get('/api/monitoring').json()['valid_log_count']==1
        assert second.get('/api/monitoring').json()['valid_log_count']==0
        assert first.post('/api/monitoring/predict').json()['state']=='collecting'


def test_automatic_fourteen_and_thirty_milestones(monkeypatch):
    from datetime import timedelta
    from app import workbook_store as store
    from app.model_inputs import LABELS
    with TestClient(app) as client:
        register(client,'milestones@example.com')
        uid=client.get('/api/auth/me').json()['id']
        client.put('/api/profile',json={'age':30,'gender':'Female','height_cm':170,'weight_kg':65,'baseline_confirmed':True})
        client.put('/api/model-inputs',json={'answers':{key:1 for key in LABELS}})
        # Non-consecutive dates, at least five per completed anchored week.
        offsets=[i for i in range(60) if i%7 in [0,2,4,5]][:30]
        start=date.today()-timedelta(days=offsets[-1])
        with store.transaction(write=True) as book:
            for i,offset in enumerate(offsets):
                row={column:entry().get(key) for key,column in store.LOG_MAP.items() if key not in ('id','duration')}
                row.update(log_id=store.next_id(book,'Daily_Sleep_Logs','log_id'),user_id=uid,log_date=(start+timedelta(days=offset)).isoformat(),sleep_duration_hours=7.5)
                store.upsert(book,'Daily_Sleep_Logs',row,['log_id'])
        result=client.post('/api/monitoring/predict')
        assert result.status_code==200 and result.json()['state']=='complete',result.text
        assert result.json()['milestone']==30
        again=client.post('/api/monitoring/predict')
        assert again.json()['state']=='complete'
        history=client.get('/api/predictions').json()
        assert len(history)==1 and history[0]['diary_log_count']==30
        import json
        evidence=json.loads(history[0]['input_provenance_json'])
        assert len(evidence['log_ids'])==30
        assert client.put('/api/logs',json=entry()).json()['prediction_status']['state']=='complete'
        assert len(client.get('/api/predictions').json())==1


def test_fourteenth_nonconsecutive_log_triggers_prediction():
    from datetime import timedelta
    from app import workbook_store as store
    from app.model_inputs import LABELS
    with TestClient(app) as client:
        register(client,'fourteenth-log@example.com')
        uid=client.get('/api/auth/me').json()['id']
        client.put('/api/profile',json={'age':30,'gender':'Female','height_cm':170,'weight_kg':65,'baseline_confirmed':True})
        client.put('/api/model-inputs',json={'answers':{key:1 for key in LABELS}})
        offsets=[0,2,4,7,9,11,14,16,18,21,23,25,28,30]
        start=date.today()-timedelta(days=30)
        with store.transaction(write=True) as book:
            for offset in offsets[:-1]:
                row={column:entry().get(key) for key,column in store.LOG_MAP.items() if key not in ('id','duration')}
                row.update(log_id=store.next_id(book,'Daily_Sleep_Logs','log_id'),user_id=uid,log_date=(start+timedelta(days=offset)).isoformat(),sleep_duration_hours=7.5)
                store.upsert(book,'Daily_Sleep_Logs',row,['log_id'])
        saved=client.put('/api/logs',json=entry())
        assert saved.status_code==200 and saved.json()['prediction_status']['state']=='complete',saved.text
        history=client.get('/api/predictions').json()
        assert len(history)==1 and history[0]['diary_log_count']==14
        import json
        evidence=json.loads(history[0]['input_provenance_json'])
        assert len(evidence['log_ids'])==14 and evidence['period_start']==start.isoformat()
        client.put('/api/logs',json=entry())
        assert len(client.get('/api/predictions').json())==1


def test_baseline_name_persists_to_account_and_workbook():
    from app import workbook_store as store
    with TestClient(app) as client:
        register(client,'baseline-name@example.com')
        assert client.get('/api/profile').json()['name']=='Test Sleeper'
        response=client.put('/api/profile',json={'name':'  Updated Name  ','age':25,'baseline_confirmed':True})
        assert response.status_code==200 and response.json()['name']=='Updated Name'
        assert client.get('/api/auth/me').json()['name']=='Updated Name'
        assert client.get('/api/profile').json()['name']=='Updated Name'
        uid=client.get('/api/auth/me').json()['id']
        with store.transaction() as book:
            assert next(r for r in store.rows(book,'Users_Baseline') if r['user_id']==uid)['name']=='Updated Name'
        assert client.put('/api/profile',json={'name':'   ','age':25}).status_code==422
        assert client.put('/api/profile',json={'age':25,'baseline_confirmed':True}).json()['name']=='Updated Name'


def test_prediction_questions_required_onboarding_including_race():
    from app import workbook_store as store
    with TestClient(app) as client:
        registered=register_verified(client, json={'notice_version': '2', 'health_consent': True, 'name':'Required Questions','email':'required-questions@example.com','password':'question-test-password'})
        assert registered.status_code==201
        uid=registered.json()['id']
        assert complete_baseline(client).status_code==200
        response=client.post('/api/onboarding',json={'ess_answers':[1]*8,'isi_answers':[1]*7})
        assert response.json()['required'] and response.json()['prediction_questions_required']
        assert client.get('/api/logs').status_code==428
        questions=client.get('/api/model-inputs').json()['questions']
        assert len(questions)==15 and any(q['key']=='race1c' for q in questions)
        answers={q['key']:1 for q in questions}
        partial=client.put('/api/model-inputs',json={'answers':answers|{'nap5':None}})
        assert partial.status_code==200 and not partial.json()['questions_complete']
        assert client.get('/api/logs').status_code==428
        saved=client.put('/api/model-inputs',json={'answers':answers})
        assert saved.status_code==200 and saved.json()['questions_complete']
        assert not saved.json()['ready']
        assert saved.json()['answers']['race1c']==1
        assert not client.get('/api/onboarding').json()['required']
        assert client.get('/api/logs').status_code==200
        with store.transaction() as book:
            row=max((r for r in store.rows(book,'Model_Input_Answers') if r['user_id']==uid),key=lambda r:r['id'])
            assert row['race1c']==1
        withheld=client.put('/api/model-inputs',json={'answers':answers|{'race1c':-1}})
        assert withheld.json()['questions_complete'] and not withheld.json()['ready']


def test_one_time_profile_and_questionnaire_with_editable_schedule():
    from app.model_inputs import LABELS,resolve
    import json
    with TestClient(app) as client:
        register_verified(client, json={'notice_version': '2', 'health_consent': True, 'name':'Once Only','email':'once-only@example.com','password':'once-only-password'})
        first=client.put('/api/profile',json={'name':'Once Only','age':25,'gender':'Female','height_cm':160,'weight_kg':60,'baseline_confirmed':True})
        assert first.status_code==200
        assert client.put('/api/profile',json={'age':26}).status_code==409
        schedule=json.dumps([{'day':'Monday','start':'09:00','end':'17:00'}])
        updated=client.put('/api/profile',json={'work_schedule':schedule})
        assert updated.status_code==200 and updated.json()['age']==25
        assert updated.json()['baseline_completed_at']==first.json()['baseline_completed_at']
        answers={k:1 for k in LABELS}
        saved=client.put('/api/model-inputs',json={'answers':answers})
        assert saved.status_code==200 and saved.json()['locked']
        assert client.put('/api/model-inputs',json={'answers':answers|{'nap5':2}}).status_code==409
        assert client.get('/api/model-inputs').json()['answers']['nap5']==1
        values,missing=resolve({'gender':'Female','bmi':23},{'assessment_date':'2000-01-01','answers_json':json.dumps(answers)})
        assert not missing and values['hoostmeq5c']==22

def test_privacy_notice_consent_and_request_isolation():
    from unittest.mock import patch
    from app.main import Consent, VerifiedEmail, password_hash
    from app.privacy import VERSION

    with TestClient(app) as legacy, TestClient(app) as other, TestClient(app) as operator:
        notice = legacy.get('/api/privacy/notice').json()
        assert notice['version'] == VERSION
        credentials = {'email': 'privacy-legacy@example.com', 'password': 'privacy-test-password'}
        assert legacy.post('/api/auth/register', json=credentials | {'name': 'Privacy Legacy'}).status_code == 422
        with SessionLocal() as session:
            session.add_all([
                User(name='Privacy Legacy', email=credentials['email'], password=password_hash.hash(credentials['password'])),
                User(name='Privacy Operator', email='privacy-operator@example.com',
                     password=password_hash.hash(credentials['password']), role='admin'),
            ])
            session.commit()

        account = legacy.post('/api/auth/login', json=credentials).json()
        assert account['privacy_required'] and account['email_verification_required']
        assert legacy.get('/api/onboarding').status_code == 403
        assert legacy.put('/api/profile', json={'age': 25}).status_code == 403
        with patch('app.email_verification.send_link', return_value=True) as mailer:
            assert legacy.post('/api/auth/resend-verification').status_code == 200
        recipient, token = mailer.call_args.args
        assert recipient == credentials['email']
        confirmed = legacy.post('/api/auth/verify-email', json={'token': token}).json()
        assert confirmed['privacy_required'] and not confirmed['email_verification_required']
        with SessionLocal() as session:
            proof = session.get(VerifiedEmail, account['id'])
            assert proof.email == credentials['email'] and proof.verified_at
        assert legacy.get('/api/profile').status_code == 403
        assert legacy.put('/api/profile', json={'age': 25}).status_code == 403
        assert legacy.post('/api/onboarding', json={'ess_answers': [0]*8, 'isi_answers': [0]*7}).status_code == 403
        assert legacy.put('/api/privacy/consent', json={'notice_version': 'old', 'health_consent': True}).status_code == 409
        assert legacy.put('/api/privacy/consent', json={'notice_version': VERSION, 'health_consent': False}).status_code == 422

        submitted = legacy.post('/api/privacy/requests', json={'kind': 'access', 'details': 'Please send a copy of my data.'})
        assert submitted.status_code == 201
        request_id = submitted.json()['id']
        assert legacy.get('/api/privacy/requests').json()[0]['status'] == 'submitted'
        assert register(other, 'privacy-other@example.com').status_code == 201
        assert other.get('/api/privacy/requests').json() == []
        assert other.put(f'/api/admin/privacy/requests/{request_id}', json={'status': 'completed'}).status_code == 403

        assert sign_in_staff(operator, 'privacy-operator@example.com', credentials['password']).status_code == 200
        queued = operator.get('/api/admin/privacy/requests').json()
        assert any(row['id'] == request_id and row['account'] == credentials['email'] for row in queued)
        assert operator.put(f'/api/admin/privacy/requests/{request_id}', json={'status': 'in_review'}).status_code == 200
        assert legacy.get('/api/privacy/requests').json()[0]['status'] == 'in_review'

        consent = {'notice_version': VERSION, 'health_consent': True}
        for _ in range(2):
            result = legacy.put('/api/privacy/consent', json=consent)
            assert result.status_code == 200 and not result.json()['privacy_required']
        with SessionLocal() as session:
            saved = session.get(Consent, (account['id'], VERSION))
            assert saved.accepted_at and saved.notice_snapshot == notice
        assert legacy.get('/api/profile').status_code == 200

def test_signup_email_verification_and_resend(monkeypatch):
    from datetime import timedelta
    from app import email_verification
    from app.main import PendingEmailVerification

    messages = []
    def capture(recipient, token):
        messages.append((recipient, token))
        return len(messages) > 1

    monkeypatch.setattr(email_verification, 'send_link', capture)
    credentials = {'email': 'verify-signup@example.com', 'password': 'verification-test-password'}
    registration = credentials | {'name': 'Verify Signup', 'notice_version': '2', 'health_consent': True}

    with TestClient(app) as user, TestClient(app) as stranger:
        response = user.post('/api/auth/register', json=registration)
        assert response.status_code == 201
        account = response.json()
        assert account['email_verification_required'] and account['verification_email_sent'] is False
        assert messages[0][0] == credentials['email']
        first_token = messages[0][1]
        assert user.get('/api/profile').status_code == 403
        assert stranger.post('/api/auth/verify-email', json={'token': first_token}).status_code == 401
        assert user.post('/api/auth/resend-verification').status_code == 429
        assert user.post('/api/auth/logout').status_code == 200
        assert user.post('/api/auth/login', json=credentials).json()['email_verification_required']

        with SessionLocal() as session:
            pending = session.get(PendingEmailVerification, account['id'])
            assert pending.token_hash == email_verification.token_hash(first_token)
            pending.sent_at -= timedelta(minutes=2)
            pending.expires_at = email_verification.utc_now() - timedelta(seconds=1)
            session.commit()

        assert user.post('/api/auth/verify-email', json={'token': first_token}).status_code == 400
        assert user.post('/api/auth/resend-verification').status_code == 200
        second_token = messages[1][1]
        assert user.post('/api/auth/verify-email', json={'token': first_token}).status_code == 400
        assert register_verified(stranger, json=registration | {'email': 'verify-other@example.com'}).status_code == 201
        assert stranger.post('/api/auth/verify-email', json={'token': second_token}).status_code == 400

        verified = user.post('/api/auth/verify-email', json={'token': second_token})
        assert verified.status_code == 200
        assert not verified.json()['email_verification_required']
        assert verified.json()['assessment_required']
        assert user.get('/api/profile').status_code == 200
        assert user.post('/api/auth/verify-email', json={'token': second_token}).status_code == 400


@pytest.mark.parametrize(('fragment', 'action', 'expiry'), [
    ('verify-email', 'Verify email', '24 hours'),
    ('reset-password', 'Reset password', '30 minutes'),
])
def test_account_email_uses_tls_and_branded_alternatives(monkeypatch, fragment, action, expiry):
    from unittest.mock import MagicMock
    from app import account_recovery, email_verification

    monkeypatch.setenv('SMTP_HOST', 'smtp.example.com')
    monkeypatch.setenv('SMTP_PORT', '587')
    monkeypatch.setenv('SMTP_SECURITY', 'starttls')
    monkeypatch.setenv('SMTP_FROM', 'no-reply@example.com')
    monkeypatch.setenv('SMTP_USERNAME', 'relay-user')
    monkeypatch.setenv('SMTP_PASSWORD', 'test-password')
    monkeypatch.setenv('APP_PUBLIC_ORIGIN', 'https://sleep.example.com')
    relay = MagicMock()
    relay.__enter__.return_value = relay
    monkeypatch.setattr(email_verification.smtplib, 'SMTP', lambda *args, **kwargs: relay)
    token = email_verification.new_token()
    send = email_verification.send_link if fragment == 'verify-email' else account_recovery.send_reset
    assert send('user@example.com', token)
    relay.starttls.assert_called_once()
    relay.login.assert_called_once_with('relay-user', 'test-password')
    message = relay.send_message.call_args.args[0]
    assert message['To'] == 'user@example.com'
    link = f'https://sleep.example.com/#{fragment}={token}'
    plain = message.get_body(preferencelist=('plain',)).get_content()
    html = message.get_body(preferencelist=('html',)).get_content()
    assert link in plain and expiry in plain
    assert f'href="{link}"' in html and expiry in html
    assert f'>{action}</a>' in html and 'Smart Sleep Sentinel' in html

def test_staff_mfa_assignments_and_sensitive_access_audit():
    from app.main import AuditEvent, CareAssignment
    from app.security import totp
    import base64

    assert totp(base64.b32encode(b'12345678901234567890').decode(), 1) == '287082'

    with TestClient(app) as staff, TestClient(app) as assigned, TestClient(app) as other:
        staff_email = 'assigned-staff@example.com'
        assert register(staff, staff_email).status_code == 201
        assert register(assigned, 'assigned-patient@example.com').status_code == 201
        assert register(other, 'unassigned-patient@example.com').status_code == 201
        patient_id = assigned.get('/api/auth/me').json()['id']
        other_id = other.get('/api/auth/me').json()['id']
        for patient in (assigned, other):
            assert patient.put('/api/logs', json=entry()).status_code == 200
        report_id = assigned.post('/api/reports', json={'period': 1}).json()['id']
        unassigned_report_id = other.post('/api/reports', json={'period': 1}).json()['id']

        with SessionLocal() as session:
            account = session.scalar(select(User).where(User.email == staff_email))
            account.role = 'staff'
            staff_id = account.id
            session.add(CareAssignment(staff_id=staff_id, user_id=patient_id))
            session.commit()

        assert staff.get('/api/admin/users').status_code == 401
        credentials = {'email': staff_email, 'password': 'a-valid-test-password'}
        assert staff.post('/api/auth/login', json=credentials).status_code == 403
        code = staff_code(staff_email)
        assert staff.post('/api/auth/login', json=credentials).status_code == 401
        assert staff.post('/api/auth/login', json=credentials | {'mfa_code': code}).status_code == 200
        assert staff.post('/api/auth/login', json=credentials | {'mfa_code': code}).status_code == 401
        assert [row['id'] for row in staff.get('/api/admin/users').json()] == [patient_id]
        assert staff.get(f'/api/admin/users/{patient_id}/logs').status_code == 200
        assert staff.get(f'/api/admin/users/{other_id}/logs').status_code == 404
        assert [row['id'] for row in staff.get('/api/reports').json()] == [report_id]
        assert staff.put(f'/api/admin/reports/{unassigned_report_id}/review').status_code == 404
        assert staff.put(f'/api/admin/reports/{report_id}/review').json()['status'] == 'Reviewed'
        assert staff.get('/api/admin/summary').json()['users'] == 1
        assert staff.get('/api/admin/analysis/model').status_code == 403
        assert staff.get('/api/admin/privacy/requests').status_code == 403

        with SessionLocal() as session:
            events = list(session.scalars(select(AuditEvent).where(AuditEvent.actor_id == staff_id)))
            assert not any(event.subject_id == other_id for event in events)
            assert any(event.action == 'sleep_log.read' and event.subject_id == patient_id for event in events)
            assert any(event.action == 'report.read' and event.resource_id == report_id for event in events)
            assert any(event.action == 'report.reviewed' and event.resource_id == report_id for event in events)
            session.delete(session.get(CareAssignment, (staff_id, patient_id)))
            session.commit()
        assert staff.get(f'/api/admin/users/{patient_id}/logs').status_code == 404
        assert staff.get('/api/reports').json() == []


def test_recovery_generic_response_and_single_use_revokes_sessions(monkeypatch):
    messages = []
    monkeypatch.setattr('app.account_recovery.send_reset', lambda recipient, token: messages.append((recipient, token)))
    email = 'recover-verified@example.com'
    with TestClient(app) as signed_in, TestClient(app) as anonymous:
        assert register(signed_in, email).status_code == 201
        unknown = anonymous.post('/api/auth/recovery', json={'email': 'no-account@example.com'})
        accepted = anonymous.post('/api/auth/recovery', json={'email': email})
        assert unknown.status_code == accepted.status_code == 202
        assert unknown.json() == accepted.json()
        assert anonymous.post('/api/auth/change-password').status_code == 401
        change = signed_in.post('/api/auth/change-password', json={'email': 'other-recipient@example.com'})
        assert change.status_code == 202
        assert [recipient for recipient, _ in messages] == [email, email]
        _, token = messages[0]
        _, other_token = messages[1]
        data = {'token': token, 'password': 'a-new-test-password-123'}
        reset = signed_in.post('/api/auth/reset-password', json=data)
        assert reset.status_code == 200 and reset.json()['signed_out']
        assert 'Max-Age=0' in reset.headers['set-cookie']
        assert anonymous.post('/api/auth/reset-password', json=data).status_code == 400
        assert anonymous.post('/api/auth/reset-password', json=data | {'token': other_token}).status_code == 400
        assert signed_in.get('/api/auth/me').status_code == 401
        assert signed_in.post('/api/auth/login', json={'email': email, 'password': 'a-valid-test-password'}).status_code == 401
        assert signed_in.post('/api/auth/login', json={'email': email, 'password': data['password']}).status_code == 200


def test_login_limit_cannot_be_bypassed_with_a_new_session():
    data = {'email': 'login-limit@example.com', 'password': 'wrong-test-password'}
    with TestClient(app) as first, TestClient(app) as second:
        for _ in range(8):
            assert first.post('/api/auth/login', json=data).status_code == 401
        limited = second.post('/api/auth/login', json=data)
        assert limited.status_code == 429
        assert int(limited.headers['Retry-After']) > 0


def test_production_transport_and_cookie(monkeypatch):
    monkeypatch.setattr('app.main.PRODUCTION', True)
    monkeypatch.setattr('app.main.SECURE', True)
    with TestClient(app) as http, TestClient(app, base_url='https://testserver') as https:
        assert http.get('/api/health').status_code == 400
        assert https.get('/api/health').headers['Strict-Transport-Security']
        response = register_verified(https, json={
            'notice_version': '2', 'health_consent': True, 'name': 'Production Cookie',
            'email': 'secure-cookie@example.com', 'password': 'production-test-password',
        })
        assert response.status_code == 201
        assert '; Secure' in response.headers['Set-Cookie']
        assert '; HttpOnly' in response.headers['Set-Cookie']
