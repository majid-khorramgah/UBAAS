"""One-time safe repack of a known legacy tensor checkpoint into torch ZIP format.

Run this in a separate PyTorch 2.6 CPU environment if the source is legacy.
Never falls back to unrestricted pickle, downloads, or overwrites.
"""
import argparse
from collections.abc import Mapping
import hashlib
import io
import json
from pathlib import Path
import pickle
import re
import zipfile


def repack(checkpoint, expected, output):
    import torch
    checkpoint, output = Path(checkpoint), Path(output)
    if not re.fullmatch(r'[0-9a-fA-F]{64}', expected):
        raise ValueError('Expected a trusted checkpoint SHA-256')
    if checkpoint.resolve() == output.resolve() or output.exists():
        raise FileExistsError('Choose a new output path')
    with checkpoint.open('rb') as handle:
        data = handle.read(128 * 1024 * 1024 + 1)
    if not data or len(data) > 128 * 1024 * 1024:
        raise ValueError('Checkpoint exceeds size limit or is empty')
    if hashlib.sha256(data).hexdigest() != expected.lower():
        raise ValueError('Checkpoint SHA-256 mismatch')
    is_zip = zipfile.is_zipfile(io.BytesIO(data))
    if not is_zip and not str(torch.__version__).startswith('2.6.0'):
        raise ValueError('Legacy repack requires the separate PyTorch 2.6.0 CPU environment')
    try:
        raw = torch.load(io.BytesIO(data), map_location='cpu', weights_only=True)
    except pickle.UnpicklingError as exc:
        raise ValueError('Safe tensor loading failed; do not disable weights_only') from exc
    state = raw.get('state_dict', raw) if isinstance(raw, Mapping) else raw
    if (not isinstance(state, Mapping) or not state
            or any(not isinstance(k, str) or not isinstance(v, torch.Tensor)
                   for k, v in state.items())):
        raise ValueError('Expected a tensor state_dict')
    state = dict(state)
    provenance = {'source_sha256': expected.lower(), 'repack_torch_version': str(torch.__version__)}
    created = False
    try:
        with output.open('xb') as handle:
            created = True
            torch.save({'state_dict': state, 'ubaas_repack': provenance}, handle,
                       _use_new_zipfile_serialization=True)
            handle.flush()
        new_data = output.read_bytes()
        if not zipfile.is_zipfile(io.BytesIO(new_data)):
            raise ValueError('Output is not in ZIP format')
        recovered = torch.load(io.BytesIO(new_data), map_location='cpu', weights_only=True)
        other = recovered['state_dict']
        if set(state) != set(other) or any(
                a.shape != other[k].shape or a.dtype != other[k].dtype
                or not torch.equal(a, other[k]) for k, a in state.items()):
            raise ValueError('Tensor round-trip mismatch')
        if recovered['ubaas_repack'] != provenance:
            raise ValueError('Provenance round-trip mismatch')
    except BaseException:
        if created:
            output.unlink(missing_ok=True)
        raise
    return {**provenance, 'checkpoint_sha256': hashlib.sha256(new_data).hexdigest(),
            'tensors': len(state)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--checkpoint', type=Path, required=True)
    parser.add_argument('--checkpoint-sha256', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    print(json.dumps(repack(args.checkpoint, args.checkpoint_sha256, args.output),
                     indent=2, allow_nan=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
