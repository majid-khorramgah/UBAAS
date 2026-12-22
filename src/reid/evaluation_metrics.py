"""Descriptive metrics for explicitly labelled local continuity pairs."""
from dataclasses import dataclass, fields
from .evaluation import EvaluationCounts


@dataclass(frozen=True)
class EvaluationMetrics:
    precision: float | None
    recall: float | None
    f1: float | None
    specificity: float | None
    accuracy: float | None
    negative_predictive_value: float | None
    labelled_prediction_coverage: float | None
    labelled_reference_count: int
    prediction_count: int


def _ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def calculate_evaluation_metrics(counts: EvaluationCounts) -> EvaluationMetrics:
    """Return None for undefined ratios; exclude uncertain/unlabelled pairs.

    Coverage is the fraction of retained predictions with definite labels.
    Accuracy and specificity describe the explicitly labelled pair universe only.
    """
    if not isinstance(counts, EvaluationCounts):
        raise ValueError('Expected EvaluationCounts')
    for field in fields(EvaluationCounts):
        value = getattr(counts, field.name)
        if type(value) is not int or value < 0:
            raise ValueError(f'Invalid count: {field.name}')
    tp, fp, fn, tn = (counts.true_positive, counts.false_positive,
                      counts.false_negative, counts.true_negative)
    total = tp + fp + fn + tn
    predictions = tp + fp + counts.uncertain_predictions + counts.unlabelled_predictions
    return EvaluationMetrics(
        _ratio(tp, tp + fp), _ratio(tp, tp + fn),
        _ratio(2 * tp, 2 * tp + fp + fn), _ratio(tn, tn + fp),
        _ratio(tp + tn, total), _ratio(tn, tn + fn),
        _ratio(tp + fp, predictions), total, predictions,
    )
