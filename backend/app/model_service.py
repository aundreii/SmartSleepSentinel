"""Temporary dataset validation. A trained artifact is required for inference."""
import csv
import io

CANDIDATE_FEATURES = ['sleepage5c', 'gender1', 'race1c', 'bmi5c', 'smkstat5', 'cursmk5', 'bedtmwkday5c', 'waketmwkday5c', 'wkdaysleepdur5c', 'wkdaysleepdur5t', 'bedtmwkend5c', 'waketmwkend5c', 'wkendsleepdur5c', 'nap5', 'wrksched5', 'extrahrs5', 'epslpscl5c', 'hoostmeq5c']

def preview_csv(text: str) -> dict:
    reader = csv.DictReader(io.StringIO(text.lstrip('\ufeff')))
    columns = reader.fieldnames or []
    if not columns or len(columns) != len(set(columns)) or any(not c.strip() for c in columns):
        raise ValueError('Use a CSV with unique, non-empty column names.')
    matched = [column for column in CANDIDATE_FEATURES if column in columns]
    if not matched: raise ValueError('No columns match the training script. Include original dataset column names, such as sleepage5c.')
    missing = {column: 0 for column in matched}
    count = 0
    try:
        for row in reader:
            count += 1
            if count > 1000: raise ValueError('Preview supports up to 1,000 rows. Split larger files into smaller samples.')
            if None in row or any(value is None for value in row.values()): raise ValueError('Some CSV rows do not match the header column count.')
            for column in matched:
                if not row[column].strip(): missing[column] += 1
    except csv.Error:
        raise ValueError('The CSV could not be read. Check its formatting.')
    if not count: raise ValueError('Include at least one data row.')
    return {'mode': 'dataset_preview', 'model_connected': False, 'row_count': count, 'matched_features': matched, 'other_candidate_features': [c for c in CANDIDATE_FEATURES if c not in matched], 'blank_values': missing, 'target_present': 'insmnia5' in columns, 'message': 'Dataset structure checked. No predictions were generated. The final input schema depends on the trained model.'}

def predict_sleep(logs: list[dict]) -> dict:
    # Map validated log fields to the trained model schema here.
    return {'available': False, 'message': 'Model integration is not configured.'}
