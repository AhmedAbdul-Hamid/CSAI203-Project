"""Controller layer for quiz creation (FR-06, FR-07, FR-09).

Receives the browser requests, uses the Model, and chooses the View (template).
Only logged-in instructors can use these pages.
"""
from datetime import datetime, timedelta
from functools import wraps

from flask import (Blueprint, abort, flash, redirect, render_template,
                   request, session, url_for)

from models.quiz_model import Question, Quiz, QuizRepository
from services.quiz_enhancements import archive_quiz_state, restore_quiz_state

quiz_bp = Blueprint("quiz", __name__, url_prefix="/quizzes")
repo = QuizRepository()

# Must match the value saved in USERS.role for instructors (see register.html)
INSTRUCTOR_ROLE = "Instructor"

# Format sent by <input type="datetime-local">
FORM_FORMAT = "%Y-%m-%dT%H:%M"


def instructor_required(view):
    """Allow only logged-in instructors (role-based access, FR-03)."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        if session.get("role") != INSTRUCTOR_ROLE:
            abort(403)
        return view(*args, **kwargs)
    return wrapper


def get_own_quiz_or_abort(quiz_id):
    """Return the quiz only if it belongs to the logged-in instructor."""
    quiz = repo.get_quiz(quiz_id)
    if quiz is None:
        abort(404)
    if quiz["instructor_id"] != session["user_id"]:
        abort(403)
    return quiz


# List of my quizzes
@quiz_bp.route("/")
@instructor_required
def my_quizzes():
    quizzes = repo.list_quizzes_by_instructor(session["user_id"])
    return render_template("quiz/my_quizzes.html", quizzes=quizzes)


# FR-06 + FR-07: create a quiz and set its time
@quiz_bp.route("/create", methods=["GET", "POST"])
@instructor_required
def create_quiz():
    if request.method == "GET":
        start = datetime.now().replace(second=0, microsecond=0) + timedelta(hours=1)
        form = {
            "title": "",
            "instructions": "",
            "duration_minutes": 30,
            "start_time": start.strftime(FORM_FORMAT),
            "end_time": (start + timedelta(hours=2)).strftime(FORM_FORMAT),
        }
        return render_template("quiz/create_quiz.html", form=form, error=None)

    form = request.form
    try:
        quiz = Quiz(
            title=form["title"],
            instructions=form["instructions"],
            duration_minutes=int(form["duration_minutes"]),
            start_time=datetime.strptime(form["start_time"], FORM_FORMAT),
            end_time=datetime.strptime(form["end_time"], FORM_FORMAT),
            shuffle_questions=form.get("shuffle_questions") == "on",
        )
    except ValueError as error:
        return render_template("quiz/create_quiz.html", form=form, error=str(error))

    quiz_id = repo.create_quiz(session["user_id"], quiz)
    flash("Quiz created. Now add its questions.", "success")
    return redirect(url_for("quiz.add_question", quiz_id=quiz_id))


# FR-09: add a question to a quiz
@quiz_bp.route("/<int:quiz_id>/questions/add", methods=["GET", "POST"])
@instructor_required
def add_question(quiz_id):
    quiz = get_own_quiz_or_abort(quiz_id)
    question_count = len(repo.get_questions(quiz_id))
    error = None
    form = {"question_type": "mcq", "correct_answer": "A", "points": 1}

    if request.method == "POST":
        form = request.form
        try:
            question = Question(
                prompt=form["prompt"],
                question_type=form["question_type"],
                option_a=form["option_a"],
                option_b=form["option_b"],
                option_c=form["option_c"],
                option_d=form["option_d"],
                correct_answer=form["correct_answer"],
                points=int(form["points"]),
            )
            repo.add_question(quiz_id, question)
            flash("Question added successfully!", "success")
            return redirect(url_for("quiz.add_question", quiz_id=quiz_id))
        except ValueError as ex:
            error = str(ex)

    return render_template("quiz/add_question.html", quiz=quiz,
                           question_count=question_count, form=form, error=error)


# Quiz summary with all its questions
@quiz_bp.route("/<int:quiz_id>")
@instructor_required
def quiz_details(quiz_id):
    quiz = get_own_quiz_or_abort(quiz_id)
    questions = repo.get_questions(quiz_id)
    total_points = sum(q["points"] for q in questions)
    return render_template("quiz/quiz_details.html", quiz=quiz,
                           questions=questions, total_points=total_points)

# Publish a draft quiz
@quiz_bp.route("/<int:quiz_id>/publish", methods=["POST"])
@instructor_required
def publish_quiz(quiz_id):
    quiz = get_own_quiz_or_abort(quiz_id)
    questions = repo.get_questions(quiz_id)

    if quiz["status"] != "draft":
        flash("Only draft quizzes can be published.", "error")
    elif len(questions) == 0:
        flash("Add at least one question before publishing.", "error")
    else:
        repo.publish_quiz(quiz_id)
        flash("Quiz published successfully!", "success")

    return redirect(url_for("quiz.quiz_details", quiz_id=quiz_id))



# Archive a quiz
@quiz_bp.route("/<int:quiz_id>/archive", methods=["POST"])
@instructor_required
def archive_quiz(quiz_id):
    quiz = get_own_quiz_or_abort(quiz_id)

    try:
        state = archive_quiz_state(quiz["status"])
        repo.update_quiz_status(
            quiz_id, state["status"], state["previous_status"]
        )
        flash("Quiz archived successfully!", "success")
    except ValueError as error:
        flash(str(error), "error")

    return redirect(url_for("quiz.quiz_details", quiz_id=quiz_id))


# Restore an archived quiz
@quiz_bp.route("/<int:quiz_id>/restore", methods=["POST"])
@instructor_required
def restore_quiz(quiz_id):
    quiz = get_own_quiz_or_abort(quiz_id)

    try:
        state = restore_quiz_state(
            quiz["status"], quiz.get("previous_status")
        )
        repo.update_quiz_status(
            quiz_id, state["status"], state["previous_status"]
        )
        flash("Quiz restored successfully!", "success")
    except ValueError as error:
        flash(str(error), "error")

    return redirect(url_for("quiz.quiz_details", quiz_id=quiz_id))
