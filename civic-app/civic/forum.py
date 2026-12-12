"""Neighbor forum. Real names, newest first, no likes, no ranking.

Every post and reply waits in the moderation queue until a human approves it.
"""
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from .auth import can_moderate, has_role, verified_required
from . import grace
from .db import execute, query

bp = Blueprint("forum", __name__, url_prefix="/forum")

POST_SQL = """
SELECT p.*, u.full_name, u.neighborhood
FROM posts p JOIN users u ON u.id = p.user_id
"""


@bp.route("/")
@verified_required
def index():
    hood = request.args.get("neighborhood", "").strip()
    sql = POST_SQL + " WHERE p.parent_id IS NULL AND p.status = 'approved'"
    args = []
    if hood:
        sql += " AND u.neighborhood = ?"
        args.append(hood)
    sql += " ORDER BY p.created_at DESC LIMIT 100"
    posts = query(sql, args)
    counts = {r["parent_id"]: r["n"] for r in query(
        "SELECT parent_id, COUNT(*) n FROM posts WHERE status='approved'"
        " AND parent_id IS NOT NULL GROUP BY parent_id")}
    hoods = [r["neighborhood"] for r in query(
        "SELECT DISTINCT neighborhood FROM users WHERE neighborhood != ''"
        " AND status='verified' ORDER BY neighborhood")]
    mine = query("SELECT * FROM posts WHERE user_id = ? AND status = 'pending'"
                 " ORDER BY created_at DESC", (g.user["id"],))
    return render_template("forum/index.html", posts=posts, counts=counts,
                           hoods=hoods, hood=hood, mine=mine)


@bp.route("/<int:post_id>")
@verified_required
def show(post_id):
    return show_with(post_id)


def show_with(post_id, draft="", notes=None):
    post = query(POST_SQL + " WHERE p.id = ? AND p.parent_id IS NULL", (post_id,), one=True)
    if not post:
        abort(404)
    if post["status"] != "approved" and post["user_id"] != g.user["id"] and not can_moderate(g.user):
        abort(404)
    replies = query(POST_SQL + " WHERE p.parent_id = ? AND (p.status = 'approved'"
                    " OR p.user_id = ?) ORDER BY p.created_at", (post_id, g.user["id"]))
    return render_template("forum/show.html", post=post, replies=replies, draft=draft,
                           notes=notes or [])


@bp.route("/new", methods=["GET", "POST"])
@verified_required
def new():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        body = request.form.get("body", "").strip()
        notes = [] if request.form.get("send_anyway") else grace.check(title + "\n" + body)
        if not title or not body:
            flash("Please add both a title and a message.")
        elif len(body) > 5000:
            flash("Please keep posts under 5,000 characters.")
        elif notes:
            return render_template("forum/new.html", form=request.form, notes=notes)
        else:
            execute("INSERT INTO posts (user_id, title, body, kind, source_note)"
                    " VALUES (?, ?, ?, ?, ?)",
                    (g.user["id"], title, body, _kind(),
                     request.form.get("source_note", "").strip()[:300]))
            flash("Thanks. A moderator will review your post before it appears.")
            return redirect(url_for("forum.index"))
    return render_template("forum/new.html", form=request.form)


@bp.route("/<int:post_id>/reply", methods=["POST"])
@verified_required
def reply(post_id):
    post = query("SELECT * FROM posts WHERE id = ? AND status = 'approved'"
                 " AND parent_id IS NULL", (post_id,), one=True)
    if not post:
        abort(404)
    body = request.form.get("body", "").strip()
    notes = [] if request.form.get("send_anyway") else grace.check(body)
    if not body:
        flash("Your reply was empty.")
    elif notes:
        return show_with(post_id, draft=body, notes=notes)
    else:
        execute("INSERT INTO posts (user_id, parent_id, body, kind) VALUES (?, ?, ?, ?)",
                (g.user["id"], post_id, body[:5000], _kind()))
        flash("Thanks. Your reply will appear once a moderator approves it.")
    return redirect(url_for("forum.show", post_id=post_id))


def _kind():
    """Staff can mark a post as an official city answer, shown with their name and date."""
    if request.form.get("city_answer") and has_role(g.user, "staff"):
        return "city_answer"
    return "post"
