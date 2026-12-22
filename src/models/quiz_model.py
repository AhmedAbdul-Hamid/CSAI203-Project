"""Model layer for quiz creation (FR-06, FR-07, FR-09).

Contains:
  - Quiz       : one quiz + its validation rules
  - Question   : one question + its validation rules
  - QuizRepository : the only class that talks to MySQL
"""
from datetime import datetime

import mysql.connector
from flask import current_app


# ------------------------------------------------------------
# Database helpers (connection settings come from app.config["DB_CONFIG"])
# ------------------------------------------------------------
def _get_connection():
    return mysql.connector.connect(**current_app.config["DB_CONFIG"])


def _execute(sql, params=()):
    """Run INSERT/UPDATE and return the new row id."""
    conn = _get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute(sql, params)
        conn.commit()
        return cursor.lastrowid
    finally:
        conn.close()


def _query(sql, params=()):
    """Run SELECT and return a list of dictionaries."""
    conn = _get_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(sql, params)
        return cursor.fetchall()
    finally:
        conn.close()


# ------------------------------------------------------------
# Quiz (FR-06 + FR-07)
# ------------------------------------------------------------
class Quiz:
    def __init__(self, title, instructions, duration_minutes, start_time, end_time, shuffle_questions=False):
        title = title.strip()

        # FR-06: quiz information
        if title == "":
            raise ValueError("Title cannot be empty")

        # FR-07: time configuration
        if duration_minutes <= 0:
            raise ValueError("Duration must be greater than 0")
        if end_time <= start_time:
            raise ValueError("End time must be after start time")
        if start_time < datetime.now():
            raise ValueError("Start time cannot be in the past")
        window_minutes = (end_time - start_time).total_seconds() / 60
        if duration_minutes > window_minutes:
            raise ValueError("Duration is longer than the time between start and end")

        self.title = title
        self.instructions = instructions.strip()
        self.duration_minutes = duration_minutes
        self.start_time = start_time
        self.end_time = end_time
        self.shuffle_questions = shuffle_questions


# ------------------------------------------------------------
# Question (FR-09)
# ------------------------------------------------------------
class Question:
    TYPES = ("mcq", "true_false")

    def __init__(self, prompt, question_type, option_a, option_b,
                 option_c, option_d, correct_answer, points):
        prompt = prompt.strip()
        question_type = question_type.strip().lower()
        correct_answer = correct_answer.strip().upper()

        if prompt == "":
            raise ValueError("Question text cannot be empty")
        if question_type not in Question.TYPES:
            raise ValueError("Question type must be multiple choice or true/false")
        if points <= 0:
            raise ValueError("Points must be greater than 0")

        if question_type == "true_false":
            # options are fixed: A = True, B = False
            if correct_answer not in ("A", "B"):
                raise ValueError("For true/false, the correct answer must be A (True) or B (False)")
            option_a, option_b, option_c, option_d = "True", "False", None, None
        else:
            option_a = option_a.strip()
            option_b = option_b.strip()
            option_c = option_c.strip()
            option_d = option_d.strip()
            if option_a == "" or option_b == "":
                raise ValueError("Options A and B are required")
            if correct_answer not in ("A", "B", "C", "D"):
                raise ValueError("Correct answer must be A, B, C or D")
            options = {"A": option_a, "B": option_b, "C": option_c, "D": option_d}
            if options[correct_answer] == "":
                raise ValueError("Option " + correct_answer + " is empty, so it cannot be the correct answer")
            option_c = option_c or None
            option_d = option_d or None

        self.prompt = prompt
        self.question_type = question_type
        self.option_a = option_a
        self.option_b = option_b
        self.option_c = option_c
        self.option_d = option_d
        self.correct_answer = correct_answer
        self.points = points


# ------------------------------------------------------------
# Repository: all SQL for quizzes and questions lives here
# ------------------------------------------------------------
class QuizRepository:
    def create_quiz(self, instructor_id, quiz):
        return _execute(
            "INSERT INTO QUIZZES (instructor_id, title, instructions, "
            "duration_minutes, start_time, end_time, shuffle_questions) VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (instructor_id, quiz.title, quiz.instructions,
             quiz.duration_minutes, quiz.start_time, quiz.end_time, quiz.shuffle_questions))

    def publish_quiz(self, quiz_id):
     return _execute(
        "UPDATE QUIZZES SET status = 'published' WHERE quiz_id = %s",
        (quiz_id,))

    def update_quiz_status(self, quiz_id, status, previous_status):
        return _execute(
            "UPDATE QUIZZES SET status = %s, previous_status = %s "
            "WHERE quiz_id = %s",
            (status, previous_status, quiz_id))

    def get_quiz(self, quiz_id):
        rows = _query("SELECT * FROM QUIZZES WHERE quiz_id = %s", (quiz_id,))
        if len(rows) == 0:
            return None
        return rows[0]

    def list_quizzes_by_instructor(self, instructor_id):
        return _query(
            "SELECT q.*, (SELECT COUNT(*) FROM QUESTIONS WHERE quiz_id = q.quiz_id) "
            "AS question_count FROM QUIZZES q WHERE q.instructor_id = %s "
            "ORDER BY q.quiz_id DESC", (instructor_id,))

    def add_question(self, quiz_id, question):
        return _execute(
            "INSERT INTO QUESTIONS (quiz_id, prompt, question_type, option_a, option_b, "
            "option_c, option_d, correct_answer, points) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (quiz_id, question.prompt, question.question_type, question.option_a,
             question.option_b, question.option_c, question.option_d,
             question.correct_answer, question.points))

    def get_questions(self, quiz_id):
        return _query(
            "SELECT * FROM QUESTIONS WHERE quiz_id = %s ORDER BY question_id", (quiz_id,))


    # -----------------------------------------------
    # Quiz attempts
    # ---------------------------------------------
    def get_attempt_count(self, quiz_id, student_id):
        rows = _query(
            "SELECT COUNT(*) AS attempt_count FROM ATTEMPTS "
            "WHERE quiz_id = %s AND student_id = %s",
            (quiz_id, student_id))
        return rows[0]["attempt_count"]

    def create_attempt(self, quiz_id, student_id):
        return _execute(
            "INSERT INTO ATTEMPTS (quiz_id, student_id) VALUES (%s, %s)",
            (quiz_id, student_id))

    # -----------------------------------------------
    # Submitted answers
    # --------------------------------------------
    def save_answer(self, attempt_id, question_id, selected_answer,
                    is_correct, earned_points):
        return _execute(
            "INSERT INTO ANSWERS (attempt_id, question_id, selected_answer, "
            "is_correct, earned_points) VALUES (%s, %s, %s, %s, %s)",
            (attempt_id, question_id, selected_answer,
             is_correct, earned_points))

    # ---------------------------------------
    # Results
    # ---------------------------------------
    def save_result(self, attempt_id, total_score, percentage):
        return _execute(
            "INSERT INTO RESULTS (attempt_id, total_score, percentage, published_at) "
            "VALUES (%s, %s, %s, NOW())",
            (attempt_id, total_score, percentage))

    def finish_attempt(self, attempt_id):
        _execute(
            "UPDATE ATTEMPTS SET submitted_at = NOW() WHERE attempt_id = %s",
            (attempt_id,))