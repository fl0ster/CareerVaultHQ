"""Mapping evaluation scores onto the display relevance scale, and what makes a job relevant."""

from __future__ import annotations

from sqlalchemy import ColumnElement, and_, or_

from app.models import JobEvaluation


def relevance(probability: float, threshold: float) -> float:
    """Map a match probability onto [-1, 1]: ``threshold`` -> 0, 1 -> 1 and 0 -> -1, each
    side scaled linearly by its distance to the threshold."""
    if probability >= threshold:
        value = (probability - threshold) / (1 - threshold) if threshold < 1 else 0.0
    else:
        value = (probability - threshold) / threshold
    return max(-1.0, min(1.0, value))


def location_excluded(location_probability: float | None, threshold: float) -> bool:
    """The location check found the posting does not accept candidates from the candidate's
    country (``JobEvaluation.location_probability`` below ``settings.location_match_threshold``)."""
    return location_probability is not None and location_probability < threshold


def relevant_condition(evaluation: type[JobEvaluation], threshold: float, location_threshold: float) -> ColumnElement[bool]:
    """SQL condition for a relevant evaluation: scored at or above ``threshold``, of an accepted
    work mode and not excluded by location (the SQL side of ``location_excluded``). Takes
    ``JobEvaluation`` or an alias of it."""
    return and_(
        evaluation.match_probability >= threshold,
        evaluation.work_mode_excluded.is_(False),
        or_(evaluation.location_probability.is_(None), evaluation.location_probability >= location_threshold),
    )
