"""Model-independent run provenance and a YOLO metadata capture helper."""

from dataclasses import asdict, dataclass
from hashlib import sha256
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
import platform

from src.detection.yolo_config import YOLODetectorConfig


@dataclass(frozen=True)
class DetectionRunProvenance:
    """Metadata for one model execution; the repository snapshots JSON values."""

    backend: str
    model_name: str
    model_version: str
    configuration: dict
    environment: dict
    timestamp_basis: str
    weights_sha256: str | None = None
    source_sha256: str | None = None


def file_sha256(path: str | Path) -> str:
    """Hash local file bytes in bounded chunks; never load or execute a model."""
    digest = sha256()
    with Path(path).expanduser().open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def capture_yolo_provenance(
    config: YOLODetectorConfig,
    *,
    source_path: str | Path | None = None,
    model_version: str | None = None,
    timestamp_basis: str = "nominal_fps",
    runtime_details: dict | None = None,
) -> DetectionRunProvenance:
    """Capture config, local hashes and installed versions without loading YOLO.

    The caller must pass the actual checkpoint/source and supply observed
    runtime details (e.g. effective device) if available. A configured device
    is not necessarily the device eventually selected by the backend.
    """
    if not isinstance(config, YOLODetectorConfig):
        raise TypeError("Expected YOLODetectorConfig.")
    if runtime_details is not None and not isinstance(runtime_details, dict):
        raise TypeError("runtime_details must be a dictionary.")
    checkpoint = config.model_path.expanduser().resolve()
    if checkpoint.suffix.lower() != ".pt":
        raise ValueError("A local .pt checkpoint is required.")
    weights_hash = file_sha256(checkpoint)
    source_hash = file_sha256(source_path) if source_path is not None else None
    settings = asdict(config)
    # Keep the checkpoint basename and content identity, not a local absolute path.
    settings["model_path"] = checkpoint.name
    packages = {}
    for package in ("ultralytics", "torch", "torchvision", "opencv-python", "numpy"):
        try:
            packages[package] = version(package)
        except PackageNotFoundError:
            packages[package] = None
    environment = {
        "python": platform.python_version(),
        "system": platform.system(),
        "machine": platform.machine(),
        "packages": packages,
        "runtime_details": dict(runtime_details or {}),
    }
    return DetectionRunProvenance(
        backend="ultralytics",
        model_name=checkpoint.name,
        model_version=f"sha256:{weights_hash}" if model_version is None else model_version,
        configuration=settings,
        environment=environment,
        timestamp_basis=timestamp_basis,
        weights_sha256=weights_hash,
        source_sha256=source_hash,
    )
