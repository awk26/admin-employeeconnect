"""
common/databases.py
────────────────────
Databases Blueprint — page view and full CRUD + live connection test
for the db_configs table.

Routes registered:
  GET   /databases               → page
  GET   /api/databases           → list all
  POST  /api/databases           → create
  PUT   /api/databases/<id>      → update
  DELETE /api/databases/<id>     → delete
  POST  /api/databases/<id>/test → test connection / run query
"""

from datetime import datetime

from flask import Blueprint, render_template, request, jsonify

from .db   import get_db
from .auth import login_required

databases_bp = Blueprint("databases", __name__)


# ── Page ──────────────────────────────────────────────────────────────────

@databases_bp.route("/databases")
@login_required
def databases_page():
    module = request.args.get("module", "")
    conn   = get_db()
    rows   = conn.execute(
        "SELECT * FROM db_configs"
        + (" WHERE module=?" if module else "")
        + " ORDER BY updated_at DESC",
        (module,) if module else (),
    ).fetchall()
    conn.close()
    return render_template("databases.html", rows=[dict(r) for r in rows], active_module=module)


# ── CRUD ──────────────────────────────────────────────────────────────────

@databases_bp.route("/api/databases", methods=["GET"])
@login_required
def db_list():
    conn = get_db()
    rows = conn.execute("SELECT * FROM db_configs ORDER BY updated_at DESC").fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@databases_bp.route("/api/databases", methods=["POST"])
@login_required
def db_create():
    d    = request.get_json()
    conn = get_db()
    conn.execute(
        """INSERT INTO db_configs
           (name, module, db_type, host, port, database_name,
            username, password, driver, tables_used, usage_notes, description)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            d["name"], d["module"], d["db_type"],
            d.get("host", ""),
            d.get("port") or None,
            d.get("database_name", ""),
            d.get("username", ""),
            d.get("password", ""),
            d.get("driver", ""),
            d.get("tables_used", ""),
            d.get("usage_notes", ""),
            d.get("description", ""),
        ),
    )
    conn.commit()
    rid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    row = conn.execute("SELECT * FROM db_configs WHERE id=?", (rid,)).fetchone()
    conn.close()
    return jsonify(dict(row)), 201


@databases_bp.route("/api/databases/<int:did>", methods=["PUT"])
@login_required
def db_update(did):
    d    = request.get_json()
    conn = get_db()
    conn.execute(
        """UPDATE db_configs SET
           name=?, module=?, db_type=?, host=?, port=?, database_name=?,
           username=?, password=?, driver=?, tables_used=?,
           usage_notes=?, description=?, is_active=?,
           updated_at=datetime('now')
           WHERE id=?""",
        (
            d["name"], d["module"], d["db_type"],
            d.get("host", ""),
            d.get("port") or None,
            d.get("database_name", ""),
            d.get("username", ""),
            d.get("password", ""),
            d.get("driver", ""),
            d.get("tables_used", ""),
            d.get("usage_notes", ""),
            d.get("description", ""),
            1 if d.get("is_active", True) else 0,
            did,
        ),
    )
    conn.commit()
    row = conn.execute("SELECT * FROM db_configs WHERE id=?", (did,)).fetchone()
    conn.close()
    return jsonify(dict(row))


@databases_bp.route("/api/databases/<int:did>", methods=["DELETE"])
@login_required
def db_delete(did):
    conn = get_db()
    conn.execute("DELETE FROM db_configs WHERE id=?", (did,))
    conn.commit()
    conn.close()
    return jsonify({"status": "deleted"})


# ── Connection test ───────────────────────────────────────────────────────

@databases_bp.route("/api/databases/<int:did>/test", methods=["POST"])
@login_required
def db_test(did):
    conn = get_db()
    row  = conn.execute("SELECT * FROM db_configs WHERE id=?", (did,)).fetchone()
    conn.close()

    if not row:
        return jsonify({"status": "error", "message": "Not found"}), 404

    d   = dict(row)
    dbt = d["db_type"]
    body = request.get_json(silent=True) or {}
    sql  = body.get("query", "").strip()
    t0   = datetime.utcnow()

    try:
        result = _run_query(dbt, d, sql)
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)})

    ms    = round((datetime.utcnow() - t0).total_seconds() * 1000, 1)
    safe  = lambda v: str(v) if not isinstance(v, (str, int, float, bool, type(None))) else v
    clean = [
        {k: safe(v) for k, v in (r.items() if isinstance(r, dict) else {str(r): r}.items())}
        for r in (result or [])
    ]
    return jsonify({
        "status":  "success",
        "message": "Connection successful",
        "latency_ms": ms,
        "rows":    len(clean),
        "result":  clean,
    })


def _run_query(dbt: str, d: dict, sql: str) -> list:
    """Dispatch to the correct DB driver and return rows as a list of dicts."""
    if dbt == "mssql":
        import pymssql
        cn  = pymssql.connect(
            server=d["host"], port=int(d["port"] or 1433),
            database=d["database_name"],
            user=d["username"], password=d["password"], timeout=10,
        )
        cur = cn.cursor(as_dict=True)
        cur.execute(sql or "SELECT 1 AS connected")
        result = cur.fetchmany(100)
        cn.close()
        return result

    elif dbt == "mysql":
        import pymysql
        cn  = pymysql.connect(
            host=d["host"], port=int(d["port"] or 3306),
            db=d["database_name"], user=d["username"],
            passwd=d["password"], connect_timeout=10,
            cursorclass=pymysql.cursors.DictCursor,
        )
        cur = cn.cursor()
        cur.execute(sql or "SELECT 1 AS connected")
        result = cur.fetchmany(100)
        cn.close()
        return result

    elif dbt == "postgresql":
        import psycopg2, psycopg2.extras
        cn  = psycopg2.connect(
            host=d["host"], port=int(d["port"] or 5432),
            dbname=d["database_name"], user=d["username"],
            password=d["password"], connect_timeout=10,
        )
        cur = cn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cur.execute(sql or "SELECT 1 AS connected")
        result = [dict(r) for r in cur.fetchmany(100)]
        cn.close()
        return result

    elif dbt == "sqlite":
        import sqlite3 as _sl
        cn = _sl.connect(d["database_name"])
        cn.row_factory = _sl.Row
        cur = cn.cursor()
        cur.execute(sql or "SELECT 1 AS connected")
        result = [dict(r) for r in cur.fetchmany(100)]
        cn.close()
        return result

    else:
        raise ValueError(f"Unsupported DB type: {dbt}")
