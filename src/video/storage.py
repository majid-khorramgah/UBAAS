from pathlib import Path
import shutil

from src.config import settings
from src.video.exceptions import VideoError


class VideoStorageManager:
    """
    Manages video files inside the UBAAS storage directory.
    """

    def __init__(self, storage_root: Path | None = None):

        self.storage_root = (
            Path(storage_root)
            if storage_root is not None
            else settings.STORAGE_ROOT
        ).expanduser().resolve()

        self.video_root = (
            self.storage_root / "videos"
        ).resolve()

        self.video_root.mkdir(
            parents=True,
            exist_ok=True,
        )

    def get_project_directory(self, project_id: int) -> Path:

        if isinstance(project_id, bool) or not isinstance(project_id, int):
            raise VideoError("Invalid project ID.")

        if project_id <= 0:
            raise VideoError("Project ID must be positive.")

        project_dir = (
            self.video_root / str(project_id)
        ).resolve()

        if not project_dir.is_relative_to(self.video_root):
            raise VideoError("Invalid project storage path.")

        project_dir.mkdir(
            parents=True,
            exist_ok=True,
        )

        return project_dir

    def resolve_video_path(self, file_path: str | Path) -> Path:

        path = Path(file_path).expanduser().resolve()

        if not path.is_relative_to(self.video_root):
            raise VideoError(
                "Video file is outside the UBAAS video storage."
            )

        return path

    def video_exists(self, file_path: str | Path) -> bool:

        path = self.resolve_video_path(file_path)

        return path.is_file()

    def get_video_size(self, file_path: str | Path) -> int:

        path = self.resolve_video_path(file_path)

        if not path.is_file():
            raise VideoError("Video file does not exist.")

        return path.stat().st_size

    def delete_video_file(self, file_path: str | Path) -> bool:

        path = self.resolve_video_path(file_path)

        if not path.is_file():
            return False

        path.unlink()

        return True

    def delete_project_directory(self, project_id: int) -> bool:

        if isinstance(project_id, bool) or not isinstance(project_id, int):
            raise VideoError("Invalid project ID.")

        if project_id <= 0:
            raise VideoError("Project ID must be positive.")

        project_dir = (
            self.video_root / str(project_id)
        ).resolve()

        if not project_dir.is_relative_to(self.video_root):
            raise VideoError("Invalid project storage path.")

        if not project_dir.exists():
            return False

        if not project_dir.is_dir():
            raise VideoError("Project storage path is not a directory.")

        shutil.rmtree(project_dir)

        return True