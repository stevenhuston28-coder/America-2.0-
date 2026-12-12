"""Fargo civic stack: forum, news, housing project comments and a permit clock."""
import os
import secrets
from datetime import date, datetime
from pathlib import Path

from flask import Flask, abort, g, request, session
from markupsafe import Markup, escape

from . import db


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    instance = Path(app.instance_path)
    instance.mkdir(parents=True, exist_ok=True)

    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY") or _local_secret(instance),
        DATABASE=os.environ.get("DATABASE_PATH", str(instance / "civic.sqlite3")),
        SITE_NAME=os.environ.get("SITE_NAME", "Fargo Commons"),
        CITY_NAME=os.environ.get("CITY_NAME", "Fargo"),
        PERMIT_TARGET_DAYS=int(os.environ.get("PERMIT_TARGET_DAYS", "60")),
        COMMENT_WINDOW_DAYS=21,
        REPORT_TARGET_DAYS=int(os.environ.get("REPORT_TARGET_DAYS", "14")),
        QUESTION_TARGET_DAYS=int(os.environ.get("QUESTION_TARGET_DAYS", "10")),
        # Email for the daily digest. Leave SMTP_HOST empty to print digests
        # to the screen instead of sending them.
        SMTP_HOST=os.environ.get("SMTP_HOST", ""),
        SMTP_PORT=int(os.environ.get("SMTP_PORT", "587")),
        SMTP_USER=os.environ.get("SMTP_USER", ""),
        SMTP_PASSWORD=os.environ.get("SMTP_PASSWORD", ""),
        # A long random password that lets an outside scheduler trigger the
        # daily digest by calling POST /digest/send. Empty turns that off.
        DIGEST_TOKEN=os.environ.get("DIGEST_TOKEN", ""),
        MAIL_FROM=os.environ.get("MAIL_FROM", "digest@example.org"),
        SITE_URL=os.environ.get("SITE_URL", "http://localhost:5000"),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE", "") == "1",
    )
    if test_config:
        app.config.update(test_config)

    app.teardown_appcontext(db.close_db)

    with app.app_context():
        db.init_db()

    from . import auth, forum, news, projects, permits, digest, moderation, pilot, community, ask, directory, scorecard, cli

    app.register_blueprint(auth.bp)
    app.register_blueprint(forum.bp)
    app.register_blueprint(news.bp)
    app.register_blueprint(projects.bp)
    app.register_blueprint(permits.bp)
    app.register_blueprint(digest.bp)
    app.register_blueprint(moderation.bp)
    app.register_blueprint(pilot.bp)
    app.register_blueprint(community.bp)
    app.register_blueprint(ask.bp)
    app.register_blueprint(directory.bp)
    app.register_blueprint(scorecard.bp)
    cli.register(app)

    app.before_request(auth.load_user)
    app.before_request(_check_csrf)

    @app.context_processor
    def inject_globals():
        unread = 0
        if g.get("user") is not None and g.user["status"] == "verified":
            unread = db.query("SELECT COUNT(*) n FROM messages WHERE recipient_id = ?"
                              " AND status = 'approved' AND read_at IS NULL",
                              (g.user["id"],), one=True)["n"]
        return {
            "csrf_token": _csrf_token,
            "site_name": app.config["SITE_NAME"],
            "city_name": app.config["CITY_NAME"],
            "me": g.get("user"),
            "today": date.today(),
            "unread": unread,
        }

    app.add_template_filter(_nice_date, "nice_date")
    app.add_template_filter(_paragraphs, "paragraphs")

    @app.route("/")
    def home():
        from flask import render_template
        from .digest import build_digest
        return render_template("home.html", d=build_digest(g.get("user")))

    @app.route("/about")
    def about():
        from flask import render_template
        return render_template("about.html")

    @app.route("/privacy")
    def privacy():
        from flask import render_template
        return render_template("privacy.html")

    @app.errorhandler(403)
    def forbidden(_e):
        from flask import render_template
        return render_template("error.html", title="Not allowed",
                               message="You don't have access to that page."), 403

    @app.errorhandler(404)
    def not_found(_e):
        from flask import render_template
        return render_template("error.html", title="Not found",
                               message="We couldn't find that page."), 404

    return app


def _local_secret(instance: Path) -> str:
    """Make a random secret once and keep it in the instance folder."""
    path = instance / "secret_key.txt"
    if not path.exists():
        path.write_text(secrets.token_hex(32))
    return path.read_text().strip()


def _csrf_token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return session["csrf"]


def _check_csrf():
    """Reject form posts that didn't come from one of our own pages."""
    if request.method == "POST":
        from flask import current_app
        if current_app.config.get("TESTING") and current_app.config.get("SKIP_CSRF"):
            return
        if request.path == "/digest/send":
            return  # protected by DIGEST_TOKEN instead
        sent = request.form.get("csrf_token", "")
        if not sent or sent != session.get("csrf"):
            abort(400, "This form expired. Go back, reload the page and try again.")


def _nice_date(value):
    if not value:
        return ""
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value)
        except ValueError:
            return value
    return f"{value:%B} {value.day}, {value.year}"


def _paragraphs(text):
    """Turn plain text into safe paragraphs. Never trusts user HTML."""
    parts = [p.strip() for p in (text or "").split("\n\n") if p.strip()]
    return Markup("".join(
        "<p>" + str(escape(p)).replace("\n", Markup("<br>")) + "</p>" for p in parts
    ))
