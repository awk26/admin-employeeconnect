"""
common/pdf_module.py
─────────────────────
PDF Documents Blueprint — upload PDFs to the All_files directory,
create / delete ChromaDB embeddings, and list all indexed files.

Routes registered:
  GET   /pdf-documents                   → page (file list)
  GET   /api/pdf-documents/list          → JSON list of files + index status
  POST  /api/pdf-documents/upload        → upload file(s) to All_files dir
  POST  /api/pdf-documents/index         → create embeddings for a file
  POST  /api/pdf-documents/index-all     → index all un-indexed files in folder
  DELETE /api/pdf-documents/<filename>   → delete file + its embeddings
"""

import os
import sys
from pathlib import Path

from flask import Blueprint, render_template, request, jsonify
from werkzeug.utils import secure_filename

from .auth import login_required

# ── Config ────────────────────────────────────────────────────────────────

# Directory where PDFs live (same folder the JIA chatbot watches)
ALL_FILES_DIR = Path(r"D:\Profile Data\Avdesh Kumar\Desktop\JIA_Chatbot_New\JIA-Chatbot\All_files")

# ChromaDB path used by pdf_processer.py
CHROMA_DB_PATH = str(Path(r"D:\Profile Data\Avdesh Kumar\Desktop\JIA_Chatbot_New\JIA-Chatbot\chroma_db_new_3"))

# Path to the JIA-Chatbot project so we can import pdf_processer
JIA_PROJECT_PATH = str(Path(r"D:\Profile Data\Avdesh Kumar\Desktop\JIA_Chatbot_New\JIA-Chatbot"))

ALLOWED_EXTENSIONS = {"pdf"}

pdf_bp = Blueprint("pdf_documents", __name__)

# Singleton — created once on first request, reused thereafter
_processor = None


# ── Helpers ───────────────────────────────────────────────────────────────

def allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def get_processor():
    """
    Lazy-import PDFProcessor from the JIA project and cache it as a
    module-level singleton.  ChromaDB + Gemini are initialised only
    once — on the very first request — and reused for every subsequent
    call, avoiding the per-request startup delay.
    """
    global _processor
    if _processor is None:
        if JIA_PROJECT_PATH not in sys.path:
            sys.path.insert(0, JIA_PROJECT_PATH)
        from pdf_processer import PDFProcessor  # noqa: PLC0415
        _processor = PDFProcessor(
            pdf_folder_path=str(ALL_FILES_DIR),
            chroma_db_path=CHROMA_DB_PATH,
        )
    return _processor


def get_file_list():
    """
    Return list of dicts describing every PDF in ALL_FILES_DIR,
    including whether it's already indexed in ChromaDB.
    """
    ALL_FILES_DIR.mkdir(parents=True, exist_ok=True)
    processor = get_processor()

    files = []
    for f in sorted(ALL_FILES_DIR.glob("*.pdf")):
        stat = f.stat()
        indexed = processor.is_pdf_already_indexed(f.name)
        files.append({
            "filename": f.name,
            "size_kb": round(stat.st_size / 1024, 1),
            "indexed": indexed,
        })
    print("222222222222222222222222",len(files))    
    return files


# ── Page ──────────────────────────────────────────────────────────────────

@pdf_bp.route("/pdf-documents")
@login_required
def pdf_documents_page():
    return render_template("pdf_documents.html")


# ── API — list ────────────────────────────────────────────────────────────

@pdf_bp.route("/api/pdf-documents/list", methods=["GET"])
@login_required
def pdf_list():
    try:
        files = get_file_list()
        total = len(files)
        indexed = sum(1 for f in files if f["indexed"])
        return jsonify({
            "files": files,
            "total": total,
            "indexed": indexed,
            "unindexed": total - indexed,
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── API — upload ──────────────────────────────────────────────────────────

@pdf_bp.route("/api/pdf-documents/upload", methods=["POST"])
@login_required
def pdf_upload():
    if "files" not in request.files:
        return jsonify({"error": "No files part in request"}), 400

    uploaded_files = request.files.getlist("files")
    if not uploaded_files or all(f.filename == "" for f in uploaded_files):
        return jsonify({"error": "No files selected"}), 400

    ALL_FILES_DIR.mkdir(parents=True, exist_ok=True)

    saved, skipped, errors = [], [], []

    for file in uploaded_files:
        if file.filename == "":
            continue
        if not allowed_file(file.filename):
            errors.append(f"{file.filename}: only PDF files are allowed")
            continue

        filename = secure_filename(file.filename)
        dest = ALL_FILES_DIR / filename

        if dest.exists():
            skipped.append(filename)
            continue

        try:
            file.save(str(dest))
            saved.append(filename)
        except Exception as e:
            errors.append(f"{filename}: {e}")

    return jsonify({
        "saved": saved,
        "skipped": skipped,
        "errors": errors,
        "message": f"{len(saved)} file(s) uploaded successfully."
    }), 200


# ── API — index specific file ─────────────────────────────────────────────

@pdf_bp.route("/api/pdf-documents/index", methods=["POST"])
@login_required
def pdf_index():
    data = request.get_json(silent=True) or {}
    filename = data.get("filename", "").strip()

    if not filename:
        return jsonify({"error": "filename is required"}), 400

    pdf_path = ALL_FILES_DIR / filename
    if not pdf_path.exists():
        return jsonify({"error": f"File not found: {filename}"}), 404

    try:
        processor = get_processor()
        result = processor.index_specific_files([filename])
        return jsonify(result)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── API — index ALL un-indexed files ──────────────────────────────────────

@pdf_bp.route("/api/pdf-documents/index-all", methods=["POST"])
@login_required
def pdf_index_all():
    try:
        processor = get_processor()
        result = processor.index_pdfs()
        return jsonify(result)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── API — delete file + embeddings ───────────────────────────────────────

@pdf_bp.route("/api/pdf-documents/<path:filename>", methods=["DELETE"])
@login_required
def pdf_delete(filename):
    filename = secure_filename(filename)
    pdf_path = ALL_FILES_DIR / filename

    errors = []

    # 1. Delete embeddings from ChromaDB
    try:
        processor = get_processor()
        processor.delete_file(filename)
    except Exception as e:
        errors.append(f"ChromaDB deletion error: {e}")

    # 2. Delete file from disk
    if pdf_path.exists():
        try:
            pdf_path.unlink()
        except Exception as e:
            errors.append(f"File deletion error: {e}")
    else:
        errors.append("File not found on disk (embeddings may have been cleared).")

    if errors:
        return jsonify({"status": "partial", "errors": errors}), 207

    return jsonify({"status": "deleted", "filename": filename})
