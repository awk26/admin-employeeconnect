"""
common/dashboard.py
────────────────────
Dashboard Blueprint — renders the overview page at /.
"""

from flask import Blueprint, render_template
from .db   import get_db
from .auth import login_required

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.route("/")
@login_required
def dashboard():
    conn = get_db()

    api_total  = conn.execute("SELECT COUNT(*) FROM api_configs").fetchone()[0]
    api_active = conn.execute("SELECT COUNT(*) FROM api_configs WHERE is_active=1").fetchone()[0]
    db_total   = conn.execute("SELECT COUNT(*) FROM db_configs").fetchone()[0]
    db_active  = conn.execute("SELECT COUNT(*) FROM db_configs  WHERE is_active=1").fetchone()[0]

    recent_apis = conn.execute(
        "SELECT * FROM api_configs ORDER BY updated_at DESC LIMIT 6"
    ).fetchall()
    recent_dbs = conn.execute(
        "SELECT * FROM db_configs  ORDER BY updated_at DESC LIMIT 6"
    ).fetchall()

    mod_api = conn.execute(
        "SELECT module, COUNT(*) as cnt FROM api_configs GROUP BY module"
    ).fetchall()
    mod_db = conn.execute(
        "SELECT module, COUNT(*) as cnt FROM db_configs  GROUP BY module"
    ).fetchall()

    conn.close()

    return render_template(
        "dashboard.html",
        api_total=api_total,  api_active=api_active,
        db_total=db_total,    db_active=db_active,
        recent_apis=recent_apis,
        recent_dbs=recent_dbs,
        mod_api=[dict(r) for r in mod_api],
        mod_db=[dict(r) for r in mod_db],
    )
