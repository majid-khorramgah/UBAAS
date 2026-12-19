
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.database.models import Video


class VideoRepository:
    """Database operations for videos."""

    def __init__(self, session: Session):
        self.session = session

    def create(
        self,
        project_id: int,
        filename: str,
        file_path: str,
        duration: float,
        width: int,
        height: int,
        fps: float,
        codec: str | None = None,
        file_size: int | None = None,
    ) -> Video:
        video = Video(
            project_id=project_id,
            filename=filename,
            file_path=file_path,
            duration=duration,
            width=width,
            height=height,
            fps=fps,
            codec=codec,
            file_size=file_size,
        )

        self.session.add(video)
        self.session.flush()

        return video

    def get_by_id(self, video_id: int) -> Video | None:
        statement = select(Video).where(Video.id == video_id)
        return self.session.scalar(statement)

    def get_by_project(self, project_id: int) -> list[Video]:
        statement = (
            select(Video)
            .where(Video.project_id == project_id)
            .order_by(Video.filename)
        )

        return list(self.session.scalars(statement).all())

    def delete(self, video_id: int) -> bool:
        video = self.get_by_id(video_id)

        if video is None:
            return False

        self.session.delete(video)
        self.session.flush()

        return True
