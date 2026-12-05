-- Tables for FR-06 (Create Quiz), FR-07 (Quiz Time Configuration), FR-09 (Add Questions)
-- Run this once on the online_quiz_db database.
-- NOTE: the USERS table already exists (created by the login/register feature).

USE online_quiz_db;

CREATE TABLE IF NOT EXISTS QUIZZES (
    quiz_id          INT AUTO_INCREMENT PRIMARY KEY,
    instructor_id    INT NOT NULL,
    title            VARCHAR(150) NOT NULL,
    instructions     TEXT,
    duration_minutes INT NOT NULL,
    start_time       DATETIME NOT NULL,
    end_time         DATETIME NOT NULL,
    status           VARCHAR(20) NOT NULL DEFAULT 'draft',
    attempt_limit    INT NOT NULL DEFAULT 1,
    FOREIGN KEY (instructor_id) REFERENCES USERS(user_id)
);

CREATE TABLE IF NOT EXISTS QUESTIONS (
    question_id    INT AUTO_INCREMENT PRIMARY KEY,
    quiz_id        INT NOT NULL,
    prompt         TEXT NOT NULL,
    question_type  VARCHAR(20) NOT NULL,      -- 'mcq' or 'true_false'
    option_a       VARCHAR(255),
    option_b       VARCHAR(255),
    option_c       VARCHAR(255),
    option_d       VARCHAR(255),
    correct_answer CHAR(1) NOT NULL,          -- 'A', 'B', 'C' or 'D'
    points         INT NOT NULL DEFAULT 1,
    FOREIGN KEY (quiz_id) REFERENCES QUIZZES(quiz_id) ON DELETE CASCADE
);
