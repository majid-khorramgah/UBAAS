
import shutil
import uuid

from pathlib import Path

from sqlalchemy.orm import Session

# Keep settings accessible through import_service.settings.
# Existing tests use this module-level reference for monkeypatching.
from src.config import settings

from src.database.repositories.project_repository import ProjectRepository
from src.database.repositories.video_repository import VideoRepository

from src.video.exceptions import VideoError
from src.video.metadata import extract_video_metadata
from src.video.storage import VideoStorageManager


SUPPORTED_EXTENSIONS = {
    ".mp4",
    ".mov",
    ".avi",
    ".mkv",
    ".m4v",
    ".webm",
}


class VideoImportService:
    """
    Handles importing video files into a UBAAS project.

    Responsibilities:
        - Validate project and source video.
        - Extract video metadata.
        - Copy video into project-specific storage.
        - Register video metadata in the database.
        - Remove copied files if database registration fails.

    Database commit and rollback are managed by the caller.
    """

    def __init__(self, session: Session):
        self.session = session

        self.video_repository = VideoRepository(session)
        self.project_repository = ProjectRepository(session)

        self.storage = VideoStorageManager()

    def import_video(
        self,
        project_id: int,
        source_path: str | Path,
    ):
        """
        Import a video into an existing project.

        Args:
            project_id: Destination project ID.
            source_path: Original video file path.

        Returns:
            Newly created Video database object.

        Raises:
            VideoError: If project or video validation fails.
            Exception: If copying or database registration fails.
        """

        # 1. Validate project ID.

        if (
            isinstance(project_id, bool)
            or not isinstance(project_id, int)
            or project_id <= 0
        ):
            raise VideoError("Invalid project ID.")

        # 2. Validate project existence.

        project = self.project_repository.get_by_id(
            project_id
        )

        if project is None:
            raise VideoError(
                f"Project {project_id} does not exist."
            )

        # 3. Validate source path.

        if not isinstance(source_path, (str, Path)):
            raise VideoError(
                "Source path must be a string or Path."
            )

        source = Path(source_path).expanduser()

        if not source.exists() or not source.is_file():
            raise VideoError(
                f"Source video does not exist: {source}"
            )

        source = source.resolve()

        # 4. Validate file extension.

        if source.suffix.lower() not in SUPPORTED_EXTENSIONS:
            raise VideoError(
                f"Unsupported video format: {source.suffix}"
            )

        # 5. Extract and validate video metadata.

        metadata = extract_video_metadata(source)

        # 6. Create project-specific storage directory.

        project_video_dir = self.storage.get_project_directory(
            project_id
        )

        # 7. Generate a unique destination filename.

        extension = metadata.extension.lower()

        if extension not in SUPPORTED_EXTENSIONS:
            raise VideoError(
                f"Unsupported video metadata extension: {extension}"
            )

        unique_name = (
            f"{uuid.uuid4().hex}{extension}"
        )

        destination = project_video_dir / unique_name

        # 8. Copy the file and register its database record.

        try:
            shutil.copy2(
                source,
                destination,
            )

            video = self.video_repository.create(
                project_id=project_id,
                filename=metadata.filename,
                file_path=str(destination.resolve()),
                duration=metadata.duration,
                width=metadata.width,
                height=metadata.height,
                fps=metadata.fps,
                codec=metadata.codec,
                file_size=metadata.file_size,
            )

            # Ensure database INSERT is issued.
            # Transaction commit remains the caller's responsibility.

            self.session.flush()

            return video

        except Exception:

            # Compensating filesystem cleanup:
            # Remove the copied file if database registration fails.

            try:
                destination.unlink(missing_ok=True)

            except OSError:
                # Never replace the original exception
                # with a cleanup exception.
                pass

            raise
