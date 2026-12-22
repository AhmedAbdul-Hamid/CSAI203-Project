import mysql.connector
from werkzeug.security import check_password_hash, generate_password_hash

import app as app_module


def _login(client, user_id=1, role="Student", full_name="Test User"):
    with client.session_transaction() as sess:
        sess["user_id"] = user_id
        sess["role"] = role
        sess["full_name"] = full_name


def _flashes(client):
    with client.session_transaction() as sess:
        return sess.get("_flashes", [])


def _capture_render(monkeypatch):
    rendered = []

    def fake_render(template, **context):
        rendered.append((template, context))
        return f"rendered:{template}"

    monkeypatch.setattr(app_module, "render_template", fake_render)
    return rendered


# --- DB helper, home, dashboard, logout ---
def test_get_db_connection_uses_db_config(monkeypatch):
    captured = {}

    def fake_connect(**kwargs):
        captured.update(kwargs)
        return "fake-conn"

    monkeypatch.setattr(app_module.mysql.connector, "connect", fake_connect)
    assert app_module.get_db_connection() == "fake-conn"
    assert captured == app_module.db_config


def test_home_redirects_based_on_session(client):
    resp = client.get("/")
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]

    _login(client)
    resp = client.get("/")
    assert resp.status_code == 302
    assert "/dashboard" in resp.headers["Location"]


def test_dashboard_requires_login_and_renders_user(client, monkeypatch):
    resp = client.get("/dashboard")
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]

    _login(client, user_id=5, role="Instructor", full_name="Dr. Ali")
    rendered = _capture_render(monkeypatch)
    resp = client.get("/dashboard")
    assert resp.status_code == 200
    assert rendered == [("dashboard.html", {"name": "Dr. Ali", "role": "Instructor"})]


def test_logout_clears_session_and_redirects(client):
    _login(client)
    resp = client.get("/logout")
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]
    with client.session_transaction() as sess:
        assert "user_id" not in sess


# --- Register & Login ---
def test_register_get_renders_template(client, monkeypatch):
    rendered = _capture_render(monkeypatch)
    resp = client.get("/register")
    assert resp.status_code == 200
    assert rendered == [("register.html", {})]


def test_register_post_success_hashes_password_and_redirects(client, monkeypatch, mock_db_factory):
    conn, cursor = mock_db_factory()
    monkeypatch.setattr(app_module, "get_db_connection", lambda: conn)

    resp = client.post(
        "/register",
        data={
            "full_name": "Omar",
            "email": "omar@example.com",
            "password": "secret123",
            "role": "Student",
        },
    )
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]
    assert conn.committed is True
    assert cursor.closed is True
    assert conn.closed is True
    sql, params = cursor.executed[0]
    assert "INSERT INTO USERS" in sql
    assert params[0] == "Omar"
    assert params[1] == "omar@example.com"
    assert params[2] != "secret123"
    assert check_password_hash(params[2], "secret123")
    assert params[3] == "Student"
    assert _flashes(client) == [("success", "Account created successfully! Please login.")]


def test_register_post_integrity_error_flashes_duplicate(client, monkeypatch, mock_db_factory):
    conn, _ = mock_db_factory(execute_error=mysql.connector.IntegrityError("dup"))
    monkeypatch.setattr(app_module, "get_db_connection", lambda: conn)
    rendered = _capture_render(monkeypatch)

    resp = client.post(
        "/register",
        data={"full_name": "Omar", "email": "omar@example.com", "password": "pw", "role": "Student"},
    )
    assert resp.status_code == 200
    assert rendered == [("register.html", {})]
    assert _flashes(client) == [("danger", "Email already registered!")]


def test_register_post_generic_error_flashes_db_error(client, monkeypatch, mock_db_factory):
    conn, _ = mock_db_factory(execute_error=RuntimeError("boom"))
    monkeypatch.setattr(app_module, "get_db_connection", lambda: conn)
    rendered = _capture_render(monkeypatch)

    resp = client.post(
        "/register",
        data={"full_name": "Omar", "email": "omar@example.com", "password": "pw", "role": "Student"},
    )
    assert resp.status_code == 200
    assert rendered == [("register.html", {})]
    assert _flashes(client) == [("danger", "Database error: boom")]


def test_login_get_renders_template(client, monkeypatch):
    rendered = _capture_render(monkeypatch)
    resp = client.get("/login")
    assert resp.status_code == 200
    assert rendered == [("login.html", {})]


def test_login_post_success_sets_session(client, monkeypatch, mock_db_factory):
    user = {
        "user_id": 9,
        "full_name": "Sara",
        "role": "Instructor",
        "password_hash": generate_password_hash("pass123"),
    }
    conn, cursor = mock_db_factory(fetchone_values=[user])
    monkeypatch.setattr(app_module, "get_db_connection", lambda: conn)

    resp = client.post("/login", data={"email": "sara@example.com", "password": "pass123"})
    assert resp.status_code == 302
    assert "/dashboard" in resp.headers["Location"]
    assert cursor.closed is True
    assert conn.closed is True
    with client.session_transaction() as sess:
        assert sess["user_id"] == 9
        assert sess["full_name"] == "Sara"
        assert sess["role"] == "Instructor"


def test_login_post_invalid_credentials_flashes_error(client, monkeypatch, mock_db_factory):
    conn, _ = mock_db_factory(fetchone_values=[None])
    monkeypatch.setattr(app_module, "get_db_connection", lambda: conn)
    rendered = _capture_render(monkeypatch)

    resp = client.post("/login", data={"email": "no@example.com", "password": "wrong"})
    assert resp.status_code == 200
    assert rendered == [("login.html", {})]
    assert _flashes(client) == [("danger", "Invalid email or password!")]


# --- Forgot & Reset password ---
def test_forgot_password_get_renders_template(client, monkeypatch):
    rendered = _capture_render(monkeypatch)
    resp = client.get("/forgot-password")
    assert resp.status_code == 200
    assert rendered == [("forgot_password.html", {})]


def test_forgot_password_post_existing_user_creates_token(client, monkeypatch, mock_db_factory):
    conn, cursor = mock_db_factory(fetchone_values=[{"user_id": 12}])
    monkeypatch.setattr(app_module, "get_db_connection", lambda: conn)

    resp = client.post("/forgot-password", data={"email": "ali@example.com"})
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]
    assert conn.committed is True
    assert cursor.closed is True
    assert conn.closed is True
    assert "INSERT INTO PASSWORD_RESET_TOKENS" in cursor.executed[1][0]
    assert cursor.executed[1][1][0] == 12
    flashes = _flashes(client)
    assert flashes[0][0] == "success"
    assert "Reset link generated" in flashes[0][1]


def test_forgot_password_post_unknown_user_shows_generic_message(client, monkeypatch, mock_db_factory):
    conn, cursor = mock_db_factory(fetchone_values=[None])
    monkeypatch.setattr(app_module, "get_db_connection", lambda: conn)

    resp = client.post("/forgot-password", data={"email": "missing@example.com"})
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]
    assert len(cursor.executed) == 1
    assert conn.committed is False
    assert _flashes(client) == [("success", "If that email exists, a reset link has been sent.")]


def test_reset_password_invalid_or_expired_token_redirects(client, monkeypatch, mock_db_factory):
    conn, cursor = mock_db_factory(fetchone_values=[None])
    monkeypatch.setattr(app_module, "get_db_connection", lambda: conn)

    resp = client.get("/reset-password/badtoken")
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]
    assert cursor.closed is True
    assert conn.closed is True
    assert _flashes(client) == [("danger", "Invalid or expired reset link.")]


def test_reset_password_get_valid_token_renders_form(client, monkeypatch, mock_db_factory):
    conn, cursor = mock_db_factory(fetchone_values=[{"token_id": 4, "user_id": 12}])
    monkeypatch.setattr(app_module, "get_db_connection", lambda: conn)
    rendered = _capture_render(monkeypatch)

    resp = client.get("/reset-password/goodtoken")
    assert resp.status_code == 200
    assert cursor.closed is True
    assert conn.closed is True
    assert rendered == [("reset_password.html", {"token": "goodtoken"})]


def test_reset_password_post_updates_password_and_marks_token_used(client, monkeypatch, mock_db_factory):
    conn, cursor = mock_db_factory(fetchone_values=[{"token_id": 4, "user_id": 12}])
    monkeypatch.setattr(app_module, "get_db_connection", lambda: conn)

    resp = client.post("/reset-password/goodtoken", data={"password": "newpassword"})
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]
    assert conn.committed is True
    assert cursor.closed is True
    assert conn.closed is True
    assert "UPDATE USERS SET password_hash" in cursor.executed[1][0]
    assert check_password_hash(cursor.executed[1][1][0], "newpassword")
    assert cursor.executed[1][1][1] == 12
    assert "UPDATE PASSWORD_RESET_TOKENS SET used_at = NOW()" in cursor.executed[2][0]
    assert cursor.executed[2][1] == (4,)
    assert _flashes(client) == [("success", "Password updated successfully! Please login.")]


# --- Instructor quiz report ---
def test_quiz_report_access_control(client):
    resp = client.get("/instructor/quizzes/1/report")
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]

    _login(client, role="Student")
    resp = client.get("/instructor/quizzes/1/report")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/")
    assert _flashes(client) == [("danger", "Access denied. Instructors only.")]


def test_quiz_report_not_found_redirects_home(client, monkeypatch, mock_db_factory):
    _login(client, role="Instructor")
    conn, cursor = mock_db_factory(fetchone_values=[None])
    monkeypatch.setattr(app_module, "get_db_connection", lambda: conn)

    resp = client.get("/instructor/quizzes/99/report")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/")
    assert cursor.closed is True
    assert conn.closed is True
    assert _flashes(client) == [("danger", "Quiz not found.")]


def test_quiz_report_success_renders_stats_and_results(client, monkeypatch, mock_db_factory):
    _login(client, role="Instructor")
    quiz = {"quiz_id": 3, "title": "Quiz 3"}
    stats = {"attempts_count": 2, "avg_score": 8.5, "max_score": 10, "min_score": 7}
    results = [{"student_name": "Ali", "total_score": 10, "percentage": 100.0}]
    conn, cursor = mock_db_factory(fetchone_values=[quiz, stats], fetchall_values=[results])
    monkeypatch.setattr(app_module, "get_db_connection", lambda: conn)
    rendered = _capture_render(monkeypatch)

    resp = client.get("/instructor/quizzes/3/report")
    assert resp.status_code == 200
    assert cursor.closed is True
    assert conn.closed is True
    assert rendered == [("report.html", {"quiz": quiz, "stats": stats, "results": results})]


# --- Take quiz ---
def test_take_quiz_requires_login_and_404_when_missing(client, monkeypatch):
    resp = client.get("/take-quiz/4")
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]

    _login(client)
    monkeypatch.setattr(app_module.QuizRepository, "get_quiz", lambda self, qid: None)
    resp = client.get("/take-quiz/4")
    assert resp.status_code == 404
    assert b"Quiz not found" in resp.data


def test_take_quiz_hides_correct_answers_and_filters_none_options(client, monkeypatch):
    _login(client)
    quiz = {"quiz_id": 4, "title": "Demo", "shuffle_questions": False}
    questions = [
        {
            "question_id": 1,
            "prompt": "Q1?",
            "question_type": "mcq",
            "points": 2,
            "option_a": "A",
            "option_b": "B",
            "option_c": None,
            "option_d": None,
            "correct_answer": "A",
        }
    ]
    monkeypatch.setattr(app_module.QuizRepository, "get_quiz", lambda self, qid: quiz)
    monkeypatch.setattr(app_module.QuizRepository, "get_questions", lambda self, qid: questions)
    rendered = _capture_render(monkeypatch)

    resp = client.get("/take-quiz/4")
    assert resp.status_code == 200
    tmpl, ctx = rendered[0]
    assert tmpl == "take_quiz.html"
    assert ctx["quiz"] == quiz
    assert len(ctx["questions"]) == 1
    assert "correct_answer" not in ctx["questions"][0]
    assert ctx["questions"][0]["options"] == ["A", "B"]


def test_take_quiz_shuffle_sets_and_reuses_session_seed(client, monkeypatch):
    _login(client)
    quiz = {"quiz_id": 4, "title": "Demo", "shuffle_questions": True}
    questions = [
        {
            "question_id": i,
            "prompt": f"Q{i}?",
            "question_type": "true_false",
            "points": 1,
            "option_a": "True",
            "option_b": "False",
            "option_c": None,
            "option_d": None,
            "correct_answer": "A",
        }
        for i in range(1, 5)
    ]
    monkeypatch.setattr(app_module.QuizRepository, "get_quiz", lambda self, qid: quiz)
    monkeypatch.setattr(app_module.QuizRepository, "get_questions", lambda self, qid: questions)
    rendered = _capture_render(monkeypatch)

    assert client.get("/take-quiz/4").status_code == 200
    with client.session_transaction() as sess:
        first_seed = sess["shuffle_seed_4"]
    first_ids = [q["question_id"] for q in rendered[0][1]["questions"]]

    assert client.get("/take-quiz/4").status_code == 200
    with client.session_transaction() as sess:
        second_seed = sess["shuffle_seed_4"]
    second_ids = [q["question_id"] for q in rendered[1][1]["questions"]]

    assert second_seed == first_seed
    assert second_ids == first_ids
    assert set(first_ids) == {1, 2, 3, 4}


# --- Submit quiz ---
def test_submit_quiz_auth_and_role_checks(client):
    resp = client.post("/submit-quiz/1", json={"answers": []})
    assert resp.status_code == 401
    assert resp.get_json() == {"error": "Please login first"}

    _login(client, role="Instructor")
    resp = client.post("/submit-quiz/1", json={"answers": []})
    assert resp.status_code == 403
    assert resp.get_json() == {"error": "Students only"}


def test_submit_quiz_not_found_and_attempt_limit_reached(client, monkeypatch, mock_db_factory):
    _login(client, user_id=2, role="Student")

    conn, cursor = mock_db_factory(fetchone_values=[None])
    monkeypatch.setattr(app_module, "get_db_connection", lambda: conn)
    resp = client.post("/submit-quiz/10", json={"answers": []})
    assert resp.status_code == 404
    assert resp.get_json() == {"error": "Quiz not found"}
    assert conn.rolled_back is True
    assert cursor.closed is True
    assert conn.closed is True

    conn, cursor = mock_db_factory(fetchone_values=[{"quiz_id": 10, "attempt_limit": 2}, {"attempts": 2}])
    monkeypatch.setattr(app_module, "get_db_connection", lambda: conn)
    resp = client.post("/submit-quiz/10", json={"answers": []})
    assert resp.status_code == 403
    assert resp.get_json() == {"error": "Attempt limit reached"}
    assert conn.rolled_back is True
    assert cursor.closed is True
    assert conn.closed is True


def test_submit_quiz_scores_answers_and_saves_result(client, monkeypatch, mock_db_factory):
    _login(client, user_id=2, role="Student")
    questions = [
        {"question_id": 1, "points": 2, "correct_answer": "A"},
        {"question_id": 2, "points": 3, "correct_answer": "B"},
        {"question_id": 3, "points": 5, "correct_answer": "True"},
    ]
    conn, cursor = mock_db_factory(
        fetchone_values=[{"quiz_id": 10, "attempt_limit": 2}, {"attempts": 1}],
        fetchall_values=[questions],
        lastrowid=55,
    )
    monkeypatch.setattr(app_module, "get_db_connection", lambda: conn)

    resp = client.post(
        "/submit-quiz/10",
        json={
            "answers": [
                {"question_id": 1, "selected_answer": "A"},
                {"question_id": 2, "selected_answer": "C"},
            ]
        },
    )
    assert resp.status_code == 200
    assert resp.get_json() == {
        "message": "Quiz submitted successfully",
        "total_score": 2.0,
        "percentage": 20.0,
    }
    assert conn.transaction_started is True
    assert conn.committed is True
    assert conn.rolled_back is False
    assert cursor.closed is True
    assert conn.closed is True

    answer_inserts = [params for sql, params in cursor.executed if "INSERT INTO ANSWERS" in sql]
    assert answer_inserts == [
        (55, 1, "A", True, 2),
        (55, 2, "C", False, 0),
        (55, 3, None, False, 0),
    ]
    result_inserts = [params for sql, params in cursor.executed if "INSERT INTO RESULTS" in sql]
    assert result_inserts == [(55, 2, 20.0)]


def test_submit_quiz_no_questions_returns_zero_percentage(client, monkeypatch, mock_db_factory):
    _login(client, user_id=2, role="Student")
    conn, _ = mock_db_factory(
        fetchone_values=[{"quiz_id": 10, "attempt_limit": 1}, {"attempts": 0}],
        fetchall_values=[[]],
        lastrowid=77,
    )
    monkeypatch.setattr(app_module, "get_db_connection", lambda: conn)

    resp = client.post("/submit-quiz/10", json={"answers": []})
    assert resp.status_code == 200
    assert resp.get_json() == {
        "message": "Quiz submitted successfully",
        "total_score": 0.0,
        "percentage": 0.0,
    }


def test_submit_quiz_exception_rolls_back_and_returns_500(client, monkeypatch, mock_db_factory):
    _login(client, user_id=2, role="Student")
    conn, cursor = mock_db_factory(execute_error=RuntimeError("db down"))
    monkeypatch.setattr(app_module, "get_db_connection", lambda: conn)

    resp = client.post("/submit-quiz/10", json={"answers": []})
    assert resp.status_code == 500
    assert resp.get_json() == {"error": "db down"}
    assert conn.rolled_back is True
    assert cursor.closed is True
    assert conn.closed is True
