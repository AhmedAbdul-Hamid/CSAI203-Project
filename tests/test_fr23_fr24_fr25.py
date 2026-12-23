import pytest
from src.services.quiz_enhancements import (
    archive_quiz_state,
    find_unanswered_questions,
    is_quiz_visible_to_students,
    restore_quiz_state,
    shuffle_questions_for_attempt,
)


# --- FR-23 ---
def test_fr23_detects_missing_and_blank_answers():
    questions = [{"question_id": 10}, {"question_id": 20}, {"question_id": 30}]
    answers = {10: "A", 20: "   "}

    result = find_unanswered_questions(questions, answers)

    assert result["has_unanswered"] is True
    assert result["unanswered_count"] == 2
    assert result["unanswered_questions"] == [
        {"question_id": 20, "number": 2},
        {"question_id": 30, "number": 3},
    ]


def test_fr23_all_answered_returns_empty():
    questions = [{"question_id": 1}, {"question_id": 2}]
    answers = {1: "True", 2: "B"}

    result = find_unanswered_questions(questions, answers)

    assert result["has_unanswered"] is False
    assert result["unanswered_count"] == 0
    assert result["unanswered_questions"] == []


# --- FR-24 ---
def test_fr24_archive_and_restore_preserves_previous_status():
    archived = archive_quiz_state("published")
    assert archived == {"status": "archived", "previous_status": "published"}

    restored = restore_quiz_state(archived["status"], archived["previous_status"])
    assert restored == {"status": "published", "previous_status": None}


def test_fr24_invalid_archive_or_restore_raises_error():
    with pytest.raises(ValueError):
        archive_quiz_state("archived")

    with pytest.raises(ValueError):
        restore_quiz_state("published", None)

    # Fallback safely to draft if previous_status is missing
    assert restore_quiz_state("archived", None) == {
        "status": "draft",
        "previous_status": None,
    }


def test_fr24_archived_quiz_hidden_from_students():
    assert is_quiz_visible_to_students("published") is True
    assert is_quiz_visible_to_students("archived") is False
    assert is_quiz_visible_to_students("draft") is False


# --- FR-25 ---
def test_fr25_shuffle_is_deterministic_per_attempt():
    questions = [{"question_id": i} for i in range(1, 11)]

    first_run = shuffle_questions_for_attempt(questions, attempt_id=42, shuffle_enabled=True)
    second_run = shuffle_questions_for_attempt(questions, attempt_id=42, shuffle_enabled=True)

    assert first_run == second_run
    assert {q["question_id"] for q in first_run} == set(range(1, 11))
    assert questions == [{"question_id": i} for i in range(1, 11)]  # Original unchanged


def test_fr25_shuffle_disabled_keeps_original_order():
    questions = [{"question_id": 1}, {"question_id": 2}, {"question_id": 3}]

    result = shuffle_questions_for_attempt(questions, attempt_id=42, shuffle_enabled=False)

    assert result == questions