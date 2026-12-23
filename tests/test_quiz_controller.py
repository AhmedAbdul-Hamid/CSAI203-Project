from datetime import datetime, timedelta

import pytest

import controllers.quiz_controller as quiz_controller


def _login(client, user_id=1, role="Instructor"):
    with client.session_transaction() as sess:
        sess["user_id"] = user_id
        sess["role"] = role


def _flashes(client):
    with client.session_transaction() as sess:
        return sess.get("_flashes", [])


def _capture_render(monkeypatch):
    rendered = []

    def fake_render(template, **context):
        rendered.append((template, context))
        return f"rendered:{template}"

    monkeypatch.setattr(quiz_controller, "render_template", fake_render)
    return rendered


def _future_form(**overrides):
    start = datetime.now().replace(second=0, microsecond=0) + timedelta(hours=1)
    end = start + timedelta(hours=2)
    data = {
        "title": "Midterm Quiz",
        "instructions": "Answer all questions",
        "duration_minutes": "30",
        "start_time": start.strftime(quiz_controller.FORM_FORMAT),
        "end_time": end.strftime(quiz_controller.FORM_FORMAT),
    }
    data.update(overrides)
    return data


# --- Access control & ownership ---
@pytest.mark.parametrize(
    "method,path",
    [
        ("GET", "/quizzes/"),
        ("GET", "/quizzes/create"),
        ("GET", "/quizzes/1"),
        ("GET", "/quizzes/1/questions/add"),
        ("POST", "/quizzes/1/publish"),
        ("POST", "/quizzes/1/archive"),
        ("POST", "/quizzes/1/restore"),
    ],
)
def test_unauthenticated_redirects_to_login(client, method, path):
    resp = client.open(path, method=method)
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]


def test_student_gets_403_on_quiz_management_routes(client):
    _login(client, user_id=2, role="Student")
    assert client.get("/quizzes/").status_code == 403
    assert client.post("/quizzes/1/publish").status_code == 403


def test_missing_quiz_returns_404(client, monkeypatch):
    _login(client)
    monkeypatch.setattr(quiz_controller.repo, "get_quiz", lambda qid: None)
    assert client.get("/quizzes/999").status_code == 404


def test_other_instructors_quiz_returns_403(client, monkeypatch):
    _login(client, user_id=1)
    monkeypatch.setattr(
        quiz_controller.repo,
        "get_quiz",
        lambda qid: {"quiz_id": qid, "instructor_id": 99, "status": "draft"},
    )
    assert client.get("/quizzes/5").status_code == 403


# --- Listing & details ---
def test_my_quizzes_renders_instructor_list(client, monkeypatch):
    _login(client, user_id=7)
    rendered = _capture_render(monkeypatch)
    fake_quizzes = [{"quiz_id": 1, "title": "Quiz 1"}]
    captured_uid = []
    monkeypatch.setattr(
        quiz_controller.repo,
        "list_quizzes_by_instructor",
        lambda uid: (captured_uid.append(uid) or fake_quizzes),
    )

    resp = client.get("/quizzes/")
    assert resp.status_code == 200
    assert captured_uid == [7]
    assert rendered == [("quiz/my_quizzes.html", {"quizzes": fake_quizzes})]


def test_quiz_details_sums_total_points(client, monkeypatch):
    _login(client, user_id=1)
    rendered = _capture_render(monkeypatch)
    quiz = {"quiz_id": 5, "instructor_id": 1, "status": "draft"}
    questions = [{"question_id": 1, "points": 2}, {"question_id": 2, "points": 3}]
    monkeypatch.setattr(quiz_controller.repo, "get_quiz", lambda qid: quiz)
    monkeypatch.setattr(quiz_controller.repo, "get_questions", lambda qid: questions)

    resp = client.get("/quizzes/5")
    assert resp.status_code == 200
    assert rendered[0][0] == "quiz/quiz_details.html"
    assert rendered[0][1]["total_points"] == 5
    assert rendered[0][1]["questions"] == questions


# --- Create quiz ---
def test_create_quiz_get_renders_defaults(client, monkeypatch):
    _login(client)
    rendered = _capture_render(monkeypatch)

    resp = client.get("/quizzes/create")
    assert resp.status_code == 200
    tmpl, ctx = rendered[0]
    assert tmpl == "quiz/create_quiz.html"
    assert ctx["error"] is None
    assert ctx["form"]["duration_minutes"] == 30


def test_create_quiz_post_success_redirects_to_add_question(client, monkeypatch):
    _login(client, user_id=3)
    saved = []
    monkeypatch.setattr(
        quiz_controller.repo,
        "create_quiz",
        lambda uid, quiz: (saved.append((uid, quiz)) or 42),
    )

    resp = client.post("/quizzes/create", data=_future_form())
    resp = client.post("/quizzes/create", data=_future_form(shuffle_questions="on"))
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/quizzes/42/questions/add")
    assert saved[0][0] == 3
    assert saved[0][1].title == "Midterm Quiz"
    assert saved[0][1].shuffle_questions is True
    assert _flashes(client) == [("success", "Quiz created. Now add its questions.")]


def test_create_quiz_post_validation_error_rerenders(client, monkeypatch):
    _login(client)
    rendered = _capture_render(monkeypatch)
    called = []
    monkeypatch.setattr(quiz_controller.repo, "create_quiz", lambda *a: called.append(a))

    resp = client.post("/quizzes/create", data=_future_form(title="   "))
    assert resp.status_code == 200
    assert called == []
    assert rendered[0][0] == "quiz/create_quiz.html"
    assert rendered[0][1]["error"] == "Title cannot be empty"


def test_create_quiz_post_invalid_duration_text_rerenders(client, monkeypatch):
    _login(client)
    rendered = _capture_render(monkeypatch)

    resp = client.post("/quizzes/create", data=_future_form(duration_minutes="abc"))
    assert resp.status_code == 200
    assert rendered[0][0] == "quiz/create_quiz.html"
    assert rendered[0][1]["error"] is not None


# --- Add question ---
def test_add_question_get_renders_defaults(client, monkeypatch):
    _login(client, user_id=1)
    rendered = _capture_render(monkeypatch)
    monkeypatch.setattr(
        quiz_controller.repo,
        "get_quiz",
        lambda qid: {"quiz_id": qid, "instructor_id": 1},
    )
    monkeypatch.setattr(
        quiz_controller.repo,
        "get_questions",
        lambda qid: [{"question_id": 1}, {"question_id": 2}],
    )

    resp = client.get("/quizzes/5/questions/add")
    assert resp.status_code == 200
    tmpl, ctx = rendered[0]
    assert tmpl == "quiz/add_question.html"
    assert ctx["question_count"] == 2
    assert ctx["form"]["question_type"] == "mcq"
    assert ctx["error"] is None


def test_add_question_post_success_redirects_with_flash(client, monkeypatch):
    _login(client, user_id=1)
    added = []
    monkeypatch.setattr(
        quiz_controller.repo,
        "get_quiz",
        lambda qid: {"quiz_id": qid, "instructor_id": 1},
    )
    monkeypatch.setattr(quiz_controller.repo, "get_questions", lambda qid: [])
    monkeypatch.setattr(
        quiz_controller.repo,
        "add_question",
        lambda qid, q: added.append((qid, q)),
    )

    resp = client.post(
        "/quizzes/5/questions/add",
        data={
            "prompt": "2 + 2?",
            "question_type": "mcq",
            "option_a": "4",
            "option_b": "5",
            "option_c": "",
            "option_d": "",
            "correct_answer": "A",
            "points": "2",
        },
    )
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/quizzes/5/questions/add")
    assert added[0][0] == 5
    assert added[0][1].points == 2
    assert _flashes(client) == [("success", "Question added successfully!")]


def test_add_question_post_validation_error_rerenders(client, monkeypatch):
    _login(client, user_id=1)
    rendered = _capture_render(monkeypatch)
    added = []
    monkeypatch.setattr(
        quiz_controller.repo,
        "get_quiz",
        lambda qid: {"quiz_id": qid, "instructor_id": 1},
    )
    monkeypatch.setattr(quiz_controller.repo, "get_questions", lambda qid: [])
    monkeypatch.setattr(quiz_controller.repo, "add_question", lambda *a: added.append(a))

    resp = client.post(
        "/quizzes/5/questions/add",
        data={
            "prompt": "   ",
            "question_type": "mcq",
            "option_a": "A",
            "option_b": "B",
            "option_c": "",
            "option_d": "",
            "correct_answer": "A",
            "points": "1",
        },
    )
    assert resp.status_code == 200
    assert added == []
    assert rendered[0][1]["error"] == "Question text cannot be empty"


# --- Publish, archive, restore ---
def test_publish_quiz_non_draft_flashes_error(client, monkeypatch):
    _login(client, user_id=1)
    called = []
    monkeypatch.setattr(
        quiz_controller.repo,
        "get_quiz",
        lambda qid: {"quiz_id": qid, "instructor_id": 1, "status": "published"},
    )
    monkeypatch.setattr(quiz_controller.repo, "get_questions", lambda qid: [{"id": 1}])
    monkeypatch.setattr(quiz_controller.repo, "publish_quiz", lambda qid: called.append(qid))

    resp = client.post("/quizzes/5/publish")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/quizzes/5")
    assert called == []
    assert _flashes(client) == [("error", "Only draft quizzes can be published.")]


def test_publish_quiz_without_questions_flashes_error(client, monkeypatch):
    _login(client, user_id=1)
    called = []
    monkeypatch.setattr(
        quiz_controller.repo,
        "get_quiz",
        lambda qid: {"quiz_id": qid, "instructor_id": 1, "status": "draft"},
    )
    monkeypatch.setattr(quiz_controller.repo, "get_questions", lambda qid: [])
    monkeypatch.setattr(quiz_controller.repo, "publish_quiz", lambda qid: called.append(qid))

    resp = client.post("/quizzes/5/publish")
    assert resp.status_code == 302
    assert called == []
    assert _flashes(client) == [("error", "Add at least one question before publishing.")]


def test_publish_quiz_success(client, monkeypatch):
    _login(client, user_id=1)
    called = []
    monkeypatch.setattr(
        quiz_controller.repo,
        "get_quiz",
        lambda qid: {"quiz_id": qid, "instructor_id": 1, "status": "draft"},
    )
    monkeypatch.setattr(quiz_controller.repo, "get_questions", lambda qid: [{"id": 1}])
    monkeypatch.setattr(quiz_controller.repo, "publish_quiz", lambda qid: called.append(qid))

    resp = client.post("/quizzes/5/publish")
    assert resp.status_code == 302
    assert called == [5]
    assert _flashes(client) == [("success", "Quiz published successfully!")]




def test_archive_quiz_success_and_error(client, monkeypatch):
    _login(client, user_id=1)
    updates = []
    monkeypatch.setattr(
        quiz_controller.repo,
        "update_quiz_status",
        lambda qid, status, prev: updates.append((qid, status, prev)),
    )

    monkeypatch.setattr(
        quiz_controller.repo,
        "get_quiz",
        lambda qid: {"quiz_id": qid, "instructor_id": 1, "status": "published"},
    )
    resp = client.post("/quizzes/5/archive")
    assert resp.status_code == 302
    assert updates == [(5, "archived", "published")]
    assert _flashes(client) == [("success", "Quiz archived successfully!")]

    monkeypatch.setattr(
        quiz_controller.repo,
        "get_quiz",
        lambda qid: {"quiz_id": qid, "instructor_id": 1, "status": "archived"},
    )
    resp = client.post("/quizzes/5/archive")
    assert resp.status_code == 302
    assert updates == [(5, "archived", "published")]
    flashes = _flashes(client)
    assert flashes[-1][0] == "error"
    assert "already archived" in flashes[-1][1]


def test_restore_quiz_success_and_error(client, monkeypatch):
    _login(client, user_id=1)
    updates = []
    monkeypatch.setattr(
        quiz_controller.repo,
        "update_quiz_status",
        lambda qid, status, prev: updates.append((qid, status, prev)),
    )

    monkeypatch.setattr(
        quiz_controller.repo,
        "get_quiz",
        lambda qid: {
            "quiz_id": qid,
            "instructor_id": 1,
            "status": "archived",
            "previous_status": "published",
        },
    )
    resp = client.post("/quizzes/5/restore")
    assert resp.status_code == 302
    assert updates == [(5, "published", None)]
    assert _flashes(client) == [("success", "Quiz restored successfully!")]

    monkeypatch.setattr(
        quiz_controller.repo,
        "get_quiz",
        lambda qid: {"quiz_id": qid, "instructor_id": 1, "status": "draft"},
    )
    resp = client.post("/quizzes/5/restore")
    assert resp.status_code == 302
    assert updates == [(5, "published", None)]
    flashes = _flashes(client)
    assert flashes[-1][0] == "error"
    assert "Only archived quizzes" in flashes[-1][1]
