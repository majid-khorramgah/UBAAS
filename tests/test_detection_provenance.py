"""Offline tests for local hashing and metadata capture (no model loading)."""

import hashlib

import pytest

from src.detection import YOLODetectorConfig, capture_yolo_provenance, file_sha256


def test_file_hash_streaming(tmp_path):
    p = tmp_path / "large.bin"
    data = b"abc" * 900000
    p.write_bytes(data)
    assert file_sha256(p) == hashlib.sha256(data).hexdigest()


def test_capture_checkpoint_source_and_settings(tmp_path):
    weights = tmp_path / "test.pt"
    weights.write_bytes(b"test bytes; not an executable checkpoint")
    source = tmp_path / "test.mp4"
    source.write_bytes(b"source")
    cfg = YOLODetectorConfig(model_path=weights, device="cpu", confidence_threshold=0.4,
                             classes=(0, 1), image_size=(640, 480))
    p = capture_yolo_provenance(cfg, source_path=source, runtime_details={"effective_device": "cpu"})
    assert p.backend == "ultralytics" and p.model_name == weights.name
    assert p.weights_sha256 == hashlib.sha256(weights.read_bytes()).hexdigest()
    assert p.source_sha256 == hashlib.sha256(source.read_bytes()).hexdigest()
    assert p.model_version == f"sha256:{p.weights_sha256}"
    assert p.timestamp_basis == "nominal_fps"
    assert p.configuration["model_path"] == weights.name
    assert p.configuration["classes"] == (0, 1)
    assert p.configuration["image_size"] == (640, 480)
    assert p.configuration["confidence_threshold"] == 0.4
    assert p.environment["runtime_details"] == {"effective_device": "cpu"}
    assert p.environment["python"]
    assert {"torch", "torchvision", "ultralytics", "opencv-python", "numpy"} <= p.environment["packages"].keys()


def test_capture_explicit_model_version_and_optional_source(tmp_path):
    p = tmp_path / "test.pt"
    p.write_bytes(b"test")
    provenance = capture_yolo_provenance(YOLODetectorConfig(model_path=p), model_version="experiment-1",
                                         timestamp_basis="pts")
    assert provenance.model_version == "experiment-1"
    assert provenance.timestamp_basis == "pts"
    assert provenance.source_sha256 is None


def test_missing_checkpoint_not_downloaded(tmp_path):
    with pytest.raises(FileNotFoundError):
        capture_yolo_provenance(YOLODetectorConfig(model_path=tmp_path / "missing.pt"))


def test_missing_source_not_silently_ignored(tmp_path):
    p = tmp_path / "test.pt"
    p.write_bytes(b"test")
    with pytest.raises(FileNotFoundError):
        capture_yolo_provenance(YOLODetectorConfig(model_path=p), source_path=tmp_path / "missing.mp4")


def test_wrong_checkpoint_extension(tmp_path):
    p = tmp_path / "test.txt"
    p.write_bytes(b"test")
    with pytest.raises(ValueError):
        capture_yolo_provenance(YOLODetectorConfig(model_path=p))


def test_invalid_config_and_runtime_details(tmp_path):
    with pytest.raises(TypeError):
        capture_yolo_provenance(object())
    with pytest.raises(TypeError):
        capture_yolo_provenance(YOLODetectorConfig(model_path=tmp_path / "test.pt"), runtime_details=[])


def test_missing_package_version_reported(tmp_path, monkeypatch):
    from importlib.metadata import PackageNotFoundError
    import src.detection.provenance as module
    def missing(package):
        raise PackageNotFoundError(package)
    monkeypatch.setattr(module, "version", missing)
    p = tmp_path / "test.pt"
    p.write_bytes(b"test")
    metadata = capture_yolo_provenance(YOLODetectorConfig(model_path=p))
    assert all(v is None for v in metadata.environment["packages"].values())
