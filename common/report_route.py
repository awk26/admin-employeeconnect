"""
common/report.py
─────────────────
Report Blueprint — serves the chat analytics dashboard page
and the JSON data endpoint that feeds it.

Routes registered:
  GET  /report       → renders report.html
  GET  /api/report   → returns chat_history rows as JSON
"""

from flask import Blueprint, render_template, jsonify
from .auth import login_required

# Import the data-fetching function from the top-level report.py
# (which connects to the external chat_history MySQL DB via database.py)
from common.report import get_report

report_bp = Blueprint("report", __name__)


def _serialize(row) -> dict:
    """Convert a DB row to a JSON-safe dict (handles datetime objects)."""
    items = row.items() if hasattr(row, "items") else vars(row).items()
    return {
        k: (v.isoformat() if hasattr(v, "isoformat") else v)
        for k, v in items
    }


@report_bp.route("/report")
@login_required
def report_page():
    return render_template("report.html")


@report_bp.route("/api/report")
@login_required
def report_data():
    """Return chat_history rows serialized as JSON for the frontend charts."""
    data = get_report()
    return jsonify([_serialize(r) for r in data])
