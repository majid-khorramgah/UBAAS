
import pytest
from pathlib import Path

from src.detection.yolo_config import YOLODetectorConfig


class TestYOLODetectorConfig:

    def test_default_configuration(self):
        config = YOLODetectorConfig()

        assert config.model_path == Path("models/yolo/yolo11n.pt")
        assert config.confidence_threshold == 0.25
        assert config.iou_threshold == 0.45
        assert config.image_size == 640
        assert config.device is None
        assert config.classes == (0,)
        assert config.max_detections == 300
        assert config.half is False

    def test_custom_configuration(self):
        config = YOLODetectorConfig(
            model_path="models/custom.pt",
            confidence_threshold=0.5,
            iou_threshold=0.6,
            image_size=1280,
            device="cuda:0",
            classes=[0, 1],
            max_detections=100,
            half=True,
        )

        assert config.model_path == Path("models/custom.pt")
        assert config.confidence_threshold == 0.5
        assert config.iou_threshold == 0.6
        assert config.image_size == 1280
        assert config.device == "cuda:0"
        assert config.classes == (0, 1)
        assert config.max_detections == 100
        assert config.half is True

    def test_image_size_tuple(self):
        config = YOLODetectorConfig(image_size=(640, 480))

        assert config.image_size == (640, 480)

    def test_image_size_list_is_normalized(self):
        config = YOLODetectorConfig(image_size=[640, 480])

        assert config.image_size == (640, 480)

    def test_model_path_is_normalized(self):
        config = YOLODetectorConfig(model_path="weights.pt")

        assert isinstance(config.model_path, Path)

    def test_none_classes(self):
        config = YOLODetectorConfig(classes=None)

        assert config.classes is None

    def test_classes_are_normalized(self):
        config = YOLODetectorConfig(classes=[0, 2, 5])

        assert config.classes == (0, 2, 5)

    @pytest.mark.parametrize(
        "value",
        [-0.1, 1.1, float("nan"), float("inf"), True],
    )
    def test_invalid_confidence_threshold(self, value):
        with pytest.raises(ValueError):
            YOLODetectorConfig(confidence_threshold=value)

    @pytest.mark.parametrize(
        "value",
        [-0.1, 1.1, float("nan"), float("inf"), True],
    )
    def test_invalid_iou_threshold(self, value):
        with pytest.raises(ValueError):
            YOLODetectorConfig(iou_threshold=value)

    @pytest.mark.parametrize(
        "value",
        [0, -1, True, (640,), (640, 480, 320), (640, 0), (640, -1)],
    )
    def test_invalid_image_size(self, value):
        with pytest.raises((ValueError, TypeError)):
            YOLODetectorConfig(image_size=value)

    @pytest.mark.parametrize(
        "device",
        ["", "gpu", "cuda:-1", "cuda:abc", True, -1],
    )
    def test_invalid_device(self, device):
        with pytest.raises((ValueError, TypeError)):
            YOLODetectorConfig(device=device)

    @pytest.mark.parametrize(
        "classes",
        [[], [-1], [0, 0], [True], "person", 0],
    )
    def test_invalid_classes(self, classes):
        with pytest.raises((ValueError, TypeError)):
            YOLODetectorConfig(classes=classes)

    @pytest.mark.parametrize(
        "value",
        [0, -1, 1.5, True],
    )
    def test_invalid_max_detections(self, value):
        with pytest.raises(ValueError):
            YOLODetectorConfig(max_detections=value)

    def test_invalid_model_path_type(self):
        with pytest.raises(TypeError):
            YOLODetectorConfig(model_path=123)

    def test_empty_model_path(self):
        with pytest.raises(ValueError):
            YOLODetectorConfig(model_path=" ")

    def test_half_must_be_boolean(self):
        with pytest.raises(TypeError):
            YOLODetectorConfig(half=1)

    def test_configuration_is_immutable(self):
        config = YOLODetectorConfig()

        with pytest.raises(AttributeError):
            config.confidence_threshold = 0.5
