
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class YOLODetectorConfig:
    """Configuration for the YOLO-based detection backend."""

    model_path: Path | str = Path("models/yolo/yolo11n.pt")

    confidence_threshold: float = 0.25
    iou_threshold: float = 0.45

    image_size: int | tuple[int, int] = 640

    device: str | int | None = None

    # COCO person class
    classes: tuple[int, ...] | list[int] | None = (0,)

    max_detections: int = 300

    half: bool = False

    def __post_init__(self) -> None:
        # Normalize model path
        if not isinstance(self.model_path, (str, Path)):
            raise TypeError("model_path must be a string or Path.")

        if not str(self.model_path).strip():
            raise ValueError("model_path cannot be empty.")

        object.__setattr__(
            self,
            "model_path",
            Path(self.model_path),
        )

        # Validate confidence threshold
        if (
            isinstance(self.confidence_threshold, bool)
            or not isinstance(self.confidence_threshold, (int, float))
            or not 0.0 <= self.confidence_threshold <= 1.0
        ):
            raise ValueError(
                "confidence_threshold must be between 0 and 1."
            )

        # Validate IoU threshold
        if (
            isinstance(self.iou_threshold, bool)
            or not isinstance(self.iou_threshold, (int, float))
            or not 0.0 <= self.iou_threshold <= 1.0
        ):
            raise ValueError(
                "iou_threshold must be between 0 and 1."
            )

        # Validate image size
        if isinstance(self.image_size, bool):
            raise TypeError("image_size must be an integer or a pair of integers.")

        if isinstance(self.image_size, int):
            if self.image_size <= 0:
                raise ValueError("image_size must be positive.")

        elif isinstance(self.image_size, (tuple, list)):
            if len(self.image_size) != 2:
                raise ValueError(
                    "image_size must contain exactly two dimensions."
                )

            if any(
                isinstance(value, bool)
                or not isinstance(value, int)
                or value <= 0
                for value in self.image_size
            ):
                raise ValueError(
                    "Both image dimensions must be positive integers."
                )

            object.__setattr__(
                self,
                "image_size",
                tuple(self.image_size),
            )

        else:
            raise TypeError(
                "image_size must be an integer or a pair of integers."
            )

        # Validate device
        if self.device is not None:
            if isinstance(self.device, bool):
                raise TypeError("device cannot be a boolean.")

            if isinstance(self.device, int):
                if self.device < 0:
                    raise ValueError("GPU device index cannot be negative.")

            elif isinstance(self.device, str):
                normalized_device = self.device.strip().lower()

                valid_devices = {
                    "cpu",
                    "cuda",
                    "mps",
                }

                is_cuda_index = (
                    normalized_device.startswith("cuda:")
                    and normalized_device[5:].isdigit()
                )

                if normalized_device not in valid_devices and not is_cuda_index:
                    raise ValueError(
                        "device must be cpu, cuda, cuda:N, mps, "
                        "a non-negative integer, or None."
                    )

                object.__setattr__(
                    self,
                    "device",
                    normalized_device,
                )

            else:
                raise TypeError(
                    "device must be a string, integer, or None."
                )

        # Validate classes
        if self.classes is not None:
            if not isinstance(self.classes, (tuple, list)):
                raise TypeError(
                    "classes must be a tuple, list, or None."
                )

            if not self.classes:
                raise ValueError(
                    "classes cannot be empty. Use None for all classes."
                )

            if any(
                isinstance(class_id, bool)
                or not isinstance(class_id, int)
                or class_id < 0
                for class_id in self.classes
            ):
                raise ValueError(
                    "Class IDs must be non-negative integers."
                )

            if len(set(self.classes)) != len(self.classes):
                raise ValueError("Class IDs must be unique.")

            object.__setattr__(
                self,
                "classes",
                tuple(self.classes),
            )

        # Validate maximum detections
        if (
            isinstance(self.max_detections, bool)
            or not isinstance(self.max_detections, int)
            or self.max_detections <= 0
        ):
            raise ValueError(
                "max_detections must be a positive integer."
            )

        # Validate half precision
        if not isinstance(self.half, bool):
            raise TypeError("half must be a boolean.")
