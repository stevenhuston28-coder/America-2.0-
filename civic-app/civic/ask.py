"""Ask the city: residents' questions, answered in public, on a clock.

A moderator checks each question first (is it a real question for the city,
and not already answered?). Then the clock starts. City staff answer under
their own name. The page shows how long every question has waited and how
long answers took, so anyone can see whether the city is keeping up.
"""
import statistics
from datetime import datetime, timezone

from flask import (Blueprint, abort, current_app, flash, g, redirect,
                   render_template, request, url_for)

from .auth import can_moderate, has_role, role_required, verified_required
from .db import execute, query

bp = Blueprint("ask", __name__, url_prefix="/ask")

TOPICS = {
    "streets": "Streets, snow and potholes",
    "parks": "Parks and trees",
    "housing": "Housing and building permits",
    "safety": "Police, fire and safety",
    "utilities": "Water, garbage and utilities",
    "transit": "Buses and getting around",
    "other": "Something else",
}

Q_SQL = ("SELECT q.*, u.full_name, u.neighborhood, s.full_name AS answerer FROM questions q"
         " JOIN users u ON u.id = q.user_id LEFT JOIN users s ON s.id = q.answered_by")


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _ts(text):
    return datetime.fromisoformat(text) if text else None


def waited_days(q, now=None):
    start = _ts(q["approved_at"])
    if not start:
        return None
    end = _ts(q["answered_at"]) or (now or _now())
    return max((end - start).days, 0)


@bp.app_template_global()
def question_days(q):
    return waited_days(q)


def stats(now=None):
    target = current_app.config["QUESTION_TARGET_DAYS"]
    answered = query("SELECT * FROM questions WHERE status = 'answered'")
    open_qs = query("SELECT * FROM questions WHERE status = 'open'")
    took = [waited_days(q, now) for q in answered]
    waiting = [waited_days(q, now) for q in open_qs]
    return {
        "target": target,
        "answered": len(answered),
        "open": len(open_qs),
        "median_answer_days": statistics.median(took) if took else None,
        "within_target_pct": round(100 * sum(d <= target for d in took) / len(took)) if took else None,
        "overdue": sum(d > target for d in waiting),
    }


@bp.route("/")
def index():
    topic = request.args.get("topic", "")
    where, args = "", []
    if topic in TOPICS:
        where, args = " AND q.topic = ?", [topic]
    else:
        topic = ""
    open_qs = query(Q_SQL + " WHERE q.status = 'open'" + where + " ORDER BY q.approved_at", args)
    answered = query(Q_SQL + " WHERE q.status = 'answered'" + where +
                     " ORDER BY q.answered_at DESC LIMIT 50", args)
    mine = []
    if g.user:
        mine = query("SELECT * FROM questions WHERE user_id = ? AND status IN ('pending','rejected')"
                     " ORDER BY created_at DESC", (g.user["id"],))
    return render_template("ask/index.html", open_qs=open_qs, answered=answered, s=stats(),
                           TOPICS=TOPICS, topic=topic, mine=mine)


@bp.route("/<int:qid>")
def show(qid):
    q = query(Q_SQL + " WHERE q.id = ?", (qid,), one=True)
    if not q:
        abort(404)
    if q["status"] in ("pending", "rejected") and not (
            can_moderate(g.user) or has_role(g.user, "staff") or (g.user and g.user["id"] == q["user_id"])):
        abort(404)
    return render_template("ask/show.html", q=q, TOPICS=TOPICS,
                           target=current_app.config["QUESTION_TARGET_DAYS"])


@bp.route("/new", methods=["GET", "POST"])
@verified_required
def new():
    f = request.form
    if request.method == "POST":
        title = f.get("title", "").strip()
        body = f.get("body", "").strip()
        if not title.endswith("?"):
            title = title + "?" if title else title
        if not title or not body:
            flash("Please write your question and a little background.")
        else:
            execute("INSERT INTO questions (user_id, topic, title, body) VALUES (?, ?, ?, ?)",
                    (g.user["id"], f.get("topic") if f.get("topic") in TOPICS else "other",
                     title[:200], body[:3000]))
            flash("Thanks. Once a moderator checks it, it goes to the city and the clock starts.")
            return redirect(url_for("ask.index"))
    return render_template("ask/new.html", form=f, TOPICS=TOPICS)


@bp.route("/<int:qid>/review", methods=["POST"])
@role_required("moderator")
def review(qid):
    decision = request.form.get("decision")
    if decision == "open":
        execute("UPDATE questions SET status = 'open', approved_at = ? WHERE id = ? AND status = 'pending'",
                (_now().isoformat(sep=" ", timespec="seconds"), qid))
        flash("Sent to the city. The clock has started.")
    elif decision == "rejected":
        execute("UPDATE questions SET status = 'rejected' WHERE id = ? AND status = 'pending'", (qid,))
        flash("Question not sent.")
    else:
        abort(400)
    return redirect(url_for("moderation.queue"))


@bp.route("/<int:qid>/answer", methods=["POST"])
@role_required("staff")
def answer(qid):
    q = query("SELECT * FROM questions WHERE id = ? AND status IN ('open','answered')", (qid,), one=True)
    if not q:
        abort(404)
    text = request.form.get("answer", "").strip()
    if not text:
        flash("Write an answer first. If you don't know yet, say when you will.")
    else:
        # Re-answering keeps the original answer time, so the clock can't be reset.
        execute("UPDATE questions SET status = 'answered', answer = ?, answered_by = ?,"
                " answered_at = COALESCE(answered_at, ?) WHERE id = ?",
                (text, g.user["id"], _now().isoformat(sep=" ", timespec="seconds"), qid))
        flash("Answer published.")
    return redirect(url_for("ask.show", qid=qid))
