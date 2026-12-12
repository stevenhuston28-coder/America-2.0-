"""Housing project pages with a 21-day structured comment window.

After the window closes, city staff post a three-part response:
what we heard, what changed, and what didn't change and why.
"""
from collections import Counter
from datetime import date, timedelta

from flask import (Blueprint, abort, current_app, flash, g, redirect,
                   render_template, request, url_for)

from .auth import has_role, verified_required, role_required
from .db import execute, query

bp = Blueprint("projects", __name__, url_prefix="/projects")

STANCES = {"support": "I support it", "oppose": "I oppose it", "mixed": "Mixed / it depends"}
TOPICS = {
    "affordability": "Affordability and rents",
    "traffic": "Traffic and parking",
    "design": "Building size and design",
    "safety": "Safety",
    "environment": "Trees, drainage and environment",
    "schools": "Schools and services",
    "construction": "Construction noise and timing",
    "other": "Something else",
}


def phase(project, today=None):
    """Where a project is in its life: upcoming, open, awaiting_report or reported."""
    today = today or date.today()
    opens = date.fromisoformat(project["comment_opens"])
    closes = date.fromisoformat(project["comment_closes"])
    if project["report_posted_at"]:
        return "reported"
    if today < opens:
        return "upcoming"
    if today <= closes:
        return "open"
    return "awaiting_report"


def days_left(project, today=None):
    today = today or date.today()
    return (date.fromisoformat(project["comment_closes"]) - today).days


def tally(project_id):
    rows = query("SELECT stance, topics FROM project_comments"
                 " WHERE project_id = ? AND status = 'approved'", (project_id,))
    stances = Counter(r["stance"] for r in rows)
    topics = Counter(t for r in rows for t in r["topics"].split(",") if t)
    return {"total": len(rows), "stances": stances, "topics": topics.most_common()}


@bp.app_template_global()
def project_phase(project):
    return phase(project)


@bp.app_template_global()
def project_days_left(project):
    return days_left(project)


@bp.route("/")
def index():
    projects = query("SELECT * FROM projects ORDER BY comment_closes DESC")
    groups = {"open": [], "upcoming": [], "awaiting_report": [], "reported": []}
    for p in projects:
        groups[phase(p)].append(p)
    return render_template("projects/index.html", groups=groups)


@bp.route("/<int:project_id>")
def show(project_id):
    p = query("SELECT * FROM projects WHERE id = ?", (project_id,), one=True)
    if not p:
        abort(404)
    comments = query(
        "SELECT c.*, u.full_name, u.neighborhood FROM project_comments c"
        " JOIN users u ON u.id = c.user_id WHERE c.project_id = ? AND c.status = 'approved'"
        " ORDER BY c.created_at", (project_id,))
    mine = None
    if g.user:
        mine = query("SELECT * FROM project_comments WHERE project_id = ? AND user_id = ?",
                     (project_id, g.user["id"]), one=True)
    return render_template("projects/show.html", p=p, comments=comments, mine=mine,
                           t=tally(project_id), phase=phase(p), STANCES=STANCES,
                           TOPICS=TOPICS, days_left=days_left(p))


@bp.route("/<int:project_id>/comment", methods=["POST"])
@verified_required
def comment(project_id):
    p = query("SELECT * FROM projects WHERE id = ?", (project_id,), one=True)
    if not p:
        abort(404)
    if phase(p) != "open":
        flash("The comment window for this project isn't open.")
        return redirect(url_for("projects.show", project_id=project_id))
    f = request.form
    stance = f.get("stance", "")
    topics = [t for t in f.getlist("topics") if t in TOPICS]
    concern = f.get("concern", "").strip()[:3000]
    suggestion = f.get("suggestion", "").strip()[:3000]
    other_side = f.get("other_side", "").strip()[:1000]
    if stance not in STANCES:
        flash("Please choose where you stand.")
    elif not concern:
        flash("Please tell us what matters most to you about this project.")
    elif query("SELECT 1 FROM project_comments WHERE project_id = ? AND user_id = ?",
               (project_id, g.user["id"]), one=True):
        flash("You've already commented on this project. One comment per resident keeps it fair.")
    else:
        execute("INSERT INTO project_comments (project_id, user_id, stance, topics, concern,"
                " suggestion, other_side) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (project_id, g.user["id"], stance, ",".join(topics), concern, suggestion,
                 other_side))
        flash("Thank you. Your comment will be public once a moderator checks it.")
    return redirect(url_for("projects.show", project_id=project_id))


@bp.route("/new", methods=["GET", "POST"])
@role_required("staff")
def new():
    f = request.form
    if request.method == "POST":
        try:
            opens = date.fromisoformat(f.get("comment_opens", ""))
        except ValueError:
            opens = None
        if not opens or not f.get("name", "").strip() or not f.get("address", "").strip() \
                or not f.get("description", "").strip():
            flash("Name, address, description and an opening date are all required.")
        else:
            closes = opens + timedelta(days=current_app.config["COMMENT_WINDOW_DAYS"])
            pid = execute(
                "INSERT INTO projects (name, address, permit_number, homes, description,"
                " comment_opens, comment_closes, created_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (f["name"].strip(), f["address"].strip(), f.get("permit_number", "").strip(),
                 int(f.get("homes") or 0), f["description"].strip(), opens.isoformat(),
                 closes.isoformat(), g.user["id"]))
            flash(f"Project posted. Comments are open {opens:%B} {opens.day}"
                  f" through {closes:%B} {closes.day}.")
            return redirect(url_for("projects.show", project_id=pid))
    return render_template("projects/new.html", form=f, default_open=date.today().isoformat())


@bp.route("/<int:project_id>/report", methods=["GET", "POST"])
@role_required("staff")
def report(project_id):
    p = query("SELECT * FROM projects WHERE id = ?", (project_id,), one=True)
    if not p:
        abort(404)
    if phase(p) in ("upcoming", "open"):
        flash("Staff can post the response after the comment window closes.")
        return redirect(url_for("projects.show", project_id=project_id))
    f = request.form
    if request.method == "POST":
        heard = f.get("heard", "").strip()
        changed = f.get("changed", "").strip()
        not_changed = f.get("not_changed", "").strip()
        if not (heard and changed and not_changed):
            flash("All three parts are required. If nothing changed, say so and explain why.")
        else:
            execute("UPDATE projects SET report_heard = ?, report_changed = ?,"
                    " report_not_changed = ?, report_posted_at = datetime('now'),"
                    " report_posted_by = ? WHERE id = ?",
                    (heard, changed, not_changed, g.user["id"], project_id))
            flash("Response posted. Everyone who commented will see it in their digest.")
            return redirect(url_for("projects.show", project_id=project_id))
    return render_template("projects/report.html", p=p, t=tally(project_id), form=f,
                           STANCES=STANCES, TOPICS=TOPICS)


def can_edit_projects(user):
    return has_role(user, "staff")
