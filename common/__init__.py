# common package — exposes all blueprints for easy import in app.py
from .db          import get_db, init_db
from .auth        import auth_bp, login_required
from .dashboard   import dashboard_bp
from .apis        import apis_bp
from .databases   import databases_bp
from .report_route import report_bp
from .pdf_module  import pdf_bp

__all__ = [
    "get_db", "init_db",
    "auth_bp", "login_required",
    "dashboard_bp",
    "apis_bp",
    "databases_bp",
    "report_bp",
    "pdf_bp",
]
