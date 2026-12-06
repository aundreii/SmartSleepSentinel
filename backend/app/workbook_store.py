"""Direct, locked Excel storage for application records. Credentials stay in SQL."""
import json
import os
import shutil
import tempfile
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path

from filelock import FileLock, Timeout
from openpyxl import Workbook, load_workbook

DEFAULT_PATH = Path.home() / 'Downloads' / 'Smart_Sleep_Sentinel_Blank_Website_Dataset_Revised.xlsx'
SCHEMAS = {
    'Users_Baseline': 'user_id registration_date age gender height_cm weight_kg bmi work_schedule smoking_status caffeine_use alcohol_use physical_activity_level chronotype_score name email role birthdate'.split(),
    'Daily_Sleep_Logs': 'log_id user_id log_date bedtime wake_time sleep_duration_hours nap_duration_minutes screen_time_before_bed_minutes stress_level caffeine_intake_servings alcohol_intake_servings physical_activity_minutes sleep_quality_rating night_awakenings notes sleep_latency_minutes daytime_sleepiness'.split(),
    'Assessment_Records': 'assessment_id user_id assessment_date isi_score ess_score chronotype_score assessment_period_start assessment_period_end remarks'.split(),
    'Prediction_History': 'prediction_id user_id prediction_date monitoring_period_start monitoring_period_end predicted_class healthy_probability insomnia_probability hypersomnia_risk_probability circadian_risk_probability risk_level top_contributing_factor_1 top_contributing_factor_2 top_contributing_factor_3 recommendation_summary explanation_json model_version feature_record_id batch_id source_row'.split(),
    'Model_Ready_Features': 'sleepage5c gender1 race1c bmi5c smkstat5 cursmk5 wrksched5 extrahrs5 nap5 epslpscl5c hoostmeq5c trbleslpng5 wakeup5 wakeearly5 sleepy5 tired5 bedtmwkday5c_minutes bedtmwkend5c_minutes waketmwkday5c_minutes waketmwkend5c_minutes weekday_sleep_hours weekend_sleep_hours average_sleep_duration sleep_duration_difference bedtime_shift_minutes wake_time_shift_minutes maximum_schedule_shift social_jetlag_minutes weekday_sleep_midpoint weekend_sleep_midpoint sleep_midpoint_shift feature_record_id user_id feature_date batch_id source_row source_fields_json'.split(),
    'Submitted_Reports': 'id user_id submitted period status snapshot'.split(),
    'Report_Entries': ['report_id', 'entry_index', 'snapshot'],
    'Model_Input_Answers': ['id','user_id','version','assessment_date','completed_at','answers_json','hoostmeq5c'],
    'Monitoring_Status': ['user_id','evaluated_date','period_start','valid_log_count','awaiting_restart','status_json'],
    '_App_State': ['key', 'value'],
}

class WorkbookError(Exception):
    pass

def workbook_path():
    return Path(os.getenv('WORKBOOK_PATH', str(DEFAULT_PATH))).resolve()

def rows(book, sheet):
    ws = book[sheet]
    headers = [cell.value for cell in ws[1]]
    return [dict(zip(headers, values)) for values in ws.iter_rows(min_row=2, values_only=True)
            if any(v is not None and v != '' for v in values)]

def upsert(book, sheet, values, keys):
    ws = book[sheet]
    headers = [cell.value for cell in ws[1]]
    for field in values:
        if field not in headers:
            headers.append(field)
            ws.cell(1, len(headers), field)
    # Build row indexes once per transaction, including reusable template blanks.
    if not hasattr(book, '_record_indexes'):
        book._record_indexes = {}
    cache_key = (sheet, tuple(keys))
    if cache_key not in book._record_indexes:
        index, blanks = {}, []
        for number, row_values in enumerate(ws.iter_rows(min_row=2, values_only=True), 2):
            row = dict(zip(headers, row_values))
            if not any(v is not None and v != '' for v in row_values):
                blanks.append(number)
            else:
                index[tuple(row.get(k) for k in keys)] = number
        book._record_indexes[cache_key] = (index, blanks)
    index, blanks = book._record_indexes[cache_key]
    key = tuple(values[k] for k in keys)
    target = index.get(key)
    if target is None:
        target = blanks.pop(0) if blanks else ws.max_row + 1
        index[key] = target
    for key, value in values.items():
        if isinstance(value, str) and len(value) > 32767:
            raise WorkbookError('A value is too long for an Excel cell (32,767 characters maximum). Shorten it and retry.')
        cell = ws.cell(target, headers.index(key) + 1)
        cell.value = value
        if isinstance(value, str):
            cell.data_type = 's'
    return values

def next_id(book, sheet, field):
    return max((int(r[field]) for r in rows(book, sheet) if r.get(field) is not None), default=0) + 1

@contextmanager
def transaction(write=False):
    path = workbook_path()
    book = None
    temporary = None
    try:
        with FileLock(str(path) + '.lock', timeout=8):
            if path.exists():
                book = load_workbook(path)
                for sheet in list(SCHEMAS)[:5]:
                    if sheet not in book.sheetnames:
                        raise WorkbookError('The workbook is missing the ' + sheet + ' sheet.')
            elif os.getenv('WORKBOOK_CREATE') == '1':
                book = Workbook()
                book.remove(book.active)
            else:
                raise WorkbookError('The configured Excel workbook was not found. Restore it before saving.')
            for sheet, fields in SCHEMAS.items():
                if sheet not in book.sheetnames:
                    book.create_sheet(sheet).append(fields)
                else:
                    ws = book[sheet]
                    headers = [c.value for c in ws[1]]
                    if len(set(headers)) != len(headers) or any(not isinstance(h, str) or not h for h in headers):
                        raise WorkbookError('Invalid column headers in ' + sheet + '.')
                    for field in fields:
                        if field not in headers:
                            headers.append(field)
                            ws.cell(1, len(headers), field)
            book['_App_State'].sheet_state = 'hidden'
            yield book
            if write:
                if path.exists():
                    original = path.with_name(path.stem + '.before-app.xlsx')
                    if not original.exists():
                        shutil.copy2(path, original)
                fd, temporary = tempfile.mkstemp(prefix='.sleep-save-', suffix='.xlsx', dir=path.parent)
                os.close(fd)
                book.save(temporary)
                # Replace only after the entire ZIP workbook has been written.
                os.replace(temporary, path)
                temporary = None
    except WorkbookError:
        raise
    except (PermissionError, Timeout) as exc:
        raise WorkbookError('Excel workbook is busy. Close it in Excel, then try saving again. No workbook changes were saved.') from exc
    except Exception as exc:
        if isinstance(exc, (OSError, ValueError, KeyError)):
            raise WorkbookError('The workbook could not be read or saved. Check the file and available disk space, then retry.') from exc
        raise
    finally:
        if book is not None:
            book.close()
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)

LOG_MAP = {
    'id': 'log_id', 'date': 'log_date', 'bedtime': 'bedtime', 'wake_time': 'wake_time',
    'duration': 'sleep_duration_hours', 'naps': 'nap_duration_minutes',
    'caffeine': 'caffeine_intake_servings', 'quality': 'sleep_quality_rating',
    'awakenings': 'night_awakenings', 'notes': 'notes', 'latency': 'sleep_latency_minutes',
    'sleepiness': 'daytime_sleepiness', 'screen_time_before_bed_minutes': 'screen_time_before_bed_minutes',
    'stress_level': 'stress_level', 'alcohol_intake_servings': 'alcohol_intake_servings',
    'physical_activity_minutes': 'physical_activity_minutes',
}

def as_date(value):
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return value

def log_record(row):
    result = {key: row.get(column) for key, column in LOG_MAP.items()}
    result['date'] = as_date(result['date'])
    result.update({key: row.get(key) for key in ['assessment_id','ess_score','isi_score','assessment_date']})
    result['notes'] = result['notes'] or ''
    return result

def logs_for(user_id=None):
    with transaction() as book:
        result = [log_record(row) | {'user_id': row['user_id']} for row in rows(book, 'Daily_Sleep_Logs')
                  if user_id is None or row.get('user_id') == user_id]
    return sorted(result, key=lambda r: r['date'], reverse=True)

def save_log(user_id, data):
    values = data.model_dump(mode='json')
    with transaction(write=True) as book:
        old = next((r for r in rows(book, 'Daily_Sleep_Logs')
                    if r.get('user_id') == user_id and as_date(r.get('log_date')) == values['date']), None)
        record = {column: values.get(key) for key, column in LOG_MAP.items() if key not in ('id', 'duration')}
        record.update(log_id=old['log_id'] if old else next_id(book, 'Daily_Sleep_Logs', 'log_id'),
                      user_id=user_id, sleep_duration_hours=data.duration())
        from app.questionnaires import latest_completed
        assessment=latest_completed(book,user_id)
        for key in ['assessment_id','ess_score','isi_score','assessment_date']:
            record[key]=(old or {}).get(key) if old and old.get('assessment_id') else (assessment or {}).get(key)
        upsert(book, 'Daily_Sleep_Logs', record, ['log_id'])
        from app.monitoring import sync
        sync(book,user_id)
    return log_record(record)

def ensure_account(user, onboarding_required=False):
    with transaction() as book:
        found = next((r for r in rows(book, 'Users_Baseline') if r.get('user_id') == user.id), None)
    if found and not onboarding_required and all(found.get(k) == getattr(user, k) for k in ['name', 'email', 'role']):
        return
    with transaction(write=True) as book:
        values = dict(user_id=user.id, name=user.name, email=user.email, role=user.role)
        if onboarding_required:
            values['onboarding_required'] = True
        if not found:
            values['registration_date'] = date.today().isoformat()
        upsert(book, 'Users_Baseline', values, ['user_id'])

def migrate_existing(session, User, SleepLog, Report):
    """Import legacy records once; the workbook is authoritative afterwards."""
    with transaction() as book:
        if any(r['key'] == 'legacy_import_v1' for r in rows(book, '_App_State')):
            return
    from sqlalchemy import select
    with transaction(write=True) as book:
        if any(r['key'] == 'legacy_import_v1' for r in rows(book, '_App_State')):
            return
        existing_users = {r['user_id'] for r in rows(book, 'Users_Baseline')}
        for user in session.scalars(select(User)):
            if user.id not in existing_users:
                upsert(book, 'Users_Baseline', dict(user_id=user.id, name=user.name, email=user.email, role=user.role), ['user_id'])
        existing_logs = {(r['user_id'], as_date(r['log_date'])) for r in rows(book, 'Daily_Sleep_Logs')}
        for log in session.scalars(select(SleepLog)):
            if (log.user_id, log.date.isoformat()) not in existing_logs:
                record = {column: as_date(getattr(log, key, None)) for key, column in LOG_MAP.items()}
                record['log_id'] = next_id(book, 'Daily_Sleep_Logs', 'log_id')
                record['user_id'] = log.user_id
                upsert(book, 'Daily_Sleep_Logs', record, ['log_id'])
        existing_reports = {r['id'] for r in rows(book, 'Submitted_Reports')}
        for report in session.scalars(select(Report)):
            if report.id not in existing_reports:
                upsert(book, 'Submitted_Reports', dict(id=report.id, user_id=report.user_id,
                    submitted=report.submitted.isoformat() + 'Z', period=report.period,
                    status=report.status), ['id'])
                for index, entry in enumerate(report.snapshot):
                    upsert(book, 'Report_Entries', dict(report_id=report.id, entry_index=index, snapshot=json.dumps(entry)), ['report_id', 'entry_index'])
        upsert(book, '_App_State', {'key': 'legacy_import_v1', 'value': datetime.now().isoformat()}, ['key'])
