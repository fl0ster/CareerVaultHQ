"""``extract_interview_steps`` (Jev presence -> chat extraction -> Jev faithfulness)."""

import pytest

from careervault_jobparse.enrich import llm as calls
from careervault_jobparse.enrich.interview_steps import (
    FAITHFUL_QUESTION,
    PRESENCE_QUESTION,
    InterviewStep,
    extract_interview_steps,
)

TEXT = "Recruitment process: HR call (30 min), technical interview, meeting with the team."
STEPS = {
    "steps": [
        {"title": "HR call", "duration_minutes": 30},
        {"title": "Technical interview", "duration_minutes": None},
        {"title": "Meeting with the team"},
    ]
}


@pytest.fixture
def llm(llm):
    llm.decisions = {PRESENCE_QUESTION: 0.95, FAITHFUL_QUESTION: 0.9}
    llm.reply = STEPS
    return llm


def _names(llm):
    return [name if kind == "decide" else "chat" for kind, _, name in llm.calls]


def test_steps_are_extracted_and_verified(llm):
    result = extract_interview_steps(llm, TEXT)
    assert result.steps == [
        InterviewStep(1, "HR call", 30),
        InterviewStep(2, "Technical interview", None),
        InterviewStep(3, "Meeting with the team", None),
    ]
    assert result.present_probability == 0.95
    assert result.faithful_probability == 0.9
    assert [call for _, call, _ in llm.calls] == [
        calls.INTERVIEW_STEPS_PRESENCE,
        calls.INTERVIEW_STEPS_EXTRACT,
        calls.INTERVIEW_STEPS_FAITHFUL,
    ]


def test_private_is_passed_through(llm):
    extract_interview_steps(llm, TEXT, private=True)
    assert ("chat", calls.INTERVIEW_STEPS_EXTRACT, True) in llm.calls


def test_no_process_stops_after_presence_check(llm):
    llm.decisions[PRESENCE_QUESTION] = 0.1
    result = extract_interview_steps(llm, "We build things. Python, SQL.")
    assert result.steps == []
    assert result.faithful_probability is None
    assert _names(llm) == [PRESENCE_QUESTION]


def test_empty_text_makes_no_calls(llm):
    assert extract_interview_steps(llm, "  ").steps == []
    assert extract_interview_steps(llm, None).steps == []
    assert llm.calls == []


def test_unfaithful_extraction_is_discarded(llm):
    llm.decisions[FAITHFUL_QUESTION] = 0.2
    result = extract_interview_steps(llm, TEXT)
    assert result.steps == []
    assert result.faithful_probability == 0.2


@pytest.mark.parametrize("reply", ["not json", {"steps": "x"}, {"steps": []}])
def test_unusable_extraction_skips_verification(llm, reply):
    llm.reply = reply
    result = extract_interview_steps(llm, TEXT)
    assert result.steps == []
    assert _names(llm) == [PRESENCE_QUESTION, "chat"]


def test_fenced_reply_and_bad_items_are_cleaned(llm):
    llm.reply = (
        '```json\n{"steps": [{"title": "  HR   call "}, {"x": 1}, '
        '{"title": "Tech", "duration_minutes": true}, '
        '{"title": "Final", "duration_minutes": 90.0}]}'
        "\n```"
    )
    result = extract_interview_steps(llm, TEXT)
    assert result.steps == [InterviewStep(1, "HR call"), InterviewStep(2, "Tech"), InterviewStep(3, "Final", 90)]
