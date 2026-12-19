from flask import Blueprint, render_template, session, redirect, url_for
from datetime import datetime, timedeltas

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

    current_time = datetime.now()

    quiz_list = []

    for quiz in quizzes:

        quiz_copy = quiz.copy()

        if quiz_copy["completed"]:
            quiz_copy["status"] = "Completed"

        elif current_time < quiz_copy["start_time"]:
            quiz_copy["status"] = "Upcoming"

        elif current_time <= quiz_copy["end_time"]:
            quiz_copy["status"] = "Available"

        else:
            quiz_copy["status"] = "Closed"

        quiz_list.append(quiz_copy)

    return render_template(
        "student/available_quizzes.html",
        quizzes=quiz_list
    )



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