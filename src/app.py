from flask import Flask, render_template, request, redirect, url_for, session, flash
import mysql.connector
from werkzeug.security import generate_password_hash, check_password_hash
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
from models.quiz_model import QuizRepository

app.register_blueprint(quiz_bp)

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

# ---------- QUIZ PAGES (Ahmed) -----------

@app.route('/take-quiz/<int:quiz_id>')
def take_quiz(quiz_id):
    # if 'user_id' not in session:
    #     return redirect(url_for('login'))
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