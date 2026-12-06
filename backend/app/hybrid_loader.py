"""Load trusted hybrid bundles, preferring the verified portable XGBoost export.

The fallback reads the unchanged model object embedded in XGBoost's UBJSON
snapshot through its portable model API. Training configuration is not restored;
this application only performs inference. No global pickle hooks are modified.
"""
import os
import json
import hashlib
from pathlib import Path
import joblib
from joblib.numpy_pickle import NumpyUnpickler
from xgboost import Booster
from xgboost.core import XGBoostError


class InferenceBooster(Booster):
    def __setstate__(self, state):
        raw = bytes(state['handle'])
        marker = b'L' + (5).to_bytes(8, 'big') + b'Model'
        config = b'{L' + (6).to_bytes(8, 'big') + b'Config{'
        if not raw.startswith(config) or raw.count(marker) != 1 or not raw.endswith(b'}}'):
            raise ValueError('Unsupported XGBoost snapshot layout; re-export the model in its training environment.')
        model_bytes = raw[raw.index(marker) + len(marker):-1]
        if not model_bytes.startswith(b'{'):
            raise ValueError('Missing embedded XGBoost model.')
        self.__init__()
        self.load_model(bytearray(model_bytes))
        self.__dict__.update({key: value for key, value in state.items() if key != 'handle'})


class _InferenceUnpickler(NumpyUnpickler):
    def find_class(self, module, name):
        if (module, name) == ('xgboost.core', 'Booster'):
            return InferenceBooster
        return super().find_class(module, name)


class _PortableBooster(Booster):
    """Restore Python metadata without deserializing a version-specific snapshot."""
    def __setstate__(self, state):
        self.__init__()
        self.__dict__.update({key: value for key, value in state.items() if key != 'handle'})


class _PortableUnpickler(NumpyUnpickler):
    def find_class(self, module, name):
        if (module, name) == ('xgboost.core', 'Booster'):
            return _PortableBooster
        return super().find_class(module, name)


def load_portable(path):
    manifest = json.loads((path.parent / 'export_manifest.json').read_text())
    expected = [{'location': 'pipeline.steps[1][1].estimators_[0]', 'file': 'xgboost_0.ubj'}]
    if manifest.get('components') != expected:
        raise ValueError('Unsupported portable hybrid component layout.')
    for name in [path.name, 'selected_features.pkl', 'class_mapping.pkl', 'xgboost_0.ubj']:
        digest = hashlib.sha256((path.parent / name).read_bytes()).hexdigest()
        if manifest.get('sha256', {}).get(name) != digest:
            raise ValueError('Portable model integrity check failed: ' + name)
    with path.open('rb') as handle:
        model = _PortableUnpickler(str(path), handle, ensure_native_byte_order=True).load()
    booster = model.steps[1][1].estimators_[0].get_booster()
    if not isinstance(booster, _PortableBooster):
        raise ValueError('Portable XGBoost component was not restored.')
    booster.load_model(path.parent / 'xgboost_0.ubj')
    if model.classes_.tolist() != manifest.get('classes'):
        raise ValueError('Portable model class order mismatch.')
    return model


def load_hybrid(path):
    path = Path(path)
    if (path.parent / 'export_manifest.json').exists():
        return load_portable(path)
    try:
        return joblib.load(path)
    except XGBoostError as exc:
        if os.name != 'nt' or 'input stream corrupted' not in str(exc):
            raise
        with open(path, 'rb') as handle:
            return _InferenceUnpickler(str(path), handle, ensure_native_byte_order=True).load()
