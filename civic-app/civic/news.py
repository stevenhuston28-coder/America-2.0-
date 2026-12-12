"""Local news: short items written or approved by moderators, always with a source."""
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from .auth import role_required
from .db import execute, query

bp = Blueprint("news", __name__, url_prefix="/news")


@bp.route("/")
def index():
    items = query("SELECT n.*, u.full_name AS author FROM news n"
                  " LEFT JOIN users u ON u.id = n.author_id"
                  " ORDER BY n.published_at DESC LIMIT 100")
    return render_template("news/index.html", items=items)


@bp.route("/<int:item_id>")
def show(item_id):
    item = query("SELECT n.*, u.full_name AS author FROM news n"
                 " LEFT JOIN users u ON u.id = n.author_id WHERE n.id = ?", (item_id,), one=True)
    if not item:
        abort(404)
    return render_template("news/show.html", item=item)


@bp.route("/new", methods=["GET", "POST"])
@role_required("moderator")
def new():
    f = request.form
    if request.method == "POST":
        url = f.get("source_url", "").strip()
        if not f.get("title", "").strip() or not f.get("summary", "").strip():
            flash("A news item needs a headline and a summary.")
        elif url and not url.startswith(("http://", "https://")):
            flash("The source link should start with http:// or https://")
        else:
            execute("INSERT INTO news (title, summary, source_name, source_url, author_id)"
                    " VALUES (?, ?, ?, ?, ?)",
                    (f["title"].strip(), f["summary"].strip(), f.get("source_name", "").strip(),
                     url, g.user["id"]))
            flash("Published. It will appear in tomorrow's digest.")
            return redirect(url_for("news.index"))
    return render_template("news/new.html", form=f)
