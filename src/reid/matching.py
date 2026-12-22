"""Read-only cosine matching of bounded, same-session appearance galleries."""
from dataclasses import dataclass
import numpy as np
from .gallery import AppearanceGallery, TrackKey


@dataclass(frozen=True)
class SimilarityResult:
    first: TrackKey
    second: TrackKey
    score: float
    pair_count: int
    strategy: str


def compare_tracks(gallery: AppearanceGallery, first: TrackKey, second: TrackKey,
                   strategy: str = 'mean', top_k: int = 3) -> SimilarityResult:
    """Compare retained observations; score is cosine, not probability.

    Restrict to one video and tracker session. No mutation or identity decision.
    """
    if not isinstance(gallery, AppearanceGallery) or not all(isinstance(k, TrackKey) for k in (first, second)):
        raise ValueError('Invalid gallery or track key')
    if first == second or (first.video_id, first.tracking_session_id) != (second.video_id, second.tracking_session_id):
        raise ValueError('Expected distinct tracks in the same video and session')
    if strategy not in ('mean', 'max', 'top_k') or type(top_k) is not int or top_k < 1:
        raise ValueError('Invalid matching configuration')
    a, b = gallery.samples(first), gallery.samples(second)
    if not a or not b:
        raise ValueError('Missing appearance evidence')
    scores = np.clip(np.asarray([s.vector for s in a]) @ np.asarray([s.vector for s in b]).T, -1, 1).ravel()
    if strategy == 'mean':
        score = scores.mean()
    elif strategy == 'max':
        score = scores.max()
    else:
        k = min(top_k, scores.size)
        score = np.partition(scores, scores.size-k)[-k:].mean()
    return SimilarityResult(first, second, float(score), int(scores.size), strategy)
