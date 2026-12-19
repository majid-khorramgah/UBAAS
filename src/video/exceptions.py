
class VideoError(Exception):
    """Base exception for video operations."""


class InvalidVideoError(VideoError):
    """Raised when a video file is invalid or unreadable."""


class VideoMetadataError(VideoError):
    """Raised when video metadata cannot be extracted."""
