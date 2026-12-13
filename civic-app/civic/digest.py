"""The daily digest: one page (and at most one email) per member per day.

It holds everything approved in the last day, in time order. Nothing is
ranked, boosted or hidden by an algorithm.
"""
import smtplib
from datetime import date, datetime, timedelta, timezone
from email.message import EmailMessage

import hmac

from flask import Blueprint, abort, current_app, g, jsonify, render_template, request

from .auth import verified_required
from .db import execute, query

bp = Blueprint("digest", __name__, url_prefix="/digest")


def build_digest(user=None, now=None):
    now = now or datetime.now(timezone.utc).replace(tzinfo=None)
    since = (now - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")
    today = now.date().isoformat()
    d = {"since": since, "date": now.date()}
    d["news"] = query("SELECT * FROM news WHERE published_at >= ? ORDER BY published_at",
                      (since,))
    d["recent_news"] = query("SELECT * FROM news ORDER BY published_at DESC LIMIT 5")
    d["open_projects"] = query(
        "SELECT * FROM projects WHERE comment_opens <= ? AND comment_closes >= ?"
        " AND report_posted_at IS NULL ORDER BY comment_closes", (today, today))
    d["reports"] = query(
        "SELECT * FROM projects WHERE report_posted_at >= ? ORDER BY report_posted_at", (since,))
    d["answers"] = query("SELECT * FROM questions WHERE status = 'answered' AND answered_at >= ?"
                         " ORDER BY answered_at", (since,))
    d["posts"] = []
    d["my_reports"] = set()
    if user is not None and user["status"] == "verified":
        d["posts"] = query(
            "SELECT p.*, u.full_name, u.neighborhood, parent.title AS parent_title"
            " FROM posts p JOIN users u ON u.id = p.user_id"
            " LEFT JOIN posts parent ON parent.id = p.parent_id"
            " WHERE p.status = 'approved' AND p.reviewed_at >= ? ORDER BY p.created_at",
            (since,))
        d["my_reports"] = {r["project_id"] for r in query(
            "SELECT project_id FROM project_comments WHERE user_id = ?", (user["id"],))}
    from .community import upcoming_events
    week = (now + timedelta(days=7)).strftime("%Y-%m-%dT%H:%M")
    d["events"] = upcoming_events(limit=10, until=week)
    from .permits import summarize
    d["permits"] = summarize()
    return d


@bp.route("/")
@verified_required
def today():
    return render_template("digest.html", d=build_digest(g.user))


@bp.route("/send", methods=["POST"])
def send_now():
    """Lets a scheduler (like the included GitHub Action) send today's digests."""
    token = current_app.config["DIGEST_TOKEN"]
    sent = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
    if not token or not hmac.compare_digest(sent, token):
        abort(403)
    lines = []
    n = send_digests(out=lines.append)
    return jsonify({"handled": n})


def digest_text(user, d):
    base = current_app.config["SITE_URL"].rstrip("/")
    lines = [f"Good morning, {user['full_name'].split()[0]}.",
             f"Here is everything new on {current_app.config['SITE_NAME']} since yesterday.", ""]

    def section(title, items):
        lines.append(title.upper())
        lines.extend(items or ["  Nothing new today."])
        lines.append("")

    from .news import news_label
    section("Local news", [f"  - [{news_label(n['label'])}] {n['title']}  ({n['source_name'] or 'staff'})"
                           for n in d["news"]])
    section("From your neighbors", [
        f"  - {p['full_name']}: {p['title'] or 'Re: ' + (p['parent_title'] or '')}"
        f"  {base}/forum/{p['parent_id'] or p['id']}" for p in d["posts"]])
    from .community import when
    section("Gatherings this week", [
        f"  - {e['title']}, {when(e['starts_at'])}, {e['location']}  {base}/gatherings/{e['id']}"
        for e in d["events"]])
    section("Housing projects open for comment", [
        f"  - {p['name']} ({p['address']}), closes {p['comment_closes']}  {base}/projects/{p['id']}"
        for p in d["open_projects"]])
    section("The city responded", [
        f"  - {p['name']}{' (you commented)' if p['id'] in d['my_reports'] else ''}"
        f"  {base}/projects/{p['id']}" for p in d["reports"]])
    section("The city answered", [f"  - {q['title']}  {base}/ask/{q['id']}" for q in d["answers"]])
    r = d["permits"]["reviews"]
    if r["count"]:
        lines.append(f"PERMIT CLOCK: {r['over']} of {r['active']} active plan reviews are past the"
                     f" {d['permits']['target']}-day target.  {base}/permits/")
        lines.append("")
    lines.append(f"Change your email settings: {base}/account")
    return "\n".join(lines)


def send_digests(now=None, out=print):
    """Send today's digest to every verified member who wants email.

    Each member gets at most one per day. Without SMTP settings the emails are
    printed instead of sent, so you can see what would go out.
    """
    now = now or datetime.now(timezone.utc).replace(tzinfo=None)
    today = now.date().isoformat()
    cfg = current_app.config
    users = query("SELECT * FROM users WHERE status = 'verified' AND wants_digest_email = 1"
                  " AND (last_digest_on IS NULL OR last_digest_on < ?)", (today,))
    smtp = None
    if cfg["SMTP_HOST"]:
        smtp = smtplib.SMTP(cfg["SMTP_HOST"], cfg["SMTP_PORT"], timeout=30)
        smtp.starttls()
        if cfg["SMTP_USER"]:
            smtp.login(cfg["SMTP_USER"], cfg["SMTP_PASSWORD"])
    sent = 0
    try:
        for user in users:
            body = digest_text(user, build_digest(user, now))
            msg = EmailMessage()
            msg["Subject"] = f"{cfg['SITE_NAME']} daily digest, {now:%B} {now.day}"
            msg["From"] = cfg["MAIL_FROM"]
            msg["To"] = user["email"]
            msg.set_content(body)
            if smtp:
                smtp.send_message(msg)
            else:
                out(f"----- To: {user['email']} -----\n{body}\n")
            execute("UPDATE users SET last_digest_on = ? WHERE id = ?", (today, user["id"]))
            sent += 1
    finally:
        if smtp:
            smtp.quit()
    return sent
