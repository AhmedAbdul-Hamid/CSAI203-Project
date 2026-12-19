-- FR-05 / FR-16 support migration.
-- USERS already contains full_name, email, role and created_at.
-- Run this only if ATTEMPTS and RESULTS do not already exist in your database.
-- If your team has already created these tables, do not replace their schema.

USE online_quiz_db;

CREATE TABLE IF NOT EXISTS ATTEMPTS (
    attempt_id INT AUTO_INCREMENT PRIMARY KEY,
    quiz_id INT NOT NULL,
    student_id INT NOT NULL,
    started_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    submitted_at DATETIME NULL,
    CONSTRAINT fk_attempts_quiz
        FOREIGN KEY (quiz_id) REFERENCES QUIZZES(quiz_id) ON DELETE CASCADE,
    CONSTRAINT fk_attempts_student
        FOREIGN KEY (student_id) REFERENCES USERS(user_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS RESULTS (
    result_id INT AUTO_INCREMENT PRIMARY KEY,
    attempt_id INT NOT NULL UNIQUE,
    total_score DECIMAL(8,2) NOT NULL DEFAULT 0,
    percentage DECIMAL(5,2) NOT NULL DEFAULT 0,
    published_at DATETIME NULL,
    CONSTRAINT fk_results_attempt
        FOREIGN KEY (attempt_id) REFERENCES ATTEMPTS(attempt_id) ON DELETE CASCADE
);

-- Helpful for dashboard counts. These indexes are safe to add once.
CREATE INDEX idx_attempts_quiz ON ATTEMPTS(quiz_id);
CREATE INDEX idx_attempts_student ON ATTEMPTS(student_id);
