"""
common/auth.py
──────────────
Authentication Blueprint — handles /login and /logout.
Also exports the login_required decorator used by every other module.
"""

import os
from functools import wraps
from flask import (Blueprint, render_template, request,
                   session, redirect, url_for, flash)
from dotenv import load_dotenv

load_dotenv()

ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin123")

auth_bp = Blueprint("auth", __name__)


# ── Decorator ─────────────────────────────────────────────────────────────

def login_required(f):
    """Redirect to /login when the session is not authenticated."""
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("logged_in"):
            return redirect(url_for("auth.login"))
        return f(*args, **kwargs)
    return decorated


# ── Routes ────────────────────────────────────────────────────────────────

@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        if (request.form.get("username") == ADMIN_USERNAME and
                request.form.get("password") == ADMIN_PASSWORD):
            session["logged_in"] = True
            session["admin_user"] = request.form.get("username")
            return redirect(url_for("dashboard.dashboard"))
        flash("Invalid credentials", "error")
    return render_template("login.html")


@auth_bp.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("auth.login"))
