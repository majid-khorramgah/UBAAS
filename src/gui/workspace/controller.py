"""In-memory, single-owner video-first workspace.

Use on the GUI thread. Workers return results to that thread with the original
request. The controller does not open files, access SQL, authorize writes, or
launch models. Domain services validate all actual research changes.
"""
from dataclasses import dataclass, replace
from enum import Enum
from math import isfinite
from uuid import UUID, uuid4

from src.annotation.selection import SelectionContext, SelectionToken


class WorkspaceError(ValueError):
    """Invalid or unavailable workspace operation."""


class StaleWorkspaceContext(WorkspaceError):
    """A callback or selection no longer belongs to the current workspace."""


class WorkingMode(str, Enum):
    MANUAL = "manual"
    SEMI_AUTOMATIC = "semi_automatic"
    AUTOMATIC = "automatic"


def _integer(value, name, minimum=1, maximum=2**63 - 1):
    if type(value) is not int or not minimum <= value <= maximum:
        raise WorkspaceError(f"Invalid {name}.")
    return value


def _positive_number(value, name):
    if type(value) not in (int, float):
        raise WorkspaceError(f"Invalid {name}.")
    try:
        valid = isfinite(value) and value > 0
    except OverflowError:
        valid = False
    if not valid:
        raise WorkspaceError(f"Invalid {name}.")
    return float(value)


@dataclass(frozen=True, slots=True)
class VideoScope:
    """Metadata for a registered, successfully opened CFR video.

    Construct from scoped repository metadata and verified decoder metadata,
    not arbitrary text input. A frame index is zero based; seconds are
    video-relative. VFR timestamp mapping is outside this contract.
    """
    project_id: int
    video_id: int
    width: int
    height: int
    fps: float
    frame_count: int

    def __post_init__(self):
        for name in ("project_id", "video_id", "width", "height", "frame_count"):
            _integer(getattr(self, name), name)
        fps = _positive_number(self.fps, "fps")
        duration = self.frame_count / fps
        if not isfinite(duration) or duration <= 0:
            raise WorkspaceError("Invalid video duration.")
        object.__setattr__(self, "fps", fps)

    @property
    def duration(self):
        return self.frame_count / self.fps

    def timestamp(self, frame_index):
        _integer(frame_index, "frame index", 0, self.frame_count - 1)
        return frame_index / self.fps


@dataclass(frozen=True, slots=True)
class VideoRequest:
    owner: UUID
    generation: int
    project_id: int
    video_id: int


@dataclass(frozen=True, slots=True)
class FrameRequest:
    owner: UUID
    generation: int
    scope: VideoScope
    frame_index: int


@dataclass(frozen=True, slots=True)
class FrameContext:
    """Optimistic UI context; not a persistent authorization or revision."""
    owner: UUID
    generation: int
    scope: VideoScope
    frame_index: int
    mode: WorkingMode

    @property
    def annotation_context(self):
        return SelectionContext(
            self.scope.project_id, self.scope.video_id,
            self.scope.timestamp(self.frame_index),
        )


@dataclass(frozen=True, slots=True)
class WorkspaceState:
    project_id: int | None = None
    scope: VideoScope | None = None
    frame_index: int | None = None
    mode: WorkingMode = WorkingMode.MANUAL
    selection: SelectionToken | None = None
    pending_video: VideoRequest | None = None
    pending_frame: FrameRequest | None = None
    generation: int = 0

    @property
    def frame_ready(self):
        return (
            self.scope is not None
            and self.frame_index is not None
            and self.pending_video is None
            and self.pending_frame is None
        )


class WorkspaceController:
    """One controller per workspace; immutable snapshots, explicit transitions."""

    def __init__(self):
        self._owner = uuid4()
        self._state = WorkspaceState()

    @property
    def state(self):
        return self._state

    def _change(self, **fields):
        self._state = replace(
            self._state, generation=self._state.generation + 1, **fields
        )
        return self._state

    def select_project(self, project_id: int | None):
        """Explicitly select/close a project, clearing its video and selections."""
        if project_id is not None:
            _integer(project_id, "project ID")
        return self._change(
            project_id=project_id, scope=None, frame_index=None,
            selection=None, pending_video=None, pending_frame=None,
        )

    def request_video(self, video_id: int):
        """Begin scoped lookup and decoder open; previous video becomes inactive."""
        if self.state.project_id is None:
            raise WorkspaceError("Select a project first.")
        _integer(video_id, "video ID")
        ticket = VideoRequest(
            self._owner, self.state.generation + 1, self.state.project_id, video_id
        )
        self._change(
            scope=None, frame_index=None, selection=None,
            pending_video=ticket, pending_frame=None,
        )
        return ticket

    def _video_pending(self, ticket):
        if ticket is None or ticket is not self.state.pending_video:
            raise StaleWorkspaceContext("Video request is no longer current.")

    def complete_video(self, ticket: VideoRequest, scope: VideoScope):
        """Publish a verified video scope, but no frame until decoded."""
        self._video_pending(ticket)
        if not isinstance(scope, VideoScope) or (
            scope.project_id, scope.video_id
        ) != (ticket.project_id, ticket.video_id):
            raise WorkspaceError("Opened video does not match the requested scope.")
        return self._change(scope=scope, pending_video=None)

    def fail_video(self, ticket: VideoRequest):
        self._video_pending(ticket)
        return self._change(pending_video=None)

    def close_video(self):
        return self._change(
            scope=None, frame_index=None, selection=None,
            pending_video=None, pending_frame=None,
        )

    def request_frame(self, frame_index: int):
        """Begin decode/seek; latest request wins, annotations become unavailable."""
        scope = self.state.scope
        if scope is None:
            raise WorkspaceError("Open a registered video first.")
        scope.timestamp(frame_index)
        ticket = FrameRequest(
            self._owner, self.state.generation + 1, scope, frame_index
        )
        self._change(pending_frame=ticket, selection=None, frame_index=None)
        return ticket

    def _frame_pending(self, ticket):
        if ticket is None or ticket is not self.state.pending_frame:
            raise StaleWorkspaceContext("Frame request is no longer current.")

    def complete_frame(self, ticket: FrameRequest, actual_frame_index: int):
        """Call only for a successfully decoded frame about to be displayed."""
        self._frame_pending(ticket)
        ticket.scope.timestamp(actual_frame_index)
        if actual_frame_index != ticket.frame_index:
            raise WorkspaceError("Decoded frame does not match the requested frame.")
        return self._change(frame_index=actual_frame_index, pending_frame=None)

    def fail_frame(self, ticket: FrameRequest):
        self._frame_pending(ticket)
        return self._change(pending_frame=None, frame_index=None)

    def set_mode(self, mode: WorkingMode):
        """Choose a workflow only. Never starts AI or grants approval."""
        if not isinstance(mode, WorkingMode):
            raise WorkspaceError("Invalid working mode.")
        if mode is self.state.mode:
            return self.state
        # A mode switch invalidates editor selections; ongoing decodes may finish
        # because their video/frame identity is unaffected.
        return self._change(mode=mode, selection=None)

    def capture_context(self):
        """Snapshot the current displayed frame for UI work (e.g. drawing a box)."""
        state = self.state
        if not state.frame_ready:
            raise WorkspaceError("No current decoded frame; wait or reopen video.")
        return FrameContext(
            self._owner, state.generation, state.scope, state.frame_index, state.mode
        )

    def require_current(self, context: FrameContext):
        if not isinstance(context, FrameContext) or not self.state.frame_ready:
            raise StaleWorkspaceContext("No current matching frame.")
        if context != self.capture_context():
            raise StaleWorkspaceContext("Workspace changed; reload before applying.")
        return context.annotation_context

    def apply_selection(self, context: FrameContext, token: SelectionToken):
        """Accept explicit selection from the existing selection service/catalog.

        UI freshness only: the existing service must resolve the token again in
        the correct transaction before any research write.
        """
        expected = self.require_current(context)
        if not isinstance(token, SelectionToken) or token.context != expected:
            raise WorkspaceError("Selection does not match the current video/frame.")
        return self._change(selection=token)

    def clear_selection(self):
        return self._change(selection=None)

    def invalidate_research_snapshot(self):
        """Call after edits/refresh to invalidate stale dialogs and selections."""
        return self._change(selection=None)
