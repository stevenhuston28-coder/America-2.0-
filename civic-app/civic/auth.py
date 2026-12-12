"""Sign up, sign in, and who is allowed to do what.

Roles, from least to most access:
  resident   - can read; once verified, can post and comment
  moderator  - also verifies residents and approves posts, comments and news
  staff      - city staff: create housing projects and post "what we heard"
  admin      - everything, including changing roles
"""
import functools
import re
import secrets

from flask import (Blueprint, abort, flash, g, redirect, render_template,
                   request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

from .db import execute, query

bp = Blueprint("auth", __name__)

ROLE_RANK = {"resident": 0, "moderator": 1, "staff": 2, "admin": 3}
MAX_FAILURES = 10  # per email, per 15 minutes
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def load_user():
    uid = session.get("user_id")
    g.user = query("SELECT * FROM users WHERE id = ? AND status != 'deleted'", (uid,), one=True) if uid else None


def has_role(user, role):
    return bool(user) and ROLE_RANK.get(user["role"], 0) >= ROLE_RANK[role]


def can_moderate(user):
    """Moderators and admins moderate. Staff run projects but don't moderate."""
    return bool(user) and user["role"] in ("moderator", "admin")


def login_required(view):
    @functools.wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            flash("Please sign in first.")
            return redirect(url_for("auth.login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


def verified_required(view):
    @functools.wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if g.user["status"] != "verified":
            flash("A moderator needs to verify that you live here before you can do that.")
            return redirect(url_for("auth.account"))
        return view(*args, **kwargs)
    return wrapped


def role_required(role):
    def decorator(view):
        @functools.wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            if role == "moderator" and not can_moderate(g.user):
                abort(403)
            if role != "moderator" and not has_role(g.user, role):
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator


def create_user(email, password, full_name, street_address, neighborhood="",
                role="resident", status="pending", invite_id=None, founding=0):
    return execute(
        "INSERT INTO users (email, password_hash, full_name, street_address,"
        " neighborhood, role, status, invite_id, founding_member)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (email.strip().lower(), generate_password_hash(password), full_name.strip(),
         street_address.strip(), neighborhood.strip(), role, status, invite_id, founding),
    )


@bp.route("/join", methods=["GET", "POST"])
def register():
    from .pilot import find_invite, invite_required, pilot_area, street_allowed, use_invite
    form = request.form if request.method == "POST" else {"invite": request.args.get("invite", "")}
    if request.method == "POST":
        errors = []
        invite = find_invite(form.get("invite"))
        if form.get("invite", "").strip() and not invite:
            errors.append("That invite code isn't valid or has already been used.")
        elif invite_required() and not invite:
            errors.append("Right now you need an invite code to join. Ask a neighbor who's already a member.")
        if not street_allowed(form.get("street_address", "")):
            area = pilot_area() or "the pilot neighborhood"
            errors.append(f"For now we're only open to residents of {area}. "
                          "We hope to open to your street soon.")
        email = form.get("email", "").strip().lower()
        name = form.get("full_name", "").strip()
        address = form.get("street_address", "").strip()
        password = form.get("password", "")
        if not EMAIL_RE.match(email):
            errors.append("Enter a valid email address.")
        if len(name.split()) < 2:
            errors.append("Use your real first and last name. Everyone here posts under their own name.")
        if len(address) < 5:
            errors.append("Enter your street address so a moderator can confirm you live here.")
        if len(password) < 10:
            errors.append("Choose a password of at least 10 characters.")
        if not form.get("pledge"):
            errors.append("Please agree to the community pledge.")
        if query("SELECT 1 FROM users WHERE email = ?", (email,), one=True):
            errors.append("That email already has an account. Try signing in.")
        if not errors:
            uid = create_user(email, password, name, address, form.get("neighborhood", ""),
                              invite_id=invite["id"] if invite else None,
                              founding=invite["founding"] if invite else 0)
            if invite:
                use_invite(invite["id"])
            session.clear()
            session["user_id"] = uid
            flash("Welcome! A moderator will verify your address, usually within a day or two.")
            return redirect(url_for("auth.account"))
        for e in errors:
            flash(e)
    return render_template("auth/register.html", form=form)


@bp.route("/signin", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        recent = query("SELECT COUNT(*) n FROM login_failures WHERE email = ?"
                       " AND created_at >= datetime('now', '-15 minutes')", (email,), one=True)["n"]
        if recent >= MAX_FAILURES:
            flash("Too many tries. Wait 15 minutes, or ask a moderator to reset your password.")
            return render_template("auth/login.html"), 429
        user = query("SELECT * FROM users WHERE email = ?", (email,), one=True)
        if user and check_password_hash(user["password_hash"], request.form.get("password", "")):
            execute("DELETE FROM login_failures WHERE email = ?", (email,))
            session.clear()
            session["user_id"] = user["id"]
            nxt = request.args.get("next", "")
            return redirect(nxt if nxt.startswith("/") and not nxt.startswith("//") else url_for("home"))
        execute("INSERT INTO login_failures (email) VALUES (?)", (email,))
        flash("That email and password don't match.")
    return render_template("auth/login.html")


@bp.route("/signout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("home"))


@bp.route("/account", methods=["GET", "POST"])
@login_required
def account():
    if request.method == "POST":
        execute("UPDATE users SET wants_digest_email = ?, neighborhood = ? WHERE id = ?",
                (1 if request.form.get("wants_digest_email") else 0,
                 request.form.get("neighborhood", "").strip(), g.user["id"]))
        flash("Saved.")
        return redirect(url_for("auth.account"))
    return render_template("auth/account.html")


@bp.route("/account/password", methods=["POST"])
@login_required
def change_password():
    f = request.form
    if not check_password_hash(g.user["password_hash"], f.get("current", "")):
        flash("Your current password didn't match.")
    elif len(f.get("new", "")) < 10:
        flash("Choose a new password of at least 10 characters.")
    else:
        execute("UPDATE users SET password_hash = ? WHERE id = ?",
                (generate_password_hash(f["new"]), g.user["id"]))
        flash("Password changed.")
    return redirect(url_for("auth.account"))


def erase_user(user_id, remove_content=False):
    """Remove someone's personal details. Their account can't be used again."""
    execute("UPDATE users SET email = ?, password_hash = ?, full_name = 'Former member',"
            " street_address = '', neighborhood = '', status = 'deleted', role = 'resident',"
            " wants_digest_email = 0, verification_note = '' WHERE id = ?",
            (f"deleted-{user_id}@invalid", generate_password_hash(secrets.token_hex(16)), user_id))
    execute("DELETE FROM posts WHERE user_id = ? AND status != 'approved'", (user_id,))
    execute("DELETE FROM rsvps WHERE user_id = ?", (user_id,))
    execute("UPDATE users SET bio = '', helps_with = '', languages = '', in_directory = 0"
            " WHERE id = ?", (user_id,))
    execute("DELETE FROM messages WHERE sender_id = ? OR recipient_id = ?", (user_id, user_id))
    execute("DELETE FROM group_members WHERE user_id = ?", (user_id,))
    if remove_content:
        execute("UPDATE posts SET title = CASE WHEN title = '' THEN '' ELSE '[removed]' END,"
                " body = '[Removed by the author]', source_note = '' WHERE user_id = ?", (user_id,))
        execute("DELETE FROM project_comments WHERE user_id = ?", (user_id,))
        execute("UPDATE questions SET body = '[Removed by the author]' WHERE user_id = ?", (user_id,))


@bp.route("/account/delete", methods=["POST"])
@login_required
def delete_account():
    if not check_password_hash(g.user["password_hash"], request.form.get("password", "")):
        flash("Your password didn't match, so nothing was deleted.")
        return redirect(url_for("auth.account"))
    if g.user["role"] == "admin" and query(
            "SELECT COUNT(*) n FROM users WHERE role = 'admin' AND status != 'deleted'", one=True)["n"] < 2:
        flash("You're the only admin. Make someone else an admin first.")
        return redirect(url_for("auth.account"))
    erase_user(g.user["id"], bool(request.form.get("remove_content")))
    session.clear()
    flash("Your account and personal details have been deleted. Thank you for being a neighbor here.")
    return redirect(url_for("home"))
