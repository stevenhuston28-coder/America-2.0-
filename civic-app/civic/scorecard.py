"""The city scorecard: is the city listening, and how fast?

One public page that pulls together the three promises the site tracks:
answering residents' questions, responding after housing comment windows
close, and moving permits along.
"""
import statistics
from datetime import date

from flask import Blueprint, current_app, render_template

from .db import query

bp = Blueprint("scorecard", __name__)


def project_responses(today=None):
    today = today or date.today()
    target = current_app.config["REPORT_TARGET_DAYS"]
    rows = query("SELECT * FROM projects WHERE comment_closes < ?", (today.isoformat(),))
    took, waiting = [], []
    for p in rows:
        closed = date.fromisoformat(p["comment_closes"])
        if p["report_posted_at"]:
            took.append(max((date.fromisoformat(p["report_posted_at"][:10]) - closed).days, 0))
        else:
            waiting.append({"p": p, "days": (today - closed).days})
    return {
        "target": target,
        "responded": len(took),
        "median_days": statistics.median(took) if took else None,
        "within_target_pct": round(100 * sum(d <= target for d in took) / len(took)) if took else None,
        "waiting": sorted(waiting, key=lambda w: -w["days"]),
        "overdue": sum(w["days"] > target for w in waiting),
    }


def grade(pct):
    """A plain word, not a letter grade. None means not enough to say."""
    if pct is None:
        return None
    if pct >= 90:
        return "Keeping its promise"
    if pct >= 70:
        return "Mostly keeping up"
    return "Falling behind"


@bp.route("/scorecard")
def scorecard():
    from .ask import stats as ask_stats
    from .permits import summarize
    a = ask_stats()
    p = project_responses()
    permits = summarize()
    r = permits["reviews"]
    review_pct = round(100 * (r["on_track"] + r["at_risk"]) / r["active"]) if r["active"] else None
    return render_template("scorecard.html", a=a, p=p, permits=permits,
                           review_pct=review_pct, grade=grade,
                           ask_pct=kept_pct(a["answered"], a["within_target_pct"], a["overdue"]),
                           proj_pct=kept_pct(p["responded"], p["within_target_pct"], p["overdue"]))


def kept_pct(done, on_time_pct, overdue):
    """Share of promises kept, counting anything already overdue as missed."""
    total = done + overdue
    if not total:
        return None
    on_time = round(done * (on_time_pct or 0) / 100)
    return round(100 * on_time / total)
