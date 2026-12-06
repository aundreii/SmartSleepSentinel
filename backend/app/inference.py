"""Admin-only dataset inference; never load artifacts supplied by HTTP clients."""
import csv
import hashlib
import io
import logging
import math
import os
from pathlib import Path
from threading import Lock, BoundedSemaphore

ARTIFACT_DIR = Path(os.getenv('MODEL_DIR', str(Path(__file__).resolve().parents[1] / 'smart_sleep_sentinel_models' / 'portable_export')))
MAX_ROWS = 5000
MAX_BYTES = 2_000_000
MODEL_FILE = 'hybrid_xgboost_plus_ebm.pkl'
MODEL_NAME = 'Hybrid XGBoost + EBM'
_bundle = None
_load_lock = Lock()
_inference_slot = BoundedSemaphore(1)
NOTICE = 'Experimental model supplied in Smart_Sleep_Sentinel_Final_Results. Outputs are model labels, not diagnoses or clinical risk estimates. Inputs and predictions are saved in the connected workbook. Results are linked to a user only when selected by the Super Admin.'
EXPLANATION_LABELS = {
    'sleepage5c': 'Age', 'gender1': 'Gender', 'race1c': 'Race/ethnicity', 'bmi5c': 'BMI',
    'smkstat5': 'Smoking history', 'cursmk5': 'Current smoking', 'wrksched5': 'Work schedule',
    'extrahrs5': 'Extra work days', 'nap5': 'Nap frequency', 'epslpscl5c': 'ESS total',
    'hoostmeq5c': 'Modified MEQ total', 'trbleslpng5': 'Difficulty falling asleep',
    'wakeup5': 'Waking during the night', 'wakeearly5': 'Waking earlier than planned',
    'sleepy5': 'Daytime sleepiness', 'tired5': 'Feeling after waking',
    'bedtmwkday5c_minutes': 'Weekday bedtime', 'bedtmwkend5c_minutes': 'Weekend bedtime',
    'waketmwkday5c_minutes': 'Weekday wake-up time', 'waketmwkend5c_minutes': 'Weekend wake-up time',
    'weekday_sleep_hours': 'Weekday sleep duration', 'weekend_sleep_hours': 'Weekend sleep duration',
    'average_sleep_duration': 'Average sleep duration', 'sleep_duration_difference': 'Sleep-duration difference',
    'bedtime_shift_minutes': 'Bedtime shift', 'wake_time_shift_minutes': 'Wake-time shift',
    'maximum_schedule_shift': 'Maximum schedule shift', 'social_jetlag_minutes': 'Social jet lag',
    'weekday_sleep_midpoint': 'Weekday sleep midpoint', 'weekend_sleep_midpoint': 'Weekend sleep midpoint',
    'sleep_midpoint_shift': 'Sleep-midpoint shift',
}

class ModelUnavailable(Exception): pass
class ModelBusy(Exception): pass

def load_bundle():
    global _bundle
    with _load_lock:
        if _bundle is not None:
            return _bundle
        try:
            import joblib
            import numpy as np
            from app.hybrid_loader import load_hybrid
            model = load_hybrid(ARTIFACT_DIR / MODEL_FILE)
            features = joblib.load(ARTIFACT_DIR / 'selected_features.pkl')
            class_mapping = joblib.load(ARTIFACT_DIR / 'class_mapping.pkl')
            if not isinstance(features, list) or not features or not all(isinstance(f, str) for f in features) or len(set(features)) != len(features):
                raise ValueError('Invalid feature metadata')
            if list(model.feature_names_in_) != features:
                raise ValueError('Model feature order does not match metadata')
            if (not isinstance(class_mapping, dict) or not class_mapping
                    or not all(isinstance(k, int) and isinstance(v, str) and v.strip() for k, v in class_mapping.items())
                    or len(set(class_mapping.values())) != len(class_mapping)
                    or set(model.classes_.tolist()) != set(class_mapping)):
                raise ValueError('Class encoding mismatch')
            if 'preprocessor' not in model.named_steps:
                raise ValueError('Expected the complete fitted preprocessing pipeline')
            digest = hashlib.sha256()
            artifact_names = [MODEL_FILE, 'selected_features.pkl', 'class_mapping.pkl']
            if (ARTIFACT_DIR / 'export_manifest.json').exists():
                artifact_names += ['export_manifest.json', 'xgboost_0.ubj']
            for name in artifact_names:
                digest.update((ARTIFACT_DIR / name).read_bytes())
            _bundle = (model, features, class_mapping, digest.hexdigest()[:16])
            return _bundle
        except Exception as exc:
            logging.getLogger(__name__).exception('Model could not be loaded')
            if 'Application Control policy' in str(exc):
                raise ModelUnavailable('Windows Application Control blocked a required model dependency. Ask your Windows administrator to review the blocked Python/pandas component; then restart the backend.') from exc
            raise ModelUnavailable('Model unavailable. Check the backend model files and install requirements-model.txt, then restart the backend.') from exc

def model_status():
    try:
        model, features, class_mapping, version = load_bundle()
        return {'available': True, 'name': MODEL_NAME, 'version': version, 'features': features, 'labels': [class_mapping[key] for key in model.classes_], 'max_rows': MAX_ROWS, 'max_bytes': MAX_BYTES, 'message': NOTICE}
    except ModelUnavailable as exc:
        return {'available': False, 'message': str(exc), 'features': [], 'labels': []}

def parse_csv(text, features, allow_missing=False):
    if len(text.encode('utf-8')) > MAX_BYTES:
        raise ValueError('Choose a CSV no larger than 2 MB.')
    reader = csv.DictReader(io.StringIO(text.lstrip('\ufeff'), newline=''), strict=True)
    try:
        columns = reader.fieldnames or []
    except csv.Error as exc:
        raise ValueError('Invalid CSV formatting.') from exc
    if not columns or len(set(columns)) != len(columns) or any(not c.strip() for c in columns):
        raise ValueError('Use unique, non-empty CSV column names.')
    missing = [f for f in features if f not in columns]
    if missing:
        raise ValueError('Missing required columns: ' + ', '.join(missing))
    rows = []
    try:
        for number, row in enumerate(reader, 1):
            if number > MAX_ROWS:
                raise ValueError('Use up to 5,000 rows per request.')
            if None in row or any(v is None for v in row.values()):
                raise ValueError(f'Data row {number} does not match the header.')
            values = []
            for feature in features:
                try:
                    if allow_missing and not row[feature].strip():
                        values.append(float('nan'))
                        continue
                    value = float(row[feature])
                    if not math.isfinite(value): raise ValueError()
                except ValueError:
                    raise ValueError(f'Data row {number}: {feature} must contain a finite number; blanks are not accepted.')
                values.append(value)
            rows.append(values)
    except csv.Error as exc:
        raise ValueError('Invalid CSV formatting.') from exc
    if not rows: raise ValueError('Include at least one data row.')
    return rows

def _human_feature(name):
    return EXPLANATION_LABELS.get(name, name.replace('_', ' ').strip().capitalize())

def _transformed_feature_sources(preprocessor, features):
    """Map one-hot/transformed columns back to the original model inputs."""
    names = list(preprocessor.get_feature_names_out())
    sources = []
    for name in names:
        raw = name.split('__', 1)[-1]
        matches = [feature for feature in features if raw == feature or raw.startswith(feature + '_')]
        sources.append(max(matches, key=len) if matches else raw)
    return sources

def explain_ebm(model, frame, probabilities, class_mapping):
    """Return local EBM term contributions for each hybrid prediction.

    These are EBM score contributions, not causal effects and not a decomposition
    of the final stacking layer.
    """
    try:
        import numpy as np
        preprocessor = model.named_steps['preprocessor']
        stack = model.named_steps['model']
        ebm = stack.named_estimators_['ebm']
        transformed = preprocessor.transform(frame)
        terms = ebm.eval_terms(transformed)
        sources = _transformed_feature_sources(preprocessor, list(model.feature_names_in_))
        classes = list(model.classes_)
        explanations = []
        for row_index, row_terms in enumerate(terms):
            class_index = int(np.argmax(probabilities[row_index]))
            class_key = classes[class_index]
            contributions = row_terms[:, class_index]
            candidates = []
            for term_index, contribution in enumerate(contributions):
                value = float(contribution)
                if not np.isfinite(value) or abs(value) < 1e-8:
                    continue
                term_sources = list(dict.fromkeys(sources[index] for index in ebm.term_features_[term_index]))
                label = ' + '.join(_human_feature(source) for source in term_sources)
                values = [frame.iloc[row_index][source] for source in term_sources]
                candidates.append({
                    'name': ' + '.join(term_sources), 'label': label,
                    'value': values[0] if len(values) == 1 else values,
                    'contribution': round(value, 4),
                    'direction': 'increased' if value > 0 else 'decreased',
                    'text': f'{label} {"increased" if value > 0 else "decreased"} the {class_mapping[class_key]} EBM score ({value:+.2f}).',
                })
            candidates.sort(key=lambda item: abs(item['contribution']), reverse=True)
            top = candidates[:3]
            explanations.append({
                'method': 'Local EBM term contributions for the predicted class. Positive and negative values are model scores, not causal effects.',
                'predicted_class': class_mapping[class_key], 'factors': top,
                'summary': ' '.join(item['text'] for item in top) or 'No material EBM term contribution was available for this result.',
            })
        return explanations
    except Exception:
        logging.getLogger(__name__).exception('EBM explanation failed')
        return [None] * len(frame)

def analyze_csv(text, allow_missing=False):
    if not _inference_slot.acquire(blocking=False):
        raise ModelBusy('Another analysis is running. Please try again shortly.')
    try:
        model, features, class_mapping, version = load_bundle()
        rows = parse_csv(text, features, allow_missing=allow_missing)
        import pandas as pd
        import numpy as np
        from threadpoolctl import threadpool_limits
        with threadpool_limits(limits=1):
            try:
                frame = pd.DataFrame(rows, columns=features)
                probabilities = model.predict_proba(frame)
            except Exception as exc:
                logging.getLogger(__name__).exception('Model inference failed')
                raise ModelUnavailable('Model inference failed. Check the backend runtime and model files.') from exc
        if (probabilities.shape != (len(rows), len(class_mapping))
                or not np.isfinite(probabilities).all()
                or (probabilities < 0).any() or (probabilities > 1).any()
                or not np.allclose(probabilities.sum(axis=1), 1)):
            raise ModelUnavailable('The model returned invalid output.')
        labels = np.array([class_mapping[key] for key in model.classes_[probabilities.argmax(axis=1)]])
        counts = {label: int((labels == label).sum()) for label in class_mapping.values()}
        explanations = explain_ebm(model, frame, probabilities, class_mapping)
        return {'model': MODEL_NAME, 'version': version, 'experimental': True, 'row_count': len(rows), 'counts': counts,
                'predictions': [{'row': i + 1, 'label': str(label), 'probabilities': {class_mapping[key]: float(probabilities[i, j]) for j, key in enumerate(model.classes_)}, 'explanation': explanations[i]} for i, label in enumerate(labels)], 'message': NOTICE}
    finally:
        _inference_slot.release()
