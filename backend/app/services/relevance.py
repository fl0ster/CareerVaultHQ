"""Mapping evaluation scores onto the display relevance scale."""

from __future__ import annotations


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
