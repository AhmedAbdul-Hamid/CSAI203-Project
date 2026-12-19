"""FR-05: Profile Management routes."""

from functools import wraps

import mysql.connector
from flask import (
    Blueprint, abort, flash, redirect, render_template,
    request, session, url_for, current_app
)

profile_bp = Blueprint("profile", __name__)


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def get_connection():
    return mysql.connector.connect(**current_app.config["DB_CONFIG"])


@profile_bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    user_id = session["user_id"]
    conn = get_connection()

    try:
        cursor = conn.cursor(dictionary=True)

        if request.method == "POST":
            full_name = request.form.get("full_name", "").strip()
            email = request.form.get("email", "").strip().lower()

            if not full_name:
                flash("Full name is required.", "danger")
            elif len(full_name) > 100:
                flash("Full name must be 100 characters or fewer.", "danger")
            elif not email or "@" not in email or " " in email:
                flash("Please enter a valid email address.", "danger")
            elif len(email) > 100:
                flash("Email must be 100 characters or fewer.", "danger")
            else:
                cursor.execute(
                    "SELECT user_id FROM USERS WHERE email = %s AND user_id <> %s",
                    (email, user_id)
                )
                existing_user = cursor.fetchone()

                if existing_user:
                    flash("That email address is already used by another account.", "danger")
                else:
                    cursor.execute(
                        "UPDATE USERS SET full_name = %s, email = %s WHERE user_id = %s",
                        (full_name, email, user_id)
                    )
                    conn.commit()

                    # Keep the navbar/dashboard name in sync with the database.
                    session["full_name"] = full_name
                    flash("Your profile was updated successfully.", "success")
                    return redirect(url_for("profile.profile"))

        cursor.execute(
            """
            SELECT user_id, full_name, email, role, created_at
            FROM USERS
            WHERE user_id = %s
            """,
            (user_id,)
        )
        user = cursor.fetchone()

        if user is None:
            session.clear()
            flash("Your account could not be found. Please log in again.", "danger")
            return redirect(url_for("login"))

        return render_template("profile.html", user=user)

    except mysql.connector.Error:
        conn.rollback()
        flash("A database error occurred while saving your profile.", "danger")
        return redirect(url_for("dashboard"))
    finally:
        conn.close()
