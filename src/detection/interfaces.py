
from abc import ABC, abstractmethod

from src.detection.models import FrameInput, DetectionResult


class DetectorInterface(ABC):
    """
    Abstract interface for all object detection backends.

    Every detector implementation must:
    - Expose its model name.
    - Accept a FrameInput.
    - Return a DetectionResult.

    The interface is independent of any specific ML framework.
    """

    @property
    @abstractmethod
    def model_name(self) -> str:
        """
        Return the name of the detection model.
        """
        raise NotImplementedError

    @abstractmethod
    def detect(self, frame: FrameInput) -> DetectionResult:
        """
        Detect objects in the supplied video frame.

        Args:
            frame: FrameInput containing image and frame metadata.

        Returns:
            DetectionResult containing detections for that frame.

        Raises:
            NotImplementedError:
                If the detector does not implement this method.
        """
        raise NotImplementedError

    def close(self) -> None:
        """
        Release detector resources.

        Implementations that allocate resources such as GPU memory,
        model sessions, or external processes should override this.
        """
        pass
