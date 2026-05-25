"""
JIA Chatbot — Admin Configuration Panel
========================================
Run:
    pip install -r requirements.txt
    python app.py

Open: http://localhost:5050
Default login: admin / admin123  (override via .env)

Structure
─────────
app.py                  ← this file: create Flask app, register blueprints
common/
  __init__.py           ← re-exports everything for clean imports
  db.py                 ← SQLite helpers: get_db(), init_db()
  auth.py               ← /login, /logout + login_required decorator
  dashboard.py          ← / (overview page)
  apis.py               ← /apis page + /api/apis CRUD + test
  databases.py          ← /databases page + /api/databases CRUD + test
  report.py             ← /report page + /api/report data endpoint
"""

import os
from flask import Flask
from dotenv import load_dotenv

# ── Common modules ────────────────────────────────────────────────────────
from common import (
    init_db,
    auth_bp,
    dashboard_bp,
    apis_bp,
    databases_bp,
    report_bp,
    pdf_bp,
)

load_dotenv()

# ── App factory ───────────────────────────────────────────────────────────
app = Flask(__name__)
app.secret_key = os.getenv("ADMIN_SECRET_KEY", "jia-admin-secret-change-me")

# ── Register Blueprints ───────────────────────────────────────────────────
app.register_blueprint(auth_bp)
app.register_blueprint(dashboard_bp)
app.register_blueprint(apis_bp)
app.register_blueprint(databases_bp)
app.register_blueprint(report_bp)
app.register_blueprint(pdf_bp)

# ── Database initialisation ───────────────────────────────────────────────
init_db()

# ── Entry point ───────────────────────────────────────────────────────────
if __name__ == "__main__":
    port = int(os.getenv("ADMIN_PORT", 5050))
    admin_user = os.getenv("ADMIN_USERNAME", "admin")
    admin_pass = os.getenv("ADMIN_PASSWORD", "admin123")
    print(f"\n  JIA Admin Panel → http://localhost:{port}")
    print(f"  Login: {admin_user} / {admin_pass}\n")
    app.run(debug=True, port=port)