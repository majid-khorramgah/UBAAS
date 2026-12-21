"""Explicit selection of independent tracker implementations."""

from src.tracking.botsort_config import BoTSortConfig
from src.tracking.botsort_tracker import BoTSortTracker
from src.tracking.bytetrack_config import ByteTrackConfig
from src.tracking.bytetrack_tracker import ByteTrackTracker
from src.tracking.exceptions import TrackerConfigurationError
from src.tracking.interfaces import TrackerInterface


def create_tracker(
    tracker_name: str, config: ByteTrackConfig | BoTSortConfig | None = None
) -> TrackerInterface:
    """Create a fresh adapter for a canonical name; never silently substitute."""
    if isinstance(tracker_name, str) and tracker_name == "bytetrack":
        return ByteTrackTracker(config)
    if isinstance(tracker_name, str) and tracker_name == "botsort":
        return BoTSortTracker(config)
    raise TrackerConfigurationError("tracker_name must be 'bytetrack' or 'botsort'.")
