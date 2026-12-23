"""Content-addressed, read-only prediction records. Hashes are not signatures."""
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from pathlib import Path
import re

SCHEMA = 'ubaas-prediction-provenance-v1'
MAX_BYTES = 16 * 1024 * 1024


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'),
                      ensure_ascii=True, allow_nan=False).encode('ascii')


def check_hash(value):
    if not isinstance(value, str) or not re.fullmatch('[a-f0-9]{64}', value):
        raise ValueError('Expected SHA256')


@dataclass(frozen=True, slots=True)
class PredictionRecord:
    payload: bytes
    sha256: str

    def __post_init__(self):
        check_hash(self.sha256)
        if type(self.payload) is not bytes or len(self.payload) > MAX_BYTES:
            raise ValueError('Invalid payload size or type')
        if sha256(self.payload).hexdigest() != self.sha256:
            raise ValueError('Payload hash mismatch')
        data = json.loads(self.payload)
        if canonical(data) != self.payload or not isinstance(data, dict):
            raise ValueError('Noncanonical payload')
        if data.get('schema') != SCHEMA or data.get('eligible_for_training') is not False:
            raise ValueError('Invalid schema or approval state')
        if data.get('kind') not in ('recognition', 'temporal'):
            raise ValueError('Invalid record kind')
        check_hash(data.get('code_sha256'))
        if not isinstance(data.get('prediction'), dict) or not isinstance(data.get('settings'), dict):
            raise ValueError('Missing prediction or settings')

    @property
    def eligible_for_training(self):
        return False

    def data(self):
        return json.loads(self.payload)


def capture(prediction, *, code_sha256, settings, environment):
    """Capture actual phase 14.1/14.6 contracts; caller supplies runtime metadata.

    No claim that supplied metadata or weights were independently verified.
    """
    from .recognition import RecognitionResult
    from .temporal_events import TemporalProposal
    check_hash(code_sha256)
    if not isinstance(settings, dict) or not isinstance(environment, dict):
        raise ValueError('Expected settings and environment mappings')
    if isinstance(prediction, RecognitionResult):
        kind = 'recognition'
        check_hash(prediction.input_sha256)
    elif isinstance(prediction, TemporalProposal):
        kind = 'temporal'
        for h in prediction.input_hashes:
            check_hash(h)
    else:
        raise TypeError('Unsupported prediction contract')
    check_hash(prediction.video_sha256)
    payload = canonical(dict(schema=SCHEMA, kind=kind, eligible_for_training=False,
                             code_sha256=code_sha256, settings=settings,
                             environment=environment, prediction=asdict(prediction)))
    return PredictionRecord(payload, sha256(payload).hexdigest())


def save(record, path):
    if not isinstance(record, PredictionRecord):
        raise TypeError('Expected PredictionRecord')
    # Exclusive creation; never overwrite existing evidence.
    with Path(path).open('xb') as f:
        f.write(record.sha256.encode('ascii') + b'\n' + record.payload)


def load(path, *, expected_sha256):
    check_hash(expected_sha256)
    with Path(path).open('rb') as f:
        raw = f.read(MAX_BYTES + 66)
    if len(raw) > MAX_BYTES + 65:
        raise ValueError('Record too large')
    header, sep, payload = raw.partition(b'\n')
    if not sep or header != expected_sha256.encode('ascii'):
        raise ValueError('Unexpected record hash')
    return PredictionRecord(payload, expected_sha256)
