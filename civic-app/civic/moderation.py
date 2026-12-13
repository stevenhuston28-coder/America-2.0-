"""The moderators' desk: verify residents, approve posts and comments.

Also holds the staff tools for uploading permit CSVs and the admin page for
changing someone's role.
"""
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from .auth import ROLE_RANK, role_required
from .db import execute, query
from .pilot import RULES, street_allowed

bp = Blueprint("moderation", __name__, url_prefix="/moderate")


@bp.route("/")
@role_required("moderator")
def queue():
    users = query("SELECT * FROM users WHERE status = 'pending' ORDER BY created_at")
    posts = query(
        "SELECT p.*, u.full_name, parent.title AS parent_title FROM posts p"
        " JOIN users u ON u.id = p.user_id LEFT JOIN posts parent ON parent.id = p.parent_id"
        " WHERE p.status = 'pending' ORDER BY p.created_at")
    comments = query(
        "SELECT c.*, u.full_name, pr.name AS project_name FROM project_comments c"
        " JOIN users u ON u.id = c.user_id JOIN projects pr ON pr.id = c.project_id"
        " WHERE c.status = 'pending' ORDER BY c.created_at")
    notes = query("SELECT m.*, s.full_name AS sender, r.full_name AS recipient FROM messages m"
                  " JOIN users s ON s.id = m.sender_id JOIN users r ON r.id = m.recipient_id"
                  " WHERE m.status = 'pending' ORDER BY m.created_at")
    questions = query("SELECT q.*, u.full_name FROM questions q JOIN users u ON u.id = q.user_id"
                      " WHERE q.status = 'pending' ORDER BY q.created_at")
    users = [dict(u, street_ok=street_allowed(u["street_address"]),
                  invite_label=_invite_label(u["invite_id"])) for u in users]
    return render_template("admin/queue.html", users=users, posts=posts, comments=comments,
                           questions=questions, notes=notes, RULES=RULES)


def _invite_label(invite_id):
    if not invite_id:
        return ""
    inv = query("SELECT * FROM invites WHERE id = ?", (invite_id,), one=True)
    if not inv:
        return ""
    return ("Founding member invite" if inv["founding"] else "Invite") + (
        f" ({inv['label']})" if inv["label"] else "")


@bp.route("/user/<int:user_id>", methods=["POST"])
@role_required("moderator")
def decide_user(user_id):
    decision = request.form.get("decision")
    if decision not in ("verified", "rejected"):
        abort(400)
    execute("UPDATE users SET status = ?, verified_by = ?, verified_at = datetime('now'),"
            " verification_note = ? WHERE id = ? AND status = 'pending'",
            (decision, g.user["id"], request.form.get("note", "").strip(), user_id))
    flash("Resident verified." if decision == "verified" else "Sign-up declined.")
    return redirect(url_for("moderation.queue"))


@bp.route("/post/<int:post_id>", methods=["POST"])
@role_required("moderator")
def decide_post(post_id):
    decision = request.form.get("decision")
    if decision not in ("approved", "rejected"):
        abort(400)
    post = query("SELECT * FROM posts WHERE id = ?", (post_id,), one=True)
    if not post:
        abort(404)
    if post["user_id"] == g.user["id"]:
        flash("Another moderator has to review your own posts.")
        return redirect(url_for("moderation.queue"))
    rule = request.form.get("rule", "")
    if decision == "rejected" and rule not in RULES:
        flash("Choose which rule the post breaks before holding it.")
        return redirect(url_for("moderation.queue"))
    execute("UPDATE posts SET status = ?, reviewed_by = ?, reviewed_at = datetime('now'),"
            " moderator_note = ?, hold_rule = ? WHERE id = ?",
            (decision, g.user["id"], request.form.get("note", "").strip(),
             rule if decision == "rejected" else "", post_id))
    flash("Post approved." if decision == "approved" else "Post held. The author can see the rule and your note.")
    return redirect(url_for("moderation.queue"))


@bp.route("/comment/<int:comment_id>", methods=["POST"])
@role_required("moderator")
def decide_comment(comment_id):
    decision = request.form.get("decision")
    if decision not in ("approved", "rejected"):
        abort(400)
    execute("UPDATE project_comments SET status = ?, reviewed_by = ?,"
            " reviewed_at = datetime('now') WHERE id = ?",
            (decision, g.user["id"], comment_id))
    flash("Comment approved." if decision == "approved" else "Comment declined.")
    return redirect(url_for("moderation.queue"))


@bp.route("/people", methods=["GET", "POST"])
@role_required("admin")
def people():
    if request.method == "POST" and request.form.get("reset_password"):
        import secrets
        from werkzeug.security import generate_password_hash
        temp = "-".join(secrets.token_hex(3) for _ in range(3))
        uid = int(request.form.get("user_id", 0))
        execute("UPDATE users SET password_hash = ? WHERE id = ? AND status != 'deleted'",
                (generate_password_hash(temp), uid))
        flash(f"Temporary password: {temp}  Give it to them privately and ask them to change it"
              " under their account page. It won't be shown again.")
        return redirect(url_for("moderation.people"))
    if request.method == "POST":
        role = request.form.get("role")
        uid = int(request.form.get("user_id", 0))
        if role not in ROLE_RANK:
            abort(400)
        if uid == g.user["id"] and role != "admin":
            flash("You can't remove your own admin role. Ask another admin.")
        else:
            execute("UPDATE users SET role = ? WHERE id = ?", (role, uid))
            flash("Role updated.")
        return redirect(url_for("moderation.people"))
    users = query("SELECT * FROM users WHERE status != 'deleted' ORDER BY status, full_name")
    return render_template("admin/people.html", users=users, roles=list(ROLE_RANK))


@bp.route("/permits", methods=["GET", "POST"])
@role_required("staff")
def upload_permits():
    from .permits import import_csv
    if request.method == "POST":
        f = request.files.get("file")
        if not f or not f.filename:
            flash("Choose a CSV file first.")
        else:
            try:
                kind, loaded, skipped = import_csv(f.read().decode("utf-8-sig", errors="replace"))
                label = "issued permits" if kind == "issued" else "plan reviews"
                flash(f"Loaded {loaded} {label}." + (f" Skipped {skipped} blank or unreadable rows." if skipped else ""))
                return redirect(url_for("permits.index", view="issued" if kind == "issued" else "reviews"))
            except ValueError as e:
                flash(str(e))
    return render_template("admin/permits.html")


@bp.route("/note/<int:note_id>", methods=["POST"])
@role_required("moderator")
def decide_note(note_id):
    decision = request.form.get("decision")
    if decision not in ("approved", "rejected"):
        abort(400)
    execute("UPDATE messages SET status = ? WHERE id = ?", (decision, note_id))
    flash("Note delivered." if decision == "approved" else "Note not delivered.")
    return redirect(url_for("moderation.queue"))
