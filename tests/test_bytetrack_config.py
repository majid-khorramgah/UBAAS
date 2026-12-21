"""Validation of user-configurable ByteTrack parameters."""
from dataclasses import FrozenInstanceError, replace

import pytest

from src.tracking import ByteTrackConfig, TrackerConfigurationError


def test_defaults_and_immutability():
    config = ByteTrackConfig()
    assert (config.track_high_thresh, config.track_low_thresh,
            config.new_track_thresh, config.track_buffer,
            config.match_thresh, config.fuse_score, config.class_id) == (.25, .1, .25, 30, .8, True, 0)
    with pytest.raises(FrozenInstanceError):
        config.track_buffer = 5


@pytest.mark.parametrize("name", ["track_high_thresh", "track_low_thresh", "new_track_thresh", "match_thresh"])
@pytest.mark.parametrize("value", [-.01, 1.01, float("nan"), float("inf"), True, "0.5", None])
def test_bad_thresholds(name, value):
    with pytest.raises(TrackerConfigurationError):
        replace(ByteTrackConfig(), **{name: value})


@pytest.mark.parametrize("kwargs", [
    {"track_low_thresh": .25}, {"track_low_thresh": .3}, {"track_high_thresh": .1},
    {"new_track_thresh": .2}, {"match_thresh": 0.0},
    {"track_buffer": 0}, {"track_buffer": -1}, {"track_buffer": 2**31},
    {"track_buffer": True}, {"track_buffer": 2.5}, {"track_buffer": "30"},
    {"fuse_score": 1}, {"fuse_score": None}, {"class_id": -1}, {"class_id": True},
    {"class_id": 1.0}, {"class_id": 2**24}, {"class_id": "0"},
])
def test_cross_field_and_integer_validation(kwargs):
    with pytest.raises(TrackerConfigurationError):
        ByteTrackConfig(**kwargs)


def test_supported_boundaries():
    c = ByteTrackConfig(track_low_thresh=0, track_high_thresh=1,
                        new_track_thresh=1, track_buffer=1, match_thresh=1,
                        fuse_score=False, class_id=2**24-1)
    assert c.track_high_thresh == 1.0
    assert type(c.track_low_thresh) is float
