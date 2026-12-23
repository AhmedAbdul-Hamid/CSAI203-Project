from datetime import datetime, timedelta

import pytest

import models.quiz_model as quiz_model
from models.quiz_model import Question, Quiz, QuizRepository


def _future_window(start_hours=1, window_hours=2):
    start = datetime.now() + timedelta(hours=start_hours)
    end = start + timedelta(hours=window_hours)
    return start, end


# --- Quiz validation (FR-06, FR-07) ---
def test_valid_quiz_strips_fields_and_sets_defaults():
    start, end = _future_window()
    quiz = Quiz("  Midterm  ", "  Read carefully  ", 30, start, end)

    assert quiz.title == "Midterm"
    assert quiz.instructions == "Read carefully"
    assert quiz.duration_minutes == 30
    assert quiz.start_time == start
    assert quiz.end_time == end


    assert quiz.shuffle_questions is False


def test_quiz_shuffle_flag_true():
    start, end = _future_window()
    quiz = Quiz("Final", "", 60, start, end, shuffle_questions=True)
    assert quiz.shuffle_questions is True


def test_quiz_empty_title_raises():
    start, end = _future_window()
    with pytest.raises(ValueError, match="Title cannot be empty"):
        Quiz("   ", "desc", 30, start, end)


@pytest.mark.parametrize("duration", [0, -10])
def test_quiz_invalid_duration_raises(duration):
    start, end = _future_window()
    with pytest.raises(ValueError, match="Duration must be greater than 0"):
        Quiz("Quiz", "desc", duration, start, end)


def test_quiz_end_before_or_equal_start_raises():
    start, _ = _future_window()
    with pytest.raises(ValueError, match="End time must be after start time"):
        Quiz("Quiz", "desc", 30, start, start)

    with pytest.raises(ValueError, match="End time must be after start time"):
        Quiz("Quiz", "desc", 30, start, start - timedelta(minutes=5))


def test_quiz_start_in_past_raises():
    start = datetime.now() - timedelta(minutes=10)
    end = start + timedelta(hours=2)
    with pytest.raises(ValueError, match="Start time cannot be in the past"):
        Quiz("Quiz", "desc", 30, start, end)


def test_quiz_duration_longer_than_window_raises():
    start, end = _future_window(start_hours=1, window_hours=1)
    with pytest.raises(ValueError, match="Duration is longer than the time between start and end"):
        Quiz("Quiz", "desc", 90, start, end)


# --- Question validation (FR-09) ---
def test_valid_mcq_two_options_normalizes_empty_to_none():
    q = Question("  2+2?  ", "  MCQ ", " 4 ", " 5 ", "  ", "", " b ", 2)

    assert q.prompt == "2+2?"
    assert q.question_type == "mcq"
    assert q.option_a == "4"
    assert q.option_b == "5"
    assert q.option_c is None
    assert q.option_d is None
    assert q.correct_answer == "B"
    assert q.points == 2


def test_valid_mcq_four_options():
    q = Question("Capital?", "mcq", "Cairo", "Rome", "Paris", "Madrid", "A", 1)
    assert q.option_c == "Paris"
    assert q.option_d == "Madrid"


def test_valid_true_false_fixes_options():
    q = Question("Python is interpreted", "TRUE_FALSE", "X", "Y", "Z", "W", "a", 1)

    assert q.question_type == "true_false"
    assert q.option_a == "True"
    assert q.option_b == "False"
    assert q.option_c is None
    assert q.option_d is None
    assert q.correct_answer == "A"


def test_question_empty_prompt_raises():
    with pytest.raises(ValueError, match="Question text cannot be empty"):
        Question("   ", "mcq", "A", "B", "", "", "A", 1)


def test_question_invalid_type_raises():
    with pytest.raises(ValueError, match="Question type must be multiple choice or true/false"):
        Question("Q?", "essay", "A", "B", "", "", "A", 1)


@pytest.mark.parametrize("points", [0, -2])
def test_question_non_positive_points_raises(points):
    with pytest.raises(ValueError, match="Points must be greater than 0"):
        Question("Q?", "mcq", "A", "B", "", "", "A", points)


def test_true_false_invalid_correct_answer_raises():
    with pytest.raises(ValueError, match="must be A \\(True\\) or B \\(False\\)"):
        Question("Q?", "true_false", "", "", "", "", "C", 1)


def test_mcq_missing_a_or_b_raises():
    with pytest.raises(ValueError, match="Options A and B are required"):
        Question("Q?", "mcq", "", "B", "", "", "B", 1)
    with pytest.raises(ValueError, match="Options A and B are required"):
        Question("Q?", "mcq", "A", "   ", "", "", "A", 1)


def test_mcq_invalid_correct_answer_raises():
    with pytest.raises(ValueError, match="Correct answer must be A, B, C or D"):
        Question("Q?", "mcq", "A", "B", "", "", "E", 1)


def test_mcq_empty_correct_option_raises():
    with pytest.raises(ValueError, match="Option C is empty"):
        Question("Q?", "mcq", "A", "B", "", "", "C", 1)


# --- DB helpers & QuizRepository ---
def test_get_connection_uses_app_db_config(flask_app, monkeypatch):
    captured = {}

    def fake_connect(**kwargs):
        captured.update(kwargs)
        return "conn"

    monkeypatch.setattr(quiz_model.mysql.connector, "connect", fake_connect)
    with flask_app.app_context():
        result = quiz_model._get_connection()

    assert result == "conn"
    assert captured == flask_app.config["DB_CONFIG"]


def test_execute_commits_and_closes_and_returns_lastrowid(monkeypatch, mock_db_factory):
    conn, cursor = mock_db_factory(lastrowid=7)
    monkeypatch.setattr(quiz_model, "_get_connection", lambda: conn)

    new_id = quiz_model._execute("INSERT INTO QUIZZES VALUES (%s)", (1,))

    assert new_id == 7
    assert cursor.executed == [("INSERT INTO QUIZZES VALUES (%s)", (1,))]
    assert conn.committed is True
    assert conn.closed is True


def test_query_returns_rows_and_closes(monkeypatch, mock_db_factory):
    conn, cursor = mock_db_factory(fetchall_values=[[{"quiz_id": 1}]])
    monkeypatch.setattr(quiz_model, "_get_connection", lambda: conn)

    rows = quiz_model._query("SELECT * FROM QUIZZES WHERE quiz_id = %s", (1,))

    assert rows == [{"quiz_id": 1}]
    assert cursor.executed == [("SELECT * FROM QUIZZES WHERE quiz_id = %s", (1,))]
    assert conn.closed is True


def test_repo_create_publish_and_update_status(monkeypatch):
    calls = []
    monkeypatch.setattr(quiz_model, "_execute", lambda sql, params=(): calls.append((sql, params)) or 11)

    repo = QuizRepository()
    start, end = _future_window()
    quiz = Quiz("T", "I", 20, start, end)

    assert repo.create_quiz(5, quiz) == 11
    assert repo.publish_quiz(11) == 11
    assert "INSERT INTO QUIZZES" in calls[0][0]
    assert calls[0][1] == (5, "T", "I", 20, start, end)
    assert "status = 'published'" in calls[1][0]
    quiz = Quiz("T", "I", 20, start, end, shuffle_questions=True)

    assert repo.create_quiz(5, quiz) == 11
    assert repo.publish_quiz(11) == 11
    assert repo.update_quiz_status(11, "archived", "published") == 11
    assert "INSERT INTO QUIZZES" in calls[0][0]
    assert calls[0][1] == (5, "T", "I", 20, start, end, True)
    assert "status = 'published'" in calls[1][0]
    assert calls[2][1] == ("archived", "published", 11)


def test_repo_get_quiz_found_and_none(monkeypatch):
    repo = QuizRepository()
    monkeypatch.setattr(quiz_model, "_query", lambda sql, params=(): [])
    assert repo.get_quiz(99) is None

    monkeypatch.setattr(quiz_model, "_query", lambda sql, params=(): [{"quiz_id": 99}])
    assert repo.get_quiz(99) == {"quiz_id": 99}


def test_repo_list_quizzes_and_questions(monkeypatch):
    calls = []
    monkeypatch.setattr(quiz_model, "_query", lambda sql, params=(): calls.append((sql, params)) or [{"id": 1}])
    monkeypatch.setattr(quiz_model, "_execute", lambda sql, params=(): calls.append((sql, params)) or 4)

    repo = QuizRepository()
    q = Question("P?", "true_false", "", "", "", "", "B", 3)

    assert repo.list_quizzes_by_instructor(2) == [{"id": 1}]
    assert repo.add_question(10, q) == 4
    assert repo.get_questions(10) == [{"id": 1}]
    assert calls[0][1] == (2,)
    assert calls[1][1] == (10, "P?", "true_false", "True", "False", None, None, "B", 3)
    assert calls[2][1] == (10,)


def test_repo_attempts_answers_results_and_finish(monkeypatch):
    exec_calls = []
    monkeypatch.setattr(quiz_model, "_query", lambda sql, params=(): [{"attempt_count": 2}])
    monkeypatch.setattr(quiz_model, "_execute", lambda sql, params=(): exec_calls.append((sql, params)) or 9)

    repo = QuizRepository()

    assert repo.get_attempt_count(1, 2) == 2
    assert repo.create_attempt(1, 2) == 9
    assert repo.save_answer(9, 3, "A", True, 5) == 9
    assert repo.save_result(9, 5, 100.0) == 9
    repo.finish_attempt(9)

    assert exec_calls[0][1] == (1, 2)
    assert exec_calls[1][1] == (9, 3, "A", True, 5)
    assert exec_calls[2][1] == (9, 5, 100.0)
    assert exec_calls[3][1] == (9,)
