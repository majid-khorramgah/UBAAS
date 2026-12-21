"""Project actual MOT lifecycle states without inventing evidence."""

from dataclasses import replace

import numpy as np

from src.tracking._ultralytics_mot import result_observations
from src.tracking.bytetrack_config import MAX_EXACT_BACKEND_ID
from src.tracking.exceptions import InvalidTrackingResultError
from src.tracking.models import (
    ObservationSource,
    TrackLifecycleTransition,
    TrackObservation,
    TrackState,
)


class MOTLifecycle:
    def __init__(self):
        self._live = {}
        self._max_id = 0

    def reset(self):
        self._live.clear()
        self._max_id = 0

    @staticmethod
    def _track_id(track):
        value = track.track_id

        if (
            isinstance(value, bool)
            or not isinstance(value, (int, np.integer))
            or not 1 <= value <= MAX_EXACT_BACKEND_ID
        ):
            raise InvalidTrackingResultError("Invalid lifecycle track ID.")

        return int(value)

    @staticmethod
    def _unobserved(previous, state):
        return TrackObservation(
            tracker_id=previous.tracker_id,
            class_id=previous.class_id,
            class_name=previous.class_name,
            bbox=None,
            source=ObservationSource.UNOBSERVED,
            state=state,
        )

    def project(
        self, backend, confirmed, result, ordinals, *, backend_name,
    ):
        from ultralytics.trackers.basetrack import (
            TrackState as BackendState,
        )

        current = {
            item.tracker_id: item
            for item in confirmed
        }
        tracked_ids = set()

        for track in backend.tracked_stracks:
            track_id = self._track_id(track)

            if track_id in tracked_ids:
                raise InvalidTrackingResultError("Duplicate tracked ID.")

            tracked_ids.add(track_id)

            if (
                track.state != BackendState.Tracked
                or track.frame_id != backend.frame_id
            ):
                raise InvalidTrackingResultError(
                    "Tracked pool lacks current-frame evidence."
                )

            if track.is_activated:
                if track_id not in current:
                    raise InvalidTrackingResultError(
                        "Active track missing from confirmed output."
                    )
            else:
                if track_id in current:
                    raise InvalidTrackingResultError(
                        "Tentative track appears as confirmed."
                    )

                converted = result_observations(
                    np.asarray([track.result], dtype=np.float64),
                    result,
                    ordinals,
                    backend_name=backend_name,
                )

                if (
                    len(converted) != 1
                    or converted[0].tracker_id != track_id
                ):
                    raise InvalidTrackingResultError(
                        "Invalid tentative observation."
                    )

                current[track_id] = replace(
                    converted[0],
                    state=TrackState.TENTATIVE,
                )

        if set(current) != tracked_ids:
            raise InvalidTrackingResultError(
                "Confirmed output differs from tracked pool."
            )

        lost_ids = set()

        for track in backend.lost_stracks:
            track_id = self._track_id(track)

            # Older backends may retain a recently removed
            # object in their lost pool for another update.
            if track.state == BackendState.Removed:
                continue

            if (
                track.state != BackendState.Lost
                or track_id in lost_ids
                or track_id in current
            ):
                raise InvalidTrackingResultError(
                    "Inconsistent lost track pool."
                )

            lost_ids.add(track_id)
            previous = self._live.get(track_id)

            if previous is None:
                raise InvalidTrackingResultError(
                    "Lost track has no earlier session evidence."
                )

            current[track_id] = self._unobserved(
                previous, TrackState.LOST,
            )

        # A previous live track absent from both surviving
        # pools is retired, including backend deduplication.
        for track_id, previous in self._live.items():
            if track_id not in current:
                current[track_id] = self._unobserved(
                    previous, TrackState.REMOVED,
                )

        transitions = []
        next_live = {}

        for track_id, observation in sorted(current.items()):
            previous = self._live.get(track_id)

            if previous is None and track_id <= self._max_id:
                raise InvalidTrackingResultError(
                    "Retired or out-of-order tracker ID reused."
                )

            if previous is None or previous.state != observation.state:
                try:
                    transitions.append(
                        TrackLifecycleTransition(
                            tracker_id=track_id,
                            previous_state=(
                                previous.state if previous else None
                            ),
                            state=observation.state,
                        )
                    )
                except ValueError as exc:
                    raise InvalidTrackingResultError(
                        "Invalid backend lifecycle transition."
                    ) from exc

            if observation.state != TrackState.REMOVED:
                next_live[track_id] = observation

        # Prevent stale removed objects from being
        # reactivated by older backend versions.
        backend.lost_stracks = [
            track for track in backend.lost_stracks
            if track.state != BackendState.Removed
        ]

        self._max_id = max(
            self._max_id, max(current, default=0),
        )
        self._live = next_live

        return tuple(current.values()), tuple(transitions)
