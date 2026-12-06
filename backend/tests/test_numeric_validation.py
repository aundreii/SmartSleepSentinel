from datetime import date
import pytest
from pydantic import ValidationError
from app.baseline import ProfileInput, complete
from app.main import LogInput
from app.workbook_api import AssessmentInput

PROFILE = dict(age=21, height_cm=176, weight_kg=84, chronotype_score=14)
LOG = dict(date=date.today(), bedtime='23:00', wake_time='07:00', latency=15, awakenings=0, quality=3, sleepiness=2, naps=0, caffeine=1, screen_time_before_bed_minutes=30, stress_level=0, alcohol_intake_servings=0, physical_activity_minutes=30)
ASSESSMENT = dict(assessment_date=date.today(), assessment_period_start=date.today(), assessment_period_end=date.today(), isi_score=10, ess_score=8, chronotype_score=14)
CASES = [(ProfileInput, PROFILE, k) for k in PROFILE if k not in ('height_cm','weight_kg')] + [(LogInput, LOG, k) for k in LOG if k not in ('date','bedtime','wake_time')] + [(AssessmentInput, ASSESSMENT, k) for k in ('isi_score','ess_score','chronotype_score')]

@pytest.mark.parametrize('model,payload,field', CASES)
@pytest.mark.parametrize('bad', [-1, 1.5, '1.5', float('nan'), float('inf'), True])
def test_reject_invalid_user_number(model,payload,field,bad):
    with pytest.raises(ValidationError): model(**(payload | {field:bad}))

@pytest.mark.parametrize('model,payload', [(ProfileInput,PROFILE),(LogInput,LOG),(AssessmentInput,ASSESSMENT)])
def test_accept_whole_numbers(model,payload):
    model(**payload)

def test_computed_duration_keeps_fraction():
    assert LogInput(**LOG).duration() == 7.75

def test_existing_fractional_profile_remains_completed():
    assert complete(dict(PROFILE, height_cm=176.5, weight_kg=84.5, baseline_version='baseline-v1', baseline_completed_at='2026-10-01'))

@pytest.mark.parametrize('field', ['height_cm','weight_kg'])
@pytest.mark.parametrize('value', [1.5, 175.25, '65.75'])
def test_allow_decimal_measurements(field,value):
    result=ProfileInput(**(PROFILE | {field:value}))
    assert getattr(result,field)==float(value)

@pytest.mark.parametrize('field', ['height_cm','weight_kg'])
@pytest.mark.parametrize('value', [-1, 0, float('nan'), float('inf'), True])
def test_reject_invalid_measurements(field,value):
    with pytest.raises(ValidationError): ProfileInput(**(PROFILE | {field:value}))
