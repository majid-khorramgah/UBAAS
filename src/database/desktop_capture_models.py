"""Desktop manual capture lifecycle; separate from Track archive status."""
from sqlalchemy import Integer,BigInteger,String,ForeignKey,CheckConstraint
from sqlalchemy.orm import Mapped,mapped_column
from src.database.base import Base

class DesktopTrackCapture(Base):
    __tablename__="desktop_track_captures"
    __table_args__=(
        CheckConstraint("first_frame>=0 AND last_observed_frame>=first_frame",name="ck_desktop_capture_frame"),
        CheckConstraint("(end_frame IS NULL AND end_reason IS NULL AND ended_by IS NULL) OR (end_frame IS NOT NULL AND end_reason IS NOT NULL AND end_frame>=last_observed_frame AND end_reason IN ('exited','lost','video_ended','manual_stop') AND ended_by IS NOT NULL)",name="ck_desktop_capture_end"),
    )
    track_id:Mapped[int]=mapped_column(ForeignKey("tracks.id",ondelete="CASCADE"),primary_key=True)
    first_frame:Mapped[int]=mapped_column(BigInteger,nullable=False)
    last_observed_frame:Mapped[int]=mapped_column(BigInteger,nullable=False)
    capture_revision:Mapped[int]=mapped_column(Integer,server_default="1",nullable=False)
    started_by:Mapped[str]=mapped_column(String(80),nullable=False)
    end_frame:Mapped[int|None]=mapped_column(BigInteger)
    end_reason:Mapped[str|None]=mapped_column(String(20))
    ended_by:Mapped[str|None]=mapped_column(String(80))
