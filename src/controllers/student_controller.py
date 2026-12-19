from flask import Blueprint, render_template, session, redirect, url_for, current_app
from datetime import datetime, timedelta
import mysql.connector
student_bp = Blueprint("student", __name__)


now = datetime.now()

quizzes = [
    {
        "quiz_id": 1,
        "title": "Introduction to Python",
        "description": "Test your Python fundamentals.",
        "duration": 30,
        "start_time": now - timedelta(hours=1),
        "end_time": now + timedelta(hours=2),
        "completed": False
    },
    {
        "quiz_id": 2,
        "title": "Data Structures",
        "description": "Test your knowledge of data structures.",
        "duration": 45,
        "start_time": now + timedelta(days=1),
        "end_time": now + timedelta(days=2),
        "completed": False
    },
    {
        "quiz_id": 3,
        "title": "Database Fundamentals",
        "description": "Test your database knowledge.",
        "duration": 60,
        "start_time": now - timedelta(days=3),
        "end_time": now - timedelta(days=2),
        "completed": True
    }
]



results = {
    1: [
        {"student": "Ahmed Hassan", "score": 18, "total": 20},
        {"student": "Mariam Ali", "score": 15, "total": 20},
        {"student": "Omar Mohamed", "score": 20, "total": 20},
        {"student": "Sara Mostafa", "score": 12, "total": 20}
    ],

    2: [
        {"student": "Ahmed Hassan", "score": 35, "total": 40},
        {"student": "Mariam Ali", "score": 30, "total": 40}
    ]
}



@student_bp.route("/available-quizzes")
def available_quizzes():
    if "user_id" not in session:
        return redirect(url_for("login"))

    if session.get("role", "").lower() != "student":
        return redirect(url_for("dashboard"))

    conn = mysql.connector.connect(**current_app.config["DB_CONFIG"])
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT quiz_id, title, instructions AS description,
               duration_minutes AS duration, start_time, end_time
        FROM QUIZZES
        WHERE status = 'published'
        ORDER BY quiz_id DESC
    """)

    quiz_list = cursor.fetchall()

    cursor.close()
    conn.close()

    current_time = datetime.now()

    for quiz in quiz_list:
        if current_time < quiz["start_time"]:
            quiz["status"] = "Upcoming"
        elif current_time <= quiz["end_time"]:
            quiz["status"] = "Available"
        else:
            quiz["status"] = "Closed"

    return render_template(
        "student/available_quizzes.html",
        quizzes=quiz_list
    )

@student_bp.route("/my-results")
def my_results():
    if "user_id" not in session:
        return redirect(url_for("login"))

    if session.get("role", "").lower() != "student":
        return redirect(url_for("dashboard"))

    conn = mysql.connector.connect(**current_app.config["DB_CONFIG"])
    cursor = conn.cursor(dictionary=True)

    cursor.execute("""
        SELECT q.title, a.submitted_at,
               r.total_score, r.percentage
        FROM ATTEMPTS a
        JOIN RESULTS r ON a.attempt_id = r.attempt_id
        JOIN QUIZZES q ON a.quiz_id = q.quiz_id
        WHERE a.student_id = %s
        AND a.submitted_at IS NOT NULL
        ORDER BY a.submitted_at DESC
    """, (session["user_id"],))

    results = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template("student/my_results.html", results=results)

@student_bp.route("/instructor/results")
def instructor_results():

    if "user_id" not in session:
        return redirect(url_for("login"))

    if session.get("role", "").lower() != "instructor":
        return redirect(url_for("dashboard"))

    selected_id = 1

    selected_results = results.get(selected_id, [])

    total_attempts = len(selected_results)

    if total_attempts > 0:

        scores = [student["score"] for student in selected_results]

        average = sum(scores) / total_attempts
        highest = max(scores)
        lowest = min(scores)

    else:
        average = highest = lowest = 0

    return render_template(
        "instructor/student_results.html",
        quizzes=quizzes,
        selected_id=selected_id,
        results=selected_results,
        total_attempts=total_attempts,
        average=round(average, 2),
        highest=highest,
        lowest=lowest
    )