"""
common/apis.py
──────────────
APIs Blueprint — page view and full CRUD + test for api_configs table.

Routes registered:
  GET   /apis                    → page
  GET   /api/apis                → list all
  POST  /api/apis                → create
  PUT   /api/apis/<id>           → update
  DELETE /api/apis/<id>          → delete
  POST  /api/apis/<id>/test      → live-test the endpoint
"""

import json
import base64
from datetime import datetime

import requests as http_requests
from flask import Blueprint, render_template, request, jsonify

from .db   import get_db
from .auth import login_required

apis_bp = Blueprint("apis", __name__)


# ── Page ──────────────────────────────────────────────────────────────────

@apis_bp.route("/apis")
@login_required
def apis_page():
    module = request.args.get("module", "")
    conn   = get_db()
    query  = "SELECT * FROM api_configs"
    rows   = conn.execute(
        query + (" WHERE module=?" if module else "") + " ORDER BY updated_at DESC",
        (module,) if module else ()
    ).fetchall()
    conn.close()
    return render_template("apis.html", rows=[dict(r) for r in rows], active_module=module)


# ── CRUD ──────────────────────────────────────────────────────────────────

@apis_bp.route("/api/apis", methods=["GET"])
@login_required
def api_list():
    conn = get_db()
    rows = conn.execute("SELECT * FROM api_configs ORDER BY updated_at DESC").fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@apis_bp.route("/api/apis", methods=["POST"])
@login_required
def api_create():
    d    = request.get_json()
    conn = get_db()
    conn.execute(
        """INSERT INTO api_configs
           (name, module, endpoint, method, auth_type, auth_value,
            auth_username, auth_password, extra_headers, description)
           VALUES (?,?,?,?,?,?,?,?,?,?)""",
        (
            d["name"], d["module"], d["endpoint"],
            d.get("method", "GET"),
            d.get("auth_type", "none"),
            d.get("auth_value", ""),
            d.get("auth_username", ""),
            d.get("auth_password", ""),
            json.dumps(d.get("extra_headers", {})),
            d.get("description", ""),
        ),
    )
    conn.commit()
    rid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    row = conn.execute("SELECT * FROM api_configs WHERE id=?", (rid,)).fetchone()
    conn.close()
    return jsonify(dict(row)), 201


@apis_bp.route("/api/apis/<int:aid>", methods=["PUT"])
@login_required
def api_update(aid):
    d    = request.get_json()
    conn = get_db()
    conn.execute(
        """UPDATE api_configs SET
           name=?, module=?, endpoint=?, method=?, auth_type=?, auth_value=?,
           auth_username=?, auth_password=?,
           extra_headers=?, description=?, is_active=?,
           updated_at=datetime('now')
           WHERE id=?""",
        (
            d["name"], d["module"], d["endpoint"],
            d.get("method", "GET"),
            d.get("auth_type", "none"),
            d.get("auth_value", ""),
            d.get("auth_username", ""),
            d.get("auth_password", ""),
            json.dumps(d.get("extra_headers", {})),
            d.get("description", ""),
            1 if d.get("is_active", True) else 0,
            aid,
        ),
    )
    conn.commit()
    row = conn.execute("SELECT * FROM api_configs WHERE id=?", (aid,)).fetchone()
    conn.close()
    return jsonify(dict(row))


@apis_bp.route("/api/apis/<int:aid>", methods=["DELETE"])
@login_required
def api_delete(aid):
    conn = get_db()
    conn.execute("DELETE FROM api_configs WHERE id=?", (aid,))
    conn.commit()
    conn.close()
    return jsonify({"status": "deleted"})


# ── Test ──────────────────────────────────────────────────────────────────

@apis_bp.route("/api/apis/<int:aid>/test", methods=["POST"])
@login_required
def api_test(aid):
    conn = get_db()
    row  = conn.execute("SELECT * FROM api_configs WHERE id=?", (aid,)).fetchone()
    conn.close()

    if not row:
        return jsonify({"status": "error", "message": "Not found"}), 404

    d       = dict(row)
    headers = json.loads(d.get("extra_headers") or "{}")
    headers["Content-Type"] = "application/json"

    auth_user = ""
    auth_pass = ""
    at        = d.get("auth_type", "none")
    av        = d.get("auth_value", "")

    if at == "bearer":
        headers["Authorization"] = f"Bearer {av}"
    elif at == "api_key":
        headers["x-api-key"] = av
    elif at == "basic":
        auth_user = d.get("auth_username", "")
        auth_pass = d.get("auth_password", "")
        creds     = f"{auth_user}:{auth_pass}"
        headers["Authorization"] = (
            "Basic " + base64.b64encode(creds.encode()).decode()
        )

    payload = request.get_json(silent=True) or {}
    # Remove internal _method key forwarded from the frontend
    payload.pop("_method", None)

    method = d.get("method", "GET").upper()

    try:
        t0 = datetime.utcnow()
        if method == "GET":
            r = http_requests.get(
                d["endpoint"],
                headers=headers,
                params=payload or None,
                auth=(auth_user, auth_pass) if auth_user and auth_pass else None,
                timeout=(30, 120),
            )
        else:
            r = http_requests.request(
                method,
                d["endpoint"],
                headers=headers,
                json=payload,
                auth=(auth_user, auth_pass) if auth_user and auth_pass else None,
                timeout=15,
            )

        ms = round((datetime.utcnow() - t0).total_seconds() * 1000, 1)
        try:
            rb = r.json()
        except Exception:
            rb = r.text

        return jsonify({
            "status":       "success",
            "status_code":  r.status_code,
            "latency_ms":   ms,
            "response":     rb,
            "resp_headers": dict(r.headers),
        })

    except http_requests.Timeout:
        return jsonify({"status": "error", "message": "Timed out"})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)})
