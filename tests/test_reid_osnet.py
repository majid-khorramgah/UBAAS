import hashlib
from dataclasses import replace
import numpy as np
import pytest
import torch
from src.reid import OSNetConfig, OSNetExtractor, ReIDError, ObservationKey, ReIDInput
from src.detection.models import BoundingBox, FrameInput


class FixtureNet(torch.nn.Module):
    def forward(self, x):
        return x.mean(dim=(2, 3))


@pytest.fixture
def config(tmp_path):
    path = tmp_path / 'fixture.pt2'
    torch.export.save(torch.export.export(FixtureNet().eval(), (torch.ones(1, 3, 256, 128),), strict=False), path)
    return OSNetConfig(path, hashlib.sha256(path.read_bytes()).hexdigest(), 'fixture', dimension=3)


def test_extract(config):
    image = np.zeros((20, 20, 3), dtype=np.uint8)
    image[:, :, 2] = 255
    item = ReIDInput(ObservationKey(1, 's', 1, 0, 0.), FrameInput(0, 0., image), BoundingBox(0, 0, 20, 20))
    with OSNetExtractor(config) as extractor:
        result = extractor.extract(item)
        expected = np.array([(1-.485)/.229, -.456/.224, -.406/.225])
        assert result.vector == pytest.approx(expected / np.linalg.norm(expected), abs=1e-5)
        assert result.model.fingerprint.startswith(config.sha256)
    assert extractor.is_closed
    with pytest.raises(ReIDError):
        extractor.extract(item)


@pytest.mark.parametrize('change', [{'sha256':'0'*64}, {'dimension':4}, {'model_path':'missing.pt2'}, {'device':'cuda:999999'}])
def test_initialization_failure(config, change):
    with pytest.raises(ReIDError):
        OSNetExtractor(replace(config, **change))


@pytest.mark.parametrize('change', [{'sha256':'bad'}, {'version':''}, {'dimension':0}, {'dimension':True}, {'device':'auto'}])
def test_config_validation(config, change):
    with pytest.raises(ValueError):
        replace(config, **change)


def test_legacy_suffix_rejected(config):
    with pytest.raises(ValueError):
        replace(config, model_path='legacy.pt')


def test_invalid_export(tmp_path, config):
    path = tmp_path / 'invalid.pt2'
    path.write_bytes(b'not an exported program')
    with pytest.raises(ReIDError):
        OSNetExtractor(replace(config, model_path=path, sha256=hashlib.sha256(path.read_bytes()).hexdigest()))


def test_exported_parameter_model(tmp_path, config):
    class Net(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.weight = torch.nn.Parameter(torch.ones(3))
        def forward(self, x):
            return x.mean(dim=(2, 3)) * self.weight
    path = tmp_path / 'parameter.pt2'
    torch.export.save(torch.export.export(Net().eval(), (torch.ones(1, 3, 256, 128),), strict=False), path)
    with OSNetExtractor(replace(config, model_path=path, sha256=hashlib.sha256(path.read_bytes()).hexdigest())) as extractor:
        assert extractor.model.dimension == 3
