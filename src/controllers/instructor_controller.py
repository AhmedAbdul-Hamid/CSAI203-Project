"""FR-16: Instructor dashboard routes."""

from functools import wraps
from datetime import datetime

from flask import (
    Blueprint, abort, redirect, render_template,
    session, url_for, current_app
)
import mysql.connector

instructor_bp = Blueprint("instructor", __name__, url_prefix="/instructor")


def instructor_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        if session.get("role") != "Instructor":
            abort(403)
        return view(*args, **kwargs)
    return wrapped


@instructor_bp.route("/dashboard")
@instructor_required
def dashboard():
    conn = mysql.connector.connect(**current_app.config["DB_CONFIG"])

    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT
                q.quiz_id,
                q.title,
                q.instructions,
                q.duration_minutes,
                q.start_time,
                q.end_time,
                q.status,
                (
                    SELECT COUNT(*)
                    FROM QUESTIONS question
                    WHERE question.quiz_id = q.quiz_id
                ) AS question_count,
                (
                    SELECT COUNT(*)
                    FROM ATTEMPTS attempt
                    WHERE attempt.quiz_id = q.quiz_id
                ) AS total_attempts,
                (
                    SELECT COUNT(DISTINCT attempt.student_id)
                    FROM ATTEMPTS attempt
                    WHERE attempt.quiz_id = q.quiz_id
                ) AS participating_students
            FROM QUIZZES q
            WHERE q.instructor_id = %s
            ORDER BY q.start_time DESC, q.quiz_id DESC
            """,
            (session["user_id"],)
        )
        quizzes = cursor.fetchall()

        # Use the saved draft/cancelled state where relevant; otherwise
        # calculate the schedule state from the quiz's start/end times.
        now = datetime.now()
        for quiz in quizzes:
            saved_status = (quiz.get("status") or "").strip().lower()
    
            if saved_status == "archived":
                quiz["display_status"] = "Archived"
            elif saved_status == "cancelled":
                quiz["display_status"] = "Cancelled"
            elif saved_status == "draft" or quiz["question_count"] == 0:
                quiz["display_status"] = "Draft"
            elif now < quiz["start_time"]:
                quiz["display_status"] = "Upcoming"
            elif now <= quiz["end_time"]:
                quiz["display_status"] = "Active"
            else:
                quiz["display_status"] = "Closed"

        return render_template(
            "instructor/dashboard.html",
            quizzes=quizzes,
            instructor_name=session.get("full_name", "Instructor")
        )
    finally:
        conn.close()
