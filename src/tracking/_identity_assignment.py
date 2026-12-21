"""Exact maximum-weight identity assignment on positive-edge components."""
from collections import defaultdict
import numpy as np
from scipy.optimize import linear_sum_assignment

from src.tracking.evaluation_reference import TrackingReferenceError

MAX_SPARSE_PAIRS = 1_000_000
MAX_COMPONENT_CELLS = 10_000_000


def maximum_identity_matches(entries, *, max_cells=MAX_COMPONENT_CELLS):
    """Sum independent positive-weight LAPs; zero-weight pairs cannot improve it.

    Node namespaces are disjoint even if reference and tracker IDs coincide.
    Each positive component is solved exactly, including rectangular components.
    Only the optimal count is returned, not a reassignment of research identities.
    """
    if len(entries) > MAX_SPARSE_PAIRS:
        raise TrackingReferenceError('Sparse identity pairs exceed evaluation resource limit.')
    by_ref, by_pred = defaultdict(dict), defaultdict(set)
    for (r, p), weight in entries.items():
        if weight > 0:
            by_ref[r][p] = weight
            by_pred[p].add(r)
    seen_r, seen_p = set(), set()
    total = 0
    for first in by_ref:
        if first in seen_r:
            continue
        refs, preds, stack = [], [], [(True, first)]
        seen_r.add(first)
        while stack:
            is_ref, node = stack.pop()
            if is_ref:
                refs.append(node)
                for p in by_ref[node]:
                    if p not in seen_p:
                        seen_p.add(p)
                        stack.append((False, p))
            else:
                preds.append(node)
                for r in by_pred[node]:
                    if r not in seen_r:
                        seen_r.add(r)
                        stack.append((True, r))
        if len(refs) * len(preds) > max_cells:
            raise TrackingReferenceError('Identity component exceeds evaluation resource limit.')
        if len(refs) == 1:
            total += max(by_ref[refs[0]].values())
        elif len(preds) == 1:
            total += max(by_ref[r][preds[0]] for r in refs)
        else:
            pmap = {p: i for i, p in enumerate(preds)}
            matrix = np.zeros((len(refs), len(preds)), dtype=np.int64)
            for i, r in enumerate(refs):
                for p, n in by_ref[r].items():
                    matrix[i, pmap[p]] = n
            x, y = linear_sum_assignment(matrix, maximize=True)
            total += int(matrix[x, y].sum())
    return total
