"""Public exception hierarchy is independent of tracker implementation."""

import pytest

from src.tracking import (
    TrackingError, InvalidTrackingInputError, MissingTrackingImageError,
    TrackingSequenceError, InvalidTrackingResultError, TrackerConfigurationError,
    TrackerInitializationError, TrackingUpdateError, TrackerStateError,
    TrackerClosedError, TrackerResetRequiredError, TrackerResetError,
    TrackerResourceError,
)

ERRORS = [
    TrackingError, InvalidTrackingInputError, MissingTrackingImageError,
    TrackingSequenceError, InvalidTrackingResultError, TrackerConfigurationError,
    TrackerInitializationError, TrackingUpdateError, TrackerStateError,
    TrackerClosedError, TrackerResetRequiredError, TrackerResetError,
    TrackerResourceError,
]


@pytest.mark.parametrize("error_type", ERRORS)
def test_all_tracking_exceptions_are_catchable(error_type):
    assert issubclass(error_type, TrackingError)
    assert issubclass(error_type, Exception)
    with pytest.raises(TrackingError) as caught:
        raise error_type("example message")
    assert type(caught.value) is error_type and str(caught.value) == "example message"


@pytest.mark.parametrize("specific,base", [
    (MissingTrackingImageError, InvalidTrackingInputError),
    (TrackingSequenceError, InvalidTrackingInputError),
    (TrackerClosedError, TrackerStateError),
    (TrackerResetRequiredError, TrackerStateError),
])
def test_specific_exception_subhierarchies(specific, base):
    assert issubclass(specific, base)
    with pytest.raises(base):
        raise specific("specific error")


def test_tracking_exceptions_preserve_chained_cause():
    original = RuntimeError("underlying backend error")
    with pytest.raises(TrackingUpdateError) as caught:
        try:
            raise original
        except RuntimeError as exc:
            raise TrackingUpdateError("wrapped update") from exc
    assert caught.value.__cause__ is original
