from datetime import datetime, timedelta

import mysql.connector
import pytest

import controllers.instructor_controller as instructor_controller
import controllers.profile_controller as profile_controller
import controllers.student_controller as student_controller
from services.quiz_enhancements import (
    archive_quiz_state,
    find_unanswered_questions,
    is_quiz_visible_to_students,
    restore_quiz_state,
    shuffle_questions_for_attempt,
)


def _login(client, user_id=1, role="Student", full_name="Test User"):
    with client.session_transaction() as sess:
        sess["user_id"] = user_id
        sess["role"] = role
        if full_name is not None:
            sess["full_name"] = full_name


def _flashes(client):
    with client.session_transaction() as sess:
        return sess.get("_flashes", [])


def _capture_render(monkeypatch, module):
    rendered = []

    def fake_render(template, **context):
        rendered.append((template, context))
        return f"rendered:{template}"

    monkeypatch.setattr(module, "render_template", fake_render)
    return rendered


# --- Profile Controller (FR-05) ---
def test_profile_requires_login(client):
    resp = client.get("/profile")
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]


def test_profile_get_connection_uses_db_config(flask_app, monkeypatch):
    captured = {}

    def fake_connect(**kwargs):
        captured.update(kwargs)
        return "conn"

    monkeypatch.setattr(profile_controller.mysql.connector, "connect", fake_connect)
    with flask_app.app_context():
        result = profile_controller.get_connection()

    assert result == "conn"
    assert captured == flask_app.config["DB_CONFIG"]


def test_profile_get_renders_user(client, monkeypatch, mock_db_factory):
    _login(client, user_id=4, role="Student", full_name="Mona")
    user = {"user_id": 4, "full_name": "Mona", "email": "mona@example.com", "role": "Student"}
    conn, _ = mock_db_factory(fetchone_values=[user])
    monkeypatch.setattr(profile_controller, "get_connection", lambda: conn)
    rendered = _capture_render(monkeypatch, profile_controller)

    resp = client.get("/profile")
    assert resp.status_code == 200
    assert conn.closed is True
    assert rendered == [("profile.html", {"user": user})]


def test_profile_missing_user_clears_session_and_redirects(client, monkeypatch, mock_db_factory):
    _login(client, user_id=4, role="Student", full_name="Mona")
    conn, _ = mock_db_factory(fetchone_values=[None])
    monkeypatch.setattr(profile_controller, "get_connection", lambda: conn)

    resp = client.get("/profile")
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]
    assert conn.closed is True
    with client.session_transaction() as sess:
        assert "user_id" not in sess
    assert _flashes(client) == [("danger", "Your account could not be found. Please log in again.")]


@pytest.mark.parametrize(
    "full_name,email,expected_msg",
    [
        ("   ", "a@b.com", "Full name is required."),
        ("A" * 101, "a@b.com", "Full name must be 100 characters or fewer."),
        ("Ali", "", "Please enter a valid email address."),
        ("Ali", "invalid-email", "Please enter a valid email address."),
        ("Ali", "a b@c.com", "Please enter a valid email address."),
        ("Ali", ("a" * 95) + "@b.com", "Email must be 100 characters or fewer."),
    ],
)
def test_profile_post_validation_errors(client, monkeypatch, mock_db_factory, full_name, email, expected_msg):
    _login(client, user_id=4)
    user = {"user_id": 4, "full_name": "Ali", "email": "ali@example.com", "role": "Student"}
    conn, cursor = mock_db_factory(fetchone_values=[user])
    monkeypatch.setattr(profile_controller, "get_connection", lambda: conn)
    _capture_render(monkeypatch, profile_controller)

    resp = client.post("/profile", data={"full_name": full_name, "email": email})
    assert resp.status_code == 200
    assert conn.committed is False
    assert conn.closed is True
    assert not any("UPDATE USERS" in sql for sql, _ in cursor.executed)
    assert _flashes(client) == [("danger", expected_msg)]


def test_profile_post_duplicate_email_flashes_error(client, monkeypatch, mock_db_factory):
    _login(client, user_id=4)
    user = {"user_id": 4, "full_name": "Ali", "email": "ali@example.com", "role": "Student"}
    conn, cursor = mock_db_factory(fetchone_values=[{"user_id": 99}, user])
    monkeypatch.setattr(profile_controller, "get_connection", lambda: conn)
    _capture_render(monkeypatch, profile_controller)

    resp = client.post("/profile", data={"full_name": "Ali", "email": "taken@example.com"})
    assert resp.status_code == 200
    assert conn.committed is False
    assert conn.closed is True
    assert not any("UPDATE USERS" in sql for sql, _ in cursor.executed)
    assert _flashes(client) == [("danger", "That email address is already used by another account.")]


def test_profile_post_success_updates_db_and_session(client, monkeypatch, mock_db_factory):
    _login(client, user_id=4, full_name="Old Name")
    conn, cursor = mock_db_factory(fetchone_values=[None])
    monkeypatch.setattr(profile_controller, "get_connection", lambda: conn)

    resp = client.post("/profile", data={"full_name": "  New Name  ", "email": "  NEW@Example.COM  "})
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/profile")
    assert conn.committed is True
    assert conn.closed is True
    assert cursor.executed[1][1] == ("New Name", "new@example.com", 4)
    with client.session_transaction() as sess:
        assert sess["full_name"] == "New Name"
    assert _flashes(client) == [("success", "Your profile was updated successfully.")]


def test_profile_db_error_rolls_back_and_redirects_dashboard(client, monkeypatch, mock_db_factory):
    _login(client, user_id=4)
    conn, _ = mock_db_factory(execute_error=mysql.connector.Error("db fail"))
    monkeypatch.setattr(profile_controller, "get_connection", lambda: conn)

    resp = client.get("/profile")
    assert resp.status_code == 302
    assert "/dashboard" in resp.headers["Location"]
    assert conn.rolled_back is True
    assert conn.closed is True
    assert _flashes(client) == [("danger", "A database error occurred while saving your profile.")]


# --- Instructor Dashboard Controller (FR-16) ---
def test_instructor_dashboard_access_control(client):
    resp = client.get("/instructor/dashboard")
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]

    _login(client, role="Student")
    assert client.get("/instructor/dashboard").status_code == 403


def test_instructor_dashboard_computes_display_statuses(client, monkeypatch, mock_db_factory):
    _login(client, user_id=10, role="Instructor", full_name=None)
    now = datetime.now()
    quizzes = [
        {"quiz_id": 1, "status": "archived", "question_count": 3, "start_time": now + timedelta(hours=1), "end_time": now + timedelta(hours=2)},
        {"quiz_id": 2, "status": "cancelled", "question_count": 3, "start_time": now + timedelta(hours=1), "end_time": now + timedelta(hours=2)},
        {"quiz_id": 3, "status": "draft", "question_count": 3, "start_time": now - timedelta(hours=1), "end_time": now + timedelta(hours=1)},
        {"quiz_id": 4, "status": "published", "question_count": 0, "start_time": now - timedelta(hours=1), "end_time": now + timedelta(hours=1)},
        {"quiz_id": 5, "status": "published", "question_count": 2, "start_time": now + timedelta(hours=1), "end_time": now + timedelta(hours=2)},
        {"quiz_id": 6, "status": "published", "question_count": 2, "start_time": now - timedelta(hours=1), "end_time": now + timedelta(hours=1)},
        {"quiz_id": 7, "status": "published", "question_count": 2, "start_time": now - timedelta(hours=3), "end_time": now - timedelta(hours=1)},
    ]
    conn, cursor = mock_db_factory(fetchall_values=[quizzes])
    monkeypatch.setattr(instructor_controller.mysql.connector, "connect", lambda **kw: conn)
    rendered = _capture_render(monkeypatch, instructor_controller)

    resp = client.get("/instructor/dashboard")
    assert resp.status_code == 200
    assert conn.closed is True
    assert cursor.executed[0][1] == (10,)
    tmpl, ctx = rendered[0]
    assert tmpl == "instructor/dashboard.html"
    assert ctx["instructor_name"] == "Instructor"
    statuses = [q["display_status"] for q in ctx["quizzes"]]
    assert statuses == ["Archived", "Cancelled", "Draft", "Draft", "Upcoming", "Active", "Closed"]


# --- Student Controller ---
def test_available_quizzes_access_control(client):
    resp = client.get("/available-quizzes")
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]

    _login(client, role="Instructor")
    resp = client.get("/available-quizzes")
    assert resp.status_code == 302
    assert "/dashboard" in resp.headers["Location"]


def test_available_quizzes_classifies_time_windows(client, monkeypatch, mock_db_factory):
    _login(client, user_id=2, role="Student")
    now = datetime.now()
    rows = [
        {"quiz_id": 1, "start_time": now + timedelta(hours=1), "end_time": now + timedelta(hours=2)},
        {"quiz_id": 2, "start_time": now - timedelta(hours=1), "end_time": now + timedelta(hours=1)},
        {"quiz_id": 3, "start_time": now - timedelta(hours=3), "end_time": now - timedelta(hours=1)},
    ]
    conn, cursor = mock_db_factory(fetchall_values=[rows])
    monkeypatch.setattr(student_controller.mysql.connector, "connect", lambda **kw: conn)
    rendered = _capture_render(monkeypatch, student_controller)

    resp = client.get("/available-quizzes")
    assert resp.status_code == 200
    assert cursor.closed is True
    assert conn.closed is True
    tmpl, ctx = rendered[0]
    assert tmpl == "student/available_quizzes.html"
    assert [q["status"] for q in ctx["quizzes"]] == ["Upcoming", "Available", "Closed"]


def test_my_results_access_control_and_success(client, monkeypatch, mock_db_factory):
    resp = client.get("/my-results")
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]

    _login(client, role="Instructor")
    resp = client.get("/my-results")
    assert resp.status_code == 302
    assert "/dashboard" in resp.headers["Location"]

    _login(client, user_id=8, role="Student")
    rows = [{"title": "Midterm", "total_score": 18, "percentage": 90.0}]
    conn, cursor = mock_db_factory(fetchall_values=[rows])
    monkeypatch.setattr(student_controller.mysql.connector, "connect", lambda **kw: conn)
    rendered = _capture_render(monkeypatch, student_controller)

    resp = client.get("/my-results")
    assert resp.status_code == 200
    assert cursor.executed[0][1] == (8,)
    assert cursor.closed is True
    assert conn.closed is True
    assert rendered == [("student/my_results.html", {"results": rows})]


def test_instructor_results_access_control_and_stats(client, monkeypatch):
    resp = client.get("/instructor/results")
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]

    _login(client, role="Student")
    resp = client.get("/instructor/results")
    assert resp.status_code == 302
    assert "/dashboard" in resp.headers["Location"]

    # render_template is mocked because instructor/student_results.html is missing in templates/
    _login(client, role="Instructor")
    rendered = _capture_render(monkeypatch, student_controller)

    resp = client.get("/instructor/results")
    assert resp.status_code == 200
    tmpl, ctx = rendered[0]
    assert tmpl == "instructor/student_results.html"
    assert ctx["selected_id"] == 1
    assert ctx["total_attempts"] == 4
    assert ctx["average"] == 16.25
    assert ctx["highest"] == 20
    assert ctx["lowest"] == 12


def test_instructor_results_empty_stats(client, monkeypatch):
    _login(client, role="Instructor")
    monkeypatch.setattr(student_controller, "results", {})
    rendered = _capture_render(monkeypatch, student_controller)

    resp = client.get("/instructor/results")
    assert resp.status_code == 200
    _, ctx = rendered[0]
    assert ctx["total_attempts"] == 0
    assert ctx["average"] == 0
    assert ctx["highest"] == 0
    assert ctx["lowest"] == 0


# --- Extra Bonus Edge Cases (FR-23, FR-24, FR-25) ---
def test_fr23_none_values_and_empty_questions():
    res = find_unanswered_questions([{"question_id": 1}], {1: None})
    assert res == {
        "has_unanswered": True,
        "unanswered_count": 1,
        "unanswered_questions": [{"question_id": 1, "number": 1}],
    }
    assert find_unanswered_questions([], {}) == {
        "has_unanswered": False,
        "unanswered_count": 0,
        "unanswered_questions": [],
    }


def test_fr24_edge_cases_for_archive_restore_and_visibility():
    assert archive_quiz_state("  Published  ") == {
        "status": "archived",
        "previous_status": "published",
    }
    with pytest.raises(ValueError, match="Cannot archive quiz"):
        archive_quiz_state("unknown")
    with pytest.raises(ValueError, match="Cannot archive quiz"):
        archive_quiz_state("")

    assert restore_quiz_state(" ARCHIVED ", " CLOSED ") == {
        "status": "closed",
        "previous_status": None,
    }
    assert restore_quiz_state("archived", "invalid_status") == {
        "status": "draft",
        "previous_status": None,
    }

    assert is_quiz_visible_to_students("  PUBLISHED ") is True
    assert is_quiz_visible_to_students(None) is False
    assert is_quiz_visible_to_students("") is False
def test_fr25_empty_list_and_different_seeds():
    assert shuffle_questions_for_attempt([], attempt_id=1, shuffle_enabled=True) == []

    questions = [{"question_id": i} for i in range(1, 11)]
    run_one = shuffle_questions_for_attempt(questions, attempt_id=1, shuffle_enabled=True)
    run_two = shuffle_questions_for_attempt(questions, attempt_id=2, shuffle_enabled=True)
    assert run_one != run_two
    assert {q["question_id"] for q in run_one} == {q["question_id"] for q in run_two}
