import hashlib
import json
from pathlib import Path
import pytest
from src.reid import load_reference_dataset, ReferenceLabel

EXAMPLE = Path(__file__).resolve().parents[1] / 'docs/examples/reid_reference_dataset.example.json'


def test_example():
    result = load_reference_dataset(EXAMPLE)
    assert result.sha256 == hashlib.sha256(EXAMPLE.read_bytes()).hexdigest()
    assert tuple(p.label for p in result.reference.pairs) == tuple(ReferenceLabel)
    assert result.reference.video_id == 1


@pytest.mark.parametrize('field,value', [('schema_version', True), ('schema_version', 2), ('video_id', False), ('video_id', 0), ('tracking_session_id', ''), ('reference_id', ''), ('annotation_source', ''), ('version', None), ('pairs', {}), ('extra', 1)])
def test_invalid_metadata(tmp_path, field, value):
    data = json.loads(EXAMPLE.read_text())
    data[field] = value
    path = tmp_path / 'ref.json'
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        load_reference_dataset(path)


@pytest.mark.parametrize('pair', [{'previous_tracker_id':0,'following_tracker_id':0,'label':'positive'}, {'previous_tracker_id':0,'following_tracker_id':1,'label':'positive'}, {'previous_tracker_id':3,'following_tracker_id':4,'label':'unlabelled'}, {'previous_tracker_id':True,'following_tracker_id':4,'label':'negative'}, {}])
def test_invalid_pair(tmp_path, pair):
    data = json.loads(EXAMPLE.read_text())
    data['pairs'].append(pair)
    path = tmp_path / 'ref.json'
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        load_reference_dataset(path)


def test_duplicate_json_key(tmp_path):
    path = tmp_path / 'ref.json'
    path.write_text('{"schema_version":1,"schema_version":1}')
    with pytest.raises(ValueError, match='Duplicate JSON key'):
        load_reference_dataset(path)


def test_empty_pairs(tmp_path):
    data = json.loads(EXAMPLE.read_text())
    data['pairs'] = []
    path = tmp_path / 'ref.json'
    path.write_text(json.dumps(data))
    assert load_reference_dataset(path).reference.pairs == ()
