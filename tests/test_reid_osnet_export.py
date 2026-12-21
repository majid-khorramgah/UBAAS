"""Native OSNet architecture, strict checkpoint validation and PT2 round trip."""
from dataclasses import replace
from pathlib import Path
import hashlib
import json
import os

import pytest
import torch

from src.reid.osnet_export import OSNetExportConfig, build_osnet_x1_0, load_osnet_checkpoint, export_osnet


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture(scope='module')
def checkpoint(tmp_path_factory):
    path = tmp_path_factory.mktemp('osnet-source') / 'fixture.pth'
    # Random model architecture is only a contract fixture, never a trained model.
    with torch.random.fork_rng():
        torch.manual_seed(92)
        model = build_osnet_x1_0()
        model.fc[0].bias.data.fill_(.1)
        state = model.state_dict()
        state['classifier.weight'] = torch.ones(3, 512)
        state['classifier.bias'] = torch.zeros(3)
        torch.save({'state_dict': {'module.'+key: value for key, value in state.items()}}, path)
    return path


def configuration(checkpoint, tmp_path):
    return OSNetExportConfig(checkpoint, digest(checkpoint), tmp_path/'model.pt2', 'test')


def test_native_architecture():
    model = build_osnet_x1_0()
    assert not model.training
    assert isinstance(model.classifier, torch.nn.Identity)
    assert len(model.state_dict()) == 565
    with torch.inference_mode():
        assert model(torch.ones(1, 3, 256, 128)).shape == (1, 512)


def test_checkpoint_all_features_loaded(checkpoint, tmp_path):
    model, report = load_osnet_checkpoint(configuration(checkpoint, tmp_path))
    assert report['loaded_feature_tensors'] == 565
    assert report['ignored_classifier_keys'] == ['classifier.bias','classifier.weight']
    original = torch.load(checkpoint, weights_only=True, map_location='cpu')['state_dict']
    assert all(torch.equal(t, original['module.'+k]) for k,t in model.state_dict().items())


@pytest.mark.parametrize('change', ['missing', 'unexpected', 'shape', 'dtype', 'nan', 'variance',
                                    'duplicate', 'non_tensor', 'classifier', 'head_geometry'])
def test_reject_invalid_checkpoint(checkpoint, tmp_path, change):
    state = dict(torch.load(checkpoint, weights_only=True, map_location='cpu')['state_dict'])
    key = 'module.fc.0.weight'
    if change == 'missing':
        del state[key]
    elif change == 'unexpected':
        state['module.some_unknown.weight'] = torch.zeros(1)
    elif change == 'shape':
        state[key] = torch.zeros(1)
    elif change == 'dtype':
        state[key] = state[key].double()
    elif change == 'nan':
        state[key][0,0] = float('nan')
    elif change == 'variance':
        state['module.conv1.bn.running_var'][0] = -1
    elif change == 'duplicate':
        state['fc.0.weight'] = state[key]
    elif change == 'non_tensor':
        state[key] = 'invalid'
    elif change == 'classifier':
        del state['module.classifier.bias']
    elif change == 'head_geometry':
        state['module.classifier.weight'] = torch.zeros(3, 2)
    path = tmp_path/'bad.pth'
    torch.save({'state_dict':state}, path)
    with pytest.raises(ValueError):
        load_osnet_checkpoint(configuration(path, tmp_path))


def test_wrong_hash_cleanup(checkpoint, tmp_path):
    cfg = replace(configuration(checkpoint, tmp_path), checkpoint_sha256='0'*64)
    with pytest.raises(ValueError, match='SHA-256'):
        export_osnet(cfg)
    assert not cfg.output.exists() and not cfg.manifest.exists()


@pytest.mark.parametrize('which', ['output', 'manifest'])
def test_output_collision(checkpoint, tmp_path, which):
    cfg = configuration(checkpoint, tmp_path)
    path = getattr(cfg, which)
    path.write_bytes(b'previous')
    with pytest.raises(FileExistsError):
        export_osnet(cfg)
    assert path.read_bytes() == b'previous'


def test_native_export_cli(checkpoint, tmp_path):
    from scripts.export_osnet import main
    cfg = configuration(checkpoint, tmp_path)
    assert main(['--checkpoint',str(checkpoint),'--checkpoint-sha256',cfg.checkpoint_sha256,
                 '--output',str(cfg.output),'--version',cfg.version]) == 0
    manifest = json.loads(cfg.manifest.read_text(encoding='utf-8'))
    assert manifest['export_sha256'] == digest(cfg.output)
    assert manifest['checkpoint_sha256'] == digest(checkpoint)
    assert manifest['embedding_dimension'] == 512
    assert len(manifest['parity']['probes']) == 3
    assert manifest['adapter_embedding_norm'] == pytest.approx(1)


def test_pretrained_osnet_opt_in(tmp_path):
    path, expected = os.getenv('UBAAS_OSNET_WEIGHTS'), os.getenv('UBAAS_OSNET_WEIGHTS_SHA256')
    if not path and not expected:
        pytest.skip('Set both UBAAS_OSNET_WEIGHTS and UBAAS_OSNET_WEIGHTS_SHA256 to verify a trusted pretrained checkpoint')
    assert path and expected, 'Provide both checkpoint path and trusted digest'
    cfg = OSNetExportConfig(Path(path), expected, tmp_path/'pretrained.pt2', 'pretrained-verification')
    report = export_osnet(cfg)
    assert report['loaded_feature_tensors'] == 565
    assert report['adapter_embedding_norm'] == pytest.approx(1)


def test_repack_preserves_tensor_state_and_provenance(checkpoint, tmp_path):
    from scripts.repack_osnet_checkpoint import repack
    output = tmp_path/'modern.pth'
    report = repack(checkpoint, digest(checkpoint), output)
    assert report['checkpoint_sha256'] == digest(output)
    assert report['tensors'] == 567
    cfg = configuration(output, tmp_path)
    model, metadata = load_osnet_checkpoint(cfg)
    assert metadata['repack']['source_sha256'] == digest(checkpoint)
    assert metadata['loaded_feature_tensors'] == 565


def test_repack_wrong_digest_and_collision(checkpoint, tmp_path):
    from scripts.repack_osnet_checkpoint import repack
    output = tmp_path/'modern.pth'
    with pytest.raises(ValueError, match='SHA-256'):
        repack(checkpoint, '0'*64, output)
    assert not output.exists()
    output.write_bytes(b'existing')
    with pytest.raises(FileExistsError):
        repack(checkpoint, digest(checkpoint), output)
    assert output.read_bytes() == b'existing'


def test_repack_invalid_tensor_state(tmp_path):
    from scripts.repack_osnet_checkpoint import repack
    source, output = tmp_path/'invalid.pth', tmp_path/'modern.pth'
    torch.save({'state_dict': {'wrong': 'not-a-tensor'}}, source)
    with pytest.raises(ValueError, match='tensor state_dict'):
        repack(source, digest(source), output)
    assert not output.exists()
