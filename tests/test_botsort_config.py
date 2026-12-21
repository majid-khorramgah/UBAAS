"""BoT-SORT configuration and explicit algorithm selection."""
from dataclasses import FrozenInstanceError, replace

import numpy as np
import pytest

from src.tracking import (
    BoTSortConfig, BoTSortTracker, ByteTrackConfig, ByteTrackTracker,
    TrackerConfigurationError, create_tracker,
)


def test_defaults():
    config = BoTSortConfig()
    assert (config.track_high_thresh, config.track_low_thresh, config.new_track_thresh,
            config.track_buffer, config.match_thresh, config.fuse_score, config.class_id) == (
            .25, .1, .25, 30, .8, True, 0)
    assert config.gmc_method == "sparseOptFlow" and config.with_reid is False
    assert not isinstance(config, ByteTrackConfig)
    with pytest.raises(FrozenInstanceError):
        config.gmc_method = "none"


@pytest.mark.parametrize("method", ["none", "sparseOptFlow"])
def test_valid_methods(method):
    assert BoTSortConfig(gmc_method=method).gmc_method == method


@pytest.mark.parametrize("method", ["", "None", None, True, "orb", "sift", "ecc", "bad", []])
def test_unsupported_methods(method):
    with pytest.raises(TrackerConfigurationError, match="gmc_method"):
        BoTSortConfig(gmc_method=method)


@pytest.mark.parametrize("value", [True, 1, 0, "false", None, []])
def test_reid_not_silently_enabled(value):
    with pytest.raises(TrackerConfigurationError, match="Phase 9"):
        BoTSortConfig(with_reid=value)


@pytest.mark.parametrize("kwargs", [
    {"track_high_thresh": float("nan")}, {"track_low_thresh": .4},
    {"new_track_thresh": .2}, {"track_buffer": True}, {"track_buffer": 0},
    {"match_thresh": 0}, {"fuse_score": 1}, {"class_id": -1},
    {"class_id": 2**24}, {"track_high_thresh": "0.5"},
])
def test_shared_association_settings_validated(kwargs):
    with pytest.raises(TrackerConfigurationError):
        BoTSortConfig(**kwargs)


def test_custom_config_and_replace():
    config = BoTSortConfig(track_buffer=8, class_id=3, fuse_score=False, gmc_method="none")
    other = replace(config, track_buffer=12)
    assert other.track_buffer == 12 and config.track_buffer == 8
    assert other.class_id == 3 and not other.fuse_score


@pytest.mark.parametrize("name,cls", [("bytetrack", ByteTrackTracker), ("botsort", BoTSortTracker)])
def test_factory_selects_real_adapter_and_fresh_session(name, cls):
    with create_tracker(name) as a, create_tracker(name) as b:
        assert isinstance(a, cls) and isinstance(b, cls)
        assert a.tracker_name == name
        assert a.tracking_session_id != b.tracking_session_id


@pytest.mark.parametrize("name", ["", "BoT-SORT", "BYTE", "unknown", None, 1, [],
                                  np.array(["bytetrack", "botsort"])])
def test_factory_rejects_noncanonical_name(name):
    with pytest.raises(TrackerConfigurationError):
        create_tracker(name)


@pytest.mark.parametrize("name,config", [
    ("bytetrack", BoTSortConfig()), ("botsort", ByteTrackConfig()),
    ("botsort", {}), ("bytetrack", {}),
])
def test_factory_rejects_mismatched_configuration(name, config):
    with pytest.raises(TrackerConfigurationError):
        create_tracker(name, config)


def test_factory_preserves_explicit_config():
    config = BoTSortConfig(gmc_method="none", track_buffer=4)
    with create_tracker("botsort", config) as tracker:
        assert tracker.config is config and not tracker.requires_image
