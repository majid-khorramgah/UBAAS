
import pytest

from src.detection.exceptions import (
    DetectionError,
    DetectionInferenceError,
    DetectionModelError,
    DetectorConfigurationError,
    InvalidDetectionResultError,
    InvalidFrameError,
)


def test_all_detection_exceptions_inherit_from_base():
    exception_classes = [
        InvalidFrameError,
        DetectionModelError,
        DetectionInferenceError,
        InvalidDetectionResultError,
        DetectorConfigurationError,
    ]

    for exception_class in exception_classes:
        assert issubclass(exception_class, DetectionError)


def test_detection_error_inherits_from_exception():
    assert issubclass(DetectionError, Exception)


@pytest.mark.parametrize(
    "exception_class",
    [
        DetectionError,
        InvalidFrameError,
        DetectionModelError,
        DetectionInferenceError,
        InvalidDetectionResultError,
        DetectorConfigurationError,
    ],
)
def test_detection_exceptions_can_be_raised(exception_class):
    with pytest.raises(exception_class):
        raise exception_class("Test detection error")


@pytest.mark.parametrize(
    "exception_class",
    [
        InvalidFrameError,
        DetectionModelError,
        DetectionInferenceError,
        InvalidDetectionResultError,
        DetectorConfigurationError,
    ],
)
def test_specific_exceptions_can_be_caught_as_detection_error(
    exception_class,
):
    with pytest.raises(DetectionError):
        raise exception_class("Specific detection failure")


def test_detection_exception_preserves_error_message():
    message = "Invalid input frame."

    with pytest.raises(InvalidFrameError) as error:
        raise InvalidFrameError(message)

    assert str(error.value) == message
