"""Neighbor directory: who lives nearby, and what they're glad to help with.

Opt-in only, and only verified residents can see it. It's for the small
favors that turn strangers into neighbors: a jump-start, a ride, a borrowed
ladder, a hand with a form in another language.
"""
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from .auth import verified_required
from .db import execute, query

bp = Blueprint("directory", __name__, url_prefix="/neighbors")

HELP = {
    "snow": "Shoveling snow",
    "rides": "Rides to appointments or the store",
    "tools": "Lending tools",
    "repair": "Small home repairs",
    "tech": "Phones, computers and the internet",
    "forms": "Reading forms and letters",
    "language": "Translating",
    "kids": "Watching kids now and then",
    "tutoring": "Homework and tutoring",
    "meals": "Cooking a meal for someone",
    "garden": "Gardening and yard work",
    "pets": "Pet care",
    "visits": "Visiting or calling someone who's alone",
}


@bp.app_template_global()
def help_labels(keys):
    return [HELP[k] for k in (keys or "").split(",") if k in HELP]


@bp.route("/")
@verified_required
def index():
    need = request.args.get("help", "")
    rows = query("SELECT id, full_name, neighborhood, bio, helps_with, languages FROM users"
                 " WHERE in_directory = 1 AND status = 'verified' ORDER BY full_name")
    if need in HELP:
        rows = [r for r in rows if need in r["helps_with"].split(",")]
    else:
        need = ""
    return render_template("directory/index.html", people=rows, HELP=HELP, need=need)


@bp.route("/me", methods=["GET", "POST"])
@verified_required
def edit():
    if request.method == "POST":
        f = request.form
        helps = [h for h in f.getlist("helps_with") if h in HELP]
        execute("UPDATE users SET bio = ?, helps_with = ?, languages = ?, in_directory = ?"
                " WHERE id = ?",
                (f.get("bio", "").strip()[:400], ",".join(helps), f.get("languages", "").strip()[:120],
                 1 if f.get("in_directory") else 0, g.user["id"]))
        flash("Saved." if f.get("in_directory") else "Saved. You're not listed in the directory.")
        return redirect(url_for("directory.index"))
    return render_template("directory/edit.html", HELP=HELP,
                           mine=set(g.user["helps_with"].split(",")))


@bp.route("/<int:user_id>/contact", methods=["GET", "POST"])
@verified_required
def contact(user_id):
    """Send a neighbor a note. It goes through a moderator like any post,
    then the recipient sees it with the sender's email so they can reply."""
    person = query("SELECT * FROM users WHERE id = ? AND in_directory = 1 AND status = 'verified'",
                   (user_id,), one=True)
    if not person:
        abort(404)
    if request.method == "POST":
        body = request.form.get("body", "").strip()
        if not body:
            flash("Write a short note first.")
        else:
            execute("INSERT INTO messages (sender_id, recipient_id, body) VALUES (?, ?, ?)",
                    (g.user["id"], user_id, body[:2000]))
            flash(f"Sent. {person['full_name'].split()[0]} will see it once a moderator checks it.")
            return redirect(url_for("directory.index"))
    return render_template("directory/contact.html", person=person)


@bp.route("/inbox")
@verified_required
def inbox():
    msgs = query("SELECT m.*, u.full_name, u.email, u.neighborhood FROM messages m JOIN users u"
                 " ON u.id = m.sender_id WHERE m.recipient_id = ? AND m.status = 'approved'"
                 " ORDER BY m.created_at DESC", (g.user["id"],))
    execute("UPDATE messages SET read_at = datetime('now') WHERE recipient_id = ?"
            " AND status = 'approved' AND read_at IS NULL", (g.user["id"],))
    return render_template("directory/inbox.html", msgs=msgs)
