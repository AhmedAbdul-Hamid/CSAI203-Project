import random

VALID_ACTIVE_STATUSES = {"draft", "published", "closed"}


# ---------- FR-23: Unanswered Questions Alert ----------
def find_unanswered_questions(
    questions: list[dict], answers_by_question_id: dict
) -> dict:
    """Return unanswered question IDs, 1-based numbers, and count."""
    unanswered = []
    for index, question in enumerate(questions, start=1):
        q_id = question["question_id"]
        response = answers_by_question_id.get(q_id)
        if response is None or str(response).strip() == "":
            unanswered.append({"question_id": q_id, "number": index})

    return {
        "has_unanswered": len(unanswered) > 0,
        "unanswered_count": len(unanswered),
        "unanswered_questions": unanswered,
    }


# ---------- FR-24: Archive and Restore Quiz ----------
def archive_quiz_state(current_status: str) -> dict:
    """Validate archiving and return fields to update in QUIZZES."""
    status = (current_status or "").strip().lower()
    if status == "archived":
        raise ValueError("Quiz is already archived.")
    if status not in VALID_ACTIVE_STATUSES:
        raise ValueError(f"Cannot archive quiz with status: {current_status!r}")
    return {"status": "archived", "previous_status": status}


def restore_quiz_state(
    current_status: str, previous_status: str | None
) -> dict:
    """Validate restoring an archived quiz to its previous status (or draft)."""
    status = (current_status or "").strip().lower()
    if status != "archived":
        raise ValueError("Only archived quizzes can be restored.")
    target = (previous_status or "draft").strip().lower()
    if target not in VALID_ACTIVE_STATUSES:
        target = "draft"
    return {"status": target, "previous_status": None}


def is_quiz_visible_to_students(status: str) -> bool:
    """Only published quizzes should appear or allow new attempts for students."""
    return (status or "").strip().lower() == "published"


# ---------- FR-25: Shuffle Question Order ----------
def shuffle_questions_for_attempt(
    questions: list[dict],
    attempt_id: int,
    shuffle_enabled: bool,
) -> list[dict]:
    """Deterministically shuffle questions per attempt when enabled."""
    ordered = list(questions)
    if not shuffle_enabled:
        return ordered

    rng = random.Random(attempt_id)
    rng.shuffle(ordered)
    return ordered