"""Read-only GUI edit targets. Persistence always requires explicit service approval."""
from dataclasses import dataclass
from math import hypot

from src.trajectory.models import _number


@dataclass(frozen=True)
class PointEditTarget:
    project_id: int
    video_id: int
    track_id: int
    track_revision: int
    frame_number: int


def image_coordinates(view, x, y):
    """Map widget coordinates to original pixels; reject letterbox and no scene."""
    try:
        x, y = _number(x, "x"), _number(y, "y")
    except ValueError:
        return None
    v = view.viewport_transform()
    if v is None or not (v.x <= x <= v.x+v.width and v.y <= y <= v.y+v.height):
        return None
    a, b = v.unmap(x, y)
    return min(view.scene.width, max(0., a)), min(view.scene.height, max(0., b))


def pick_editable_point(view, x, y, *, radius=8):
    """Pick only visible stored vertices (never preview evidence or path segments).

    Ambiguous equal-distance hits return None; select single-track mode to disambiguate.
    """
    radius = _number(radius, "radius")
    if radius <= 0 or radius > 30:
        raise ValueError("Radius must be within (0, 30].")
    if image_coordinates(view, x, y) is None:
        return None
    v = view.viewport_transform()
    hits = []
    for display in view.display_tracks:
        t = display.track
        if t.source != "stored":
            continue
        for frag in display.fragments:
            if not (view.options.show_points or view.options.show_paths and len(frag) == 1):
                continue
            for point in frag:
                a, b = v.map(point.x, point.y)
                distance = hypot(x-a, y-b)
                if distance <= radius:
                    hits.append((distance, t, point))
    hits.sort(key=lambda hit: hit[0])
    if not hits or len(hits) > 1 and abs(hits[0][0]-hits[1][0]) < 1e-9:
        return None
    _, t, point = hits[0]
    return PointEditTarget(view.scene.project_id, view.scene.video_id, t.track_id,
                           t.track_revision, point.frame_number)


def resolve_edit_target(service, target):
    """Resolve point ID and revision only if the selected scene is still current."""
    from src.services.exceptions import ValidationError
    snapshot = service.read(target.project_id, target.video_id, target.track_id,
                            after_frame=target.frame_number-1, limit=1)
    if snapshot.track_revision != target.track_revision or not snapshot.points or (
        snapshot.points[0].data.frame_number != target.frame_number):
        raise ValidationError("Selected point is stale; reload the scene.")
    return snapshot
