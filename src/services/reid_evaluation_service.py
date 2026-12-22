"""Read-only research evaluation of persisted local track continuity queues."""
from dataclasses import replace
from pathlib import Path
from typing import Callable

from sqlalchemy.orm import Session
from src.reid import (
    CandidatePolicy, ReferenceDataset, ResearchEvaluationReport,
    build_research_evaluation_report, load_reference_dataset,
)
from .reid_persistence_service import ReIDPersistenceService


class ReIDEvaluationService:
    """Bridge persisted source data to the existing pure research evaluators.

    References and split declarations are supplied independently by the
    researcher. The service evaluates proposals, never review decisions,
    and never writes to tracks, subjects, review queues or model state.
    """

    def __init__(self, session_factory: Callable[[], Session], *, max_frames: int = 10000):
        self._persistence = ReIDPersistenceService(session_factory, max_frames=max_frames)

    def evaluate(
        self, batch_id: int, dataset: ReferenceDataset, *,
        experiment_id: str, split: str,
        top_ks: tuple[int, ...] = (1, 5, 10),
        comparison_policies: tuple[CandidatePolicy, ...] | None = None,
        max_total_pair_checks: int = 1_000_000,
    ) -> ResearchEvaluationReport:
        """Read a completed source slice and require exact batch replay.

        A reference must identify this video and tracking session and describe
        the intended frame slice. Absent tracks remain diagnostic outcomes,
        not inferred negatives. Policy trials are forbidden on test data.
        """
        source = self._persistence.load_evaluation_source(batch_id)
        report = build_research_evaluation_report(
            experiment_id, source.batch, dataset, spans=source.spans,
            scope=source.provenance.scope, split=split, top_ks=top_ks,
            comparison_policies=comparison_policies,
            max_total_pair_checks=max_total_pair_checks)
        return replace(report, persisted_source=source.provenance)

    def evaluate_file(
        self, batch_id: int, reference_path: str | Path, *,
        experiment_id: str, split: str,
        top_ks: tuple[int, ...] = (1, 5, 10),
        comparison_policies: tuple[CandidatePolicy, ...] | None = None,
        max_total_pair_checks: int = 1_000_000,
    ) -> ResearchEvaluationReport:
        """Load the strict versioned JSON reference, then evaluate."""
        return self.evaluate(
            batch_id, load_reference_dataset(reference_path),
            experiment_id=experiment_id, split=split, top_ks=top_ks,
            comparison_policies=comparison_policies,
            max_total_pair_checks=max_total_pair_checks)
