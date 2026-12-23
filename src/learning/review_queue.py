"""In-memory, project-scoped queue of temporal proposals; never approves labels."""
from dataclasses import dataclass
from threading import RLock
from src.behaviour.prediction_provenance import capture, PredictionRecord
from src.behaviour.temporal_events import TemporalProposal


@dataclass(frozen=True, slots=True)
class ReviewItem:
    record: PredictionRecord
    project_id: int
    video_id: int
    category_id: int
    start: float
    end: float
    score: float

    @property
    def item_id(self):
        return self.record.sha256

    @property
    def eligible_for_training(self):
        return False


class ReviewQueue:
    """Explicit project scope, bounded capacity, idempotent enqueue and FIFO snapshots.

    Queue identity is the complete provenance digest, not a physical event identity.
    No decisions, persistence, or prioritization are performed in this phase.
    """
    def __init__(self, project_id: int, *, capacity: int = 10000):
        if type(project_id) is not int or project_id <= 0:
            raise ValueError('Invalid project')
        if type(capacity) is not int or not 1 <= capacity <= 100000:
            raise ValueError('Invalid capacity')
        self._project_id = project_id
        self._capacity = capacity
        self._items = {}
        self._lock = RLock()

    def enqueue(self, proposal, *, code_sha256, settings, environment):
        if not isinstance(proposal, TemporalProposal):
            raise TypeError('Expected temporal proposal')
        if proposal.project_id != self._project_id or proposal.model.project_id != self._project_id:
            raise ValueError('Project mismatch')
        if type(proposal.video_id) is not int or proposal.video_id <= 0:
            raise ValueError('Invalid video')
        from src.behaviour.contracts import ModelCandidate, ids
        ids(proposal.track_ids, 'Track IDs')
        c = proposal.candidate
        if not isinstance(c, ModelCandidate):
            raise ValueError('Invalid candidate')
        labels = {l.category_id: l for l in proposal.model.labels}
        label = labels.get(c.category_id)
        if label is None or c.kind not in label.kinds or (label.target.value == 'individual') != (len(proposal.track_ids) == 1):
            raise ValueError('Invalid label or target')
        if not proposal.evidence or not proposal.input_hashes:
            raise ValueError('Missing evidence')
        record = capture(proposal, code_sha256=code_sha256, settings=settings, environment=environment)
        item = ReviewItem(record, proposal.project_id, proposal.video_id, c.category_id, c.start, c.end, c.score)
        with self._lock:
            if item.item_id in self._items:
                return self._items[item.item_id]
            if len(self._items) >= self._capacity:
                raise OverflowError('Review queue full')
            self._items[item.item_id] = item
            return item

    def snapshot(self, *, video_id=None, category_id=None, offset=0, limit=100):
        for value in (video_id, category_id):
            if value is not None and (type(value) is not int or value <= 0):
                raise ValueError('Invalid filter')
        if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 1000:
            raise ValueError('Invalid pagination')
        with self._lock:
            rows = tuple(i for i in self._items.values() if (video_id is None or i.video_id == video_id) and (category_id is None or i.category_id == category_id))
            return rows[offset:offset+limit]

    def __len__(self):
        with self._lock:
            return len(self._items)

    def ranked(self, *, policy=None, importance=None, limit=100):
        """Rank a consistent snapshot without holding the lock during scoring."""
        from .priority import PriorityPolicy, rank_items
        with self._lock:
            rows = tuple(self._items.values())
        return rank_items(rows, policy=PriorityPolicy() if policy is None else policy,
                          importance=importance, limit=limit)
