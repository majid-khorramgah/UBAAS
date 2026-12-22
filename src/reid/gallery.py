"""Bounded, in-memory appearance evidence for individual tracker sessions."""
from dataclasses import dataclass
from .models import AppearanceEmbedding, ModelIdentity
from .extraction import FrameAppearanceResult


@dataclass(frozen=True)
class TrackKey:
    video_id: int
    tracking_session_id: str
    tracker_id: int

    def __post_init__(self):
        if type(self.video_id) is not int or self.video_id < 1 or type(self.tracker_id) is not int or self.tracker_id < 0 or not isinstance(self.tracking_session_id, str) or not self.tracking_session_id.strip():
            raise ValueError('Invalid track key')

    @classmethod
    def from_embedding(cls, evidence):
        o = evidence.observation
        return cls(o.video_id, o.tracking_session_id, o.tracker_id)


class AppearanceGallery:
    """Single-model gallery; retains latest N observations per track.

    Single-threaded, no subject identity assignment or persistent storage.
    Replayed identical retained observations are idempotent; conflicting or
    nonmonotonic observations are rejected. Batch updates are atomic.
    """
    def __init__(self, model: ModelIdentity, capacity: int = 20, max_tracks: int = 10000):
        if not isinstance(model, ModelIdentity) or type(capacity) is not int or capacity < 1 or type(max_tracks) is not int or max_tracks < 1:
            raise ValueError('Invalid gallery configuration')
        self._model = model
        self._capacity = capacity
        self._max_tracks = max_tracks
        self._tracks = {}

    @property
    def model(self):
        return self._model

    def keys(self):
        return tuple(self._tracks)

    def samples(self, key: TrackKey):
        if not isinstance(key, TrackKey):
            raise ValueError('Invalid track key')
        return self._tracks.get(key, ())

    def add(self, evidence: AppearanceEmbedding):
        return self.add_many((evidence,))

    def add_frame(self, result: FrameAppearanceResult):
        if not isinstance(result, FrameAppearanceResult):
            raise ValueError('Invalid frame appearance result')
        return self.add_many(result.embeddings)

    def add_many(self, embeddings):
        staged = {}
        count = 0
        new_tracks = 0
        for evidence in embeddings:
            if not isinstance(evidence, AppearanceEmbedding) or evidence.model != self.model:
                raise ValueError('Incompatible appearance evidence')
            key = TrackKey.from_embedding(evidence)
            if key not in staged and key not in self._tracks:
                new_tracks += 1
                if len(self._tracks) + new_tracks > self._max_tracks:
                    raise ValueError('Gallery track limit reached')
            old = staged.get(key, self.samples(key))
            o = evidence.observation
            same = next((s for s in old if s.observation.frame_index == o.frame_index), None)
            if same is not None:
                if same != evidence:
                    raise ValueError('Conflicting observation')
                continue
            if old and (o.frame_index <= old[-1].observation.frame_index or o.timestamp <= old[-1].observation.timestamp):
                raise ValueError('Nonmonotonic observation')
            staged[key] = (old + (evidence,))[-self._capacity:]
            count += 1
        self._tracks.update(staged)
        return count

    def remove(self, key: TrackKey):
        if not isinstance(key, TrackKey):
            raise ValueError('Invalid track key')
        return self._tracks.pop(key, ())

    def clear(self):
        self._tracks.clear()
