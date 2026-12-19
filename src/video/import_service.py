import shutil
import uuid

from pathlib import Path

from sqlalchemy.orm import Session

from src.config import settings
from src.database.repositories.video_repository import VideoRepository
from src.database.repositories.project_repository import ProjectRepository
from src.video.metadata import extract_video_metadata
from src.video.exceptions import VideoError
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
        source = Path(source_path).expanduser()

        # 1. Validate project
        project = self.project_repository.get_by_id(project_id)

        if project is None:
            raise VideoError(
                f"Project {project_id} does not exist."
            )

        # 2. Validate source file extension
        if source.suffix.lower() not in SUPPORTED_EXTENSIONS:
            raise VideoError(
                f"Unsupported video format: {source.suffix}"
            )

        # 3. Extract video metadata
        metadata = extract_video_metadata(source)

        # 4. Create project storage directory
        project_video_dir = self.storage.get_project_directory(
            project_id
        )

        unique_name = (
            f"{uuid.uuid4().hex}{metadata.extension}"
        )

        destination = project_video_dir / unique_name

        try:
            shutil.copy2(source, destination)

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

            self.session.flush()

            return video

        except Exception:
            if destination.exists():
                destination.unlink()

            raise

        # 5. Generate unique destination filename
        unique_name = (
            f"{uuid.uuid4().hex}{metadata.extension}"
        )

        destination = project_video_dir / unique_name

        # 6. Copy source file
        try:
            shutil.copy2(source, destination)

            # 7. Register video in database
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

            # Make sure database INSERT is issued.
            self.session.flush()

            return video

        except Exception:
            # Remove copied file if database registration fails.
            if destination.exists():
                destination.unlink()

            raise