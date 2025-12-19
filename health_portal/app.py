from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user
from werkzeug.utils import secure_filename

try:
    # Package imports (recommended: `flask --app health_portal.app run`)
    from .config import Config, DOCS_DIR, INDEX_DIR
    from .extensions import csrf, db, login_manager
    from .forms import LoginForm, QueryForm, RegisterForm, UploadForm
    from .models import User
    from .rag import answer_question, build_or_load_vector_store
except ImportError:  # pragma: no cover
    # Script imports (works with `python health_portal/app.py`)
    from config import Config, DOCS_DIR, INDEX_DIR
    from extensions import csrf, db, login_manager
    from forms import LoginForm, QueryForm, RegisterForm, UploadForm
    from models import User
    from rag import answer_question, build_or_load_vector_store


def create_app() -> Flask:
    load_dotenv()

    app = Flask(__name__)
    app.config.from_object(Config)

    # Ensure folders exist
    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)
    INDEX_DIR.mkdir(parents=True, exist_ok=True)

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    with app.app_context():
        db.create_all()

    return app


@login_manager.user_loader
def load_user(user_id: str):
    return db.session.get(User, int(user_id))


app = create_app()


@app.get("/register")
def register_get():
    if current_user.is_authenticated:
        return redirect(url_for("index"))
    form = RegisterForm()
    return render_template("register.html", form=form)


@app.post("/register")
def register_post():
    if current_user.is_authenticated:
        return redirect(url_for("index"))
    form = RegisterForm()
    if not form.validate_on_submit():
        return render_template("register.html", form=form), 400

    existing = User.query.filter_by(email=form.email.data.lower()).first()
    if existing:
        flash("That email is already registered. Please sign in.", "warning")
        return redirect(url_for("login_get"))

    user = User(email=form.email.data.lower())
    user.set_password(form.password.data)
    db.session.add(user)
    db.session.commit()

    login_user(user)
    return redirect(url_for("index"))


@app.get("/login")
def login_get():
    if current_user.is_authenticated:
        return redirect(url_for("index"))
    form = LoginForm()
    return render_template("login.html", form=form)


@app.post("/login")
def login_post():
    if current_user.is_authenticated:
        return redirect(url_for("index"))

    form = LoginForm()
    if not form.validate_on_submit():
        return render_template("login.html", form=form), 400

    user = User.query.filter_by(email=form.email.data.lower()).first()
    if not user or not user.check_password(form.password.data):
        flash("Invalid email or password.", "danger")
        return render_template("login.html", form=form), 401

    login_user(user)
    return redirect(url_for("index"))


@app.post("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("login_get"))


@app.get("/")
@login_required
def index():
    form = QueryForm()
    form.top_k.data = int(request.args.get("top_k", app.config["RAG_TOP_K_DEFAULT"]))

    return render_template(
        "index.html",
        form=form,
        result=None,
        docs_dir=str(DOCS_DIR),
        index_dir=str(INDEX_DIR),
        openai_configured=bool(os.environ.get("OPENAI_API_KEY")),
    )


@app.post("/")
@login_required
def ask():
    form = QueryForm()
    if not form.validate_on_submit():
        return render_template(
            "index.html",
            form=form,
            result=None,
            docs_dir=str(DOCS_DIR),
            index_dir=str(INDEX_DIR),
            openai_configured=bool(os.environ.get("OPENAI_API_KEY")),
        ), 400

    try:
        result = answer_question(
            question=form.question.data,
            docs_dir=DOCS_DIR,
            index_dir=INDEX_DIR,
            top_k=int(form.top_k.data),
            chunk_size=app.config["RAG_CHUNK_SIZE"],
            chunk_overlap=app.config["RAG_CHUNK_OVERLAP"],
            model_name=app.config["OPENAI_MODEL"],
        )
    except FileNotFoundError:
        flash("No documents found. Upload PDFs/TXTs first, then rebuild the index.", "warning")
        return redirect(url_for("documents"))
    except Exception as e:  # noqa: BLE001
        flash(f"Query failed: {e}", "danger")
        return redirect(url_for("index"))

    return render_template(
        "index.html",
        form=form,
        result=result,
        docs_dir=str(DOCS_DIR),
        index_dir=str(INDEX_DIR),
        openai_configured=bool(os.environ.get("OPENAI_API_KEY")),
    )


@app.get("/documents")
@login_required
def documents():
    form = UploadForm()
    return render_template(
        "documents.html",
        form=form,
        docs=sorted([p.name for p in DOCS_DIR.iterdir() if p.is_file()]),
        docs_dir=str(DOCS_DIR),
        index_dir=str(INDEX_DIR),
    )


@app.post("/documents")
@login_required
def documents_upload():
    form = UploadForm()
    if not form.validate_on_submit():
        return render_template(
            "documents.html",
            form=form,
            docs=sorted([p.name for p in DOCS_DIR.iterdir() if p.is_file()]),
            docs_dir=str(DOCS_DIR),
            index_dir=str(INDEX_DIR),
        ), 400

    uploaded = request.files.getlist("files")
    saved = 0
    for f in uploaded:
        if not f or not f.filename:
            continue
        filename = secure_filename(f.filename)
        ext = Path(filename).suffix.lower()
        if ext not in {".pdf", ".txt"}:
            continue
        dest = DOCS_DIR / filename
        f.save(dest)
        saved += 1

    if saved:
        flash(f"Uploaded {saved} file(s).", "success")
    else:
        flash("No valid files uploaded.", "warning")

    return redirect(url_for("documents"))


@app.post("/reindex")
@login_required
def reindex():
    try:
        _, timings = build_or_load_vector_store(
            docs_dir=DOCS_DIR,
            index_dir=INDEX_DIR,
            chunk_size=app.config["RAG_CHUNK_SIZE"],
            chunk_overlap=app.config["RAG_CHUNK_OVERLAP"],
            force_rebuild=True,
        )
        flash(
            "Rebuilt vector index. "
            + ", ".join([f"{k}={v}ms" for k, v in timings.items()]),
            "success",
        )
    except FileNotFoundError:
        flash("No documents found. Upload PDFs/TXTs first.", "warning")
    except Exception as e:  # noqa: BLE001
        flash(f"Index rebuild failed: {e}", "danger")

    return redirect(url_for("documents"))


@app.get("/health")
def health():
    return {"status": "ok"}, 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=True)
