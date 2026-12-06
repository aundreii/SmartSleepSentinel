import json
import shutil
import warnings
from pathlib import Path

import pytest
from app.hybrid_loader import load_hybrid
from app.inference import ARTIFACT_DIR, MODEL_FILE


def test_portable_load_without_compatibility_warnings():
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        model = load_hybrid(ARTIFACT_DIR / MODEL_FILE)
    assert model.classes_.tolist() == [0, 1, 2, 3]
    assert len(model.feature_names_in_) == 31
    assert not caught, [str(w.message) for w in caught]


def test_portable_integrity_failure_does_not_fall_back(tmp_path):
    for name in [MODEL_FILE, 'selected_features.pkl', 'class_mapping.pkl', 'xgboost_0.ubj', 'export_manifest.json']:
        shutil.copy2(ARTIFACT_DIR / name, tmp_path / name)
    with (tmp_path / 'xgboost_0.ubj').open('ab') as handle:
        handle.write(b'changed')
    with pytest.raises(ValueError, match='integrity check failed'):
        load_hybrid(tmp_path / MODEL_FILE)


def test_portable_rejects_unknown_component_layout(tmp_path):
    manifest = json.loads((ARTIFACT_DIR / 'export_manifest.json').read_text())
    manifest['components'][0]['location'] = 'unknown'
    (tmp_path / 'export_manifest.json').write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match='component layout'):
        load_hybrid(tmp_path / MODEL_FILE)
