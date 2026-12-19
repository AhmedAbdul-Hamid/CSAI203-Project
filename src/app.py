from flask import Flask, render_template, request, redirect, url_for, session, flash
import mysql.connector
from werkzeug.security import generate_password_hash, check_password_hash
import secrets
from datetime import datetime, timedelta
app = Flask(__name__)
app.secret_key = 'csai203_super_secret_key'
db_config = {
    'host': 'localhost',
    'user': 'root',
    'password': 'Root',
    'database': 'online_quiz_db'
}

app.config["DB_CONFIG"] = db_config

from controllers.quiz_controller import quiz_bp

from controllers.student_controller import student_bp

from models.quiz_model import QuizRepository
from controllers.profile_controller import profile_bp
from controllers.instructor_controller import instructor_bp


app.register_blueprint(quiz_bp)
app.register_blueprint(student_bp)
app.register_blueprint(profile_bp)
app.register_blueprint(instructor_bp)

def get_db_connection():
    return mysql.connector.connect(**db_config)
                                        # HOME PAGE
@app.route('/')
def home():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

# ------ LOGIN / SIGN UP PAGES (Hossam) ---------

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        full_name = request.form['full_name']
        email = request.form['email']
        password = request.form['password']
        role = request.form['role']
        hashed_pw = generate_password_hash(password)
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO USERS (full_name, email, password_hash, role) VALUES (%s, %s, %s, %s)",
                (full_name, email, hashed_pw, role)
            )
            conn.commit()
            cursor.close()
            conn.close()
            flash('Account created successfully! Please login.', 'success')
            return redirect(url_for('login'))
        except mysql.connector.IntegrityError:
            flash('Email already registered!', 'danger')
        except Exception as e:
            flash(f'Database error: {e}', 'danger')
    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM USERS WHERE email = %s", (email,))
        user = cursor.fetchone()
        cursor.close()
        conn.close()
        if user and check_password_hash(user['password_hash'], password):
            session['user_id'] = user['user_id']
            session['full_name'] = user['full_name']
            session['role'] = user['role']
            return redirect(url_for('dashboard'))
        else:
            flash('Invalid email or password!', 'danger')
    return render_template('login.html')


@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('dashboard.html', name=session['full_name'], role=session['role'])


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))
@app.route('/forgot-password', methods=['GET', 'POST'])
def forgot_password():
    if request.method == 'POST':
        email = request.form['email']
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT user_id FROM USERS WHERE email = %s", (email,))
        user = cursor.fetchone()
        if user:
            token = secrets.token_urlsafe(32)
            expires_at = datetime.now() + timedelta(minutes=30)
            cursor.execute(
                "INSERT INTO PASSWORD_RESET_TOKENS (user_id, token, expires_at) VALUES (%s, %s, %s)",
                (user['user_id'], token, expires_at)
            )
            conn.commit()
            reset_link = url_for('reset_password', token=token, _external=True)
            print(f"[DEBUG] Password Reset Link: {reset_link}")
            flash(f'Reset link generated (check terminal): {reset_link}', 'success')
        else:
            flash('If that email exists, a reset link has been sent.', 'success')
        cursor.close()
        conn.close()
        return redirect(url_for('login'))
    return render_template('forgot_password.html')
@app.route('/reset-password/<token>', methods=['GET', 'POST'])
def reset_password(token):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute(
        """SELECT * FROM PASSWORD_RESET_TOKENS
           WHERE token = %s AND used_at IS NULL AND expires_at > NOW()""",
        (token,)
    )
    record = cursor.fetchone()
    if not record:
        cursor.close()
        conn.close()
        flash('Invalid or expired reset link.', 'danger')
        return redirect(url_for('login'))
    if request.method == 'POST':
        new_password = request.form['password']
        hashed_pw = generate_password_hash(new_password)
        cursor.execute("UPDATE USERS SET password_hash = %s WHERE user_id = %s", (hashed_pw, record['user_id']))
        cursor.execute("UPDATE PASSWORD_RESET_TOKENS SET used_at = NOW() WHERE token_id = %s", (record['token_id'],))
        conn.commit()
        cursor.close()
        conn.close()
        flash('Password updated successfully! Please login.', 'success')
        return redirect(url_for('login'))
    cursor.close()
    conn.close()
    return render_template('reset_password.html', token=token)
@app.route('/instructor/quizzes/<int:quiz_id>/report')
def quiz_report(quiz_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    if session.get('role') != 'Instructor':
        flash('Access denied. Instructors only.', 'danger')
        return redirect(url_for('home'))
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM QUIZZES WHERE quiz_id = %s", (quiz_id,))
    quiz = cursor.fetchone()
    if not quiz:
        cursor.close()
        conn.close()
        flash('Quiz not found.', 'danger')
        return redirect(url_for('home'))
    cursor.execute("""
        SELECT
            COUNT(r.result_id) AS attempts_count,
            ROUND(AVG(r.total_score), 2) AS avg_score,
            MAX(r.total_score) AS max_score,
            MIN(r.total_score) AS min_score
        FROM ATTEMPTS a
        JOIN RESULTS r ON a.attempt_id = r.attempt_id
        WHERE a.quiz_id = %s
    """, (quiz_id,))
    stats = cursor.fetchone()
    cursor.execute("""
        SELECT u.full_name AS student_name, r.total_score, r.percentage, r.published_at
        FROM ATTEMPTS a
        JOIN USERS u ON a.student_id = u.user_id
        JOIN RESULTS r ON a.attempt_id = r.attempt_id
        WHERE a.quiz_id = %s
        ORDER BY r.total_score DESC
    """, (quiz_id,))
    results = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template('report.html', quiz=quiz, stats=stats, results=results)

# ---------- QUIZ PAGES (Ahmed) -----------

@app.route('/take-quiz/<int:quiz_id>')
def take_quiz(quiz_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    repo = QuizRepository()
    quiz = repo.get_quiz(quiz_id)
    if quiz is None:
        return "Quiz not found", 404
    questions = repo.get_questions(quiz_id)

    safe_questions = []

    for question in questions:
        safe_questions.append({
            "question" : question["prompt"],
            "type":question["question_type"],
             "points": question["points"],
        "options": [
            option for option in [
                question["option_a"],
                question["option_b"],
                question["option_c"],
                question["option_d"]
            ] if option is not None
        ]

        })
    
    return render_template('take_quiz.html',quiz=quiz,questions=safe_questions)

# --------- MAIN ------------
if __name__ == '__main__':
    app.run(debug=True)