"""Public permit clock.

Loads the City of Fargo permit portal CSV exports and measures each
application against a target (60 days by default).

Two exports are understood, detected from their column headers:

* Issued permits  (Permit Number, Type, ..., Date Issued, ..., Units)
  This export has no application date. If a file includes a column named
  "Application Date", "Applied" or "Date Applied", that date is used.
  Otherwise the filing month is read from the permit number (2612-... means
  filed in December 2026) and the 15th of that month is used as an estimate.
  Those rows are labelled as estimates everywhere they appear.

* Commercial plan reviews  (Project, Address, Filed, ..., Fire)
  These are still in review. The clock is days since "Filed".
"""
import csv
import io
import re
import statistics
from datetime import date, datetime

from flask import Blueprint, current_app, render_template, request

from .db import get_db, query

bp = Blueprint("permits", __name__, url_prefix="/permits")

REVIEW_DEPTS = ["Inspections", "Planning", "Engineering", "Health", "Fire"]
APPLIED_COLUMNS = ["Application Date", "Date Applied", "Applied", "Applied Date"]
PERMIT_NUM_RE = re.compile(r"^(\d{2})(\d{2})-")
STALE_DAYS = 730  # open more than two years: probably a record nobody closed


def parse_date(text):
    text = (text or "").strip()
    for fmt in ("%m/%d/%Y", "%m/%d/%y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def month_from_permit_number(number):
    m = PERMIT_NUM_RE.match((number or "").strip())
    if not m:
        return None
    yy, mm = int(m.group(1)), int(m.group(2))
    if not 1 <= mm <= 12:
        return None
    return date(2000 + yy, mm, 15)


def to_int(text):
    try:
        return int(float((text or "0").replace(",", "")))
    except ValueError:
        return 0


def detect_kind(headers):
    h = {x.strip() for x in headers if x}
    if {"Permit Number", "Date Issued"} <= h:
        return "issued"
    if {"Project", "Filed"} <= h:
        return "review"
    return None


def import_csv(text):
    """Load one CSV export. Returns (kind, rows_loaded, rows_skipped).

    Re-importing the same file updates rows instead of duplicating them.
    """
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿")))
    kind = detect_kind(reader.fieldnames or [])
    if not kind:
        raise ValueError("This doesn't look like a Fargo permit export. Expected the issued-"
                         "permits file or the commercial plan reviews file.")
    db = get_db()
    loaded = skipped = 0
    for row in reader:
        row = {k.strip(): (v or "").strip() for k, v in row.items() if k}
        if kind == "issued":
            rec = _issued_row(row)
        else:
            rec = _review_row(row)
        if not rec:
            skipped += 1
            continue
        db.execute(
            "INSERT INTO permits (permit_number, source, permit_type, address, description,"
            " homes, applied_on, applied_is_estimate, issued_on, review_status)"
            " VALUES (:permit_number, :source, :permit_type, :address, :description, :homes,"
            " :applied_on, :applied_is_estimate, :issued_on, :review_status)"
            " ON CONFLICT(permit_number, source) DO UPDATE SET"
            " permit_type=excluded.permit_type, address=excluded.address,"
            " description=excluded.description, homes=excluded.homes,"
            " applied_on=excluded.applied_on, applied_is_estimate=excluded.applied_is_estimate,"
            " issued_on=excluded.issued_on, review_status=excluded.review_status,"
            " imported_at=datetime('now')", rec)
        loaded += 1
    db.commit()
    return kind, loaded, skipped


def _issued_row(row):
    number = row.get("Permit Number", "")
    issued = parse_date(row.get("Date Issued"))
    if not number or not issued:
        return None
    applied, estimate = None, 0
    for col in APPLIED_COLUMNS:
        if row.get(col):
            applied = parse_date(row[col])
            break
    if not applied:
        applied = month_from_permit_number(number)
        estimate = 1 if applied else 0
        if applied and applied > issued:
            applied = issued  # filed and issued in the same month, before the 15th
    return {
        "permit_number": number, "source": "issued", "permit_type": row.get("Type", ""),
        "address": row.get("Address", ""), "description": row.get("Work Class", ""),
        "homes": to_int(row.get("Units")), "applied_on": applied.isoformat() if applied else None,
        "applied_is_estimate": estimate, "issued_on": issued.isoformat(), "review_status": "",
    }


def _review_row(row):
    number = row.get("Project", "")
    filed = parse_date(row.get("Filed"))
    if not number or not filed:
        return None
    statuses = [f"{d}: {row[d]}" for d in REVIEW_DEPTS if row.get(d)]
    return {
        "permit_number": number, "source": "review", "permit_type": row.get("Type", ""),
        "address": row.get("Address", ""), "description": row.get("Description", ""),
        "homes": 0, "applied_on": filed.isoformat(), "applied_is_estimate": 0,
        "issued_on": None, "review_status": "; ".join(statuses),
    }


def clock(permit, target, today=None):
    """Days on the clock and a plain status for one permit."""
    today = today or date.today()
    if not permit["applied_on"]:
        return None, "unknown"
    start = date.fromisoformat(permit["applied_on"])
    end = date.fromisoformat(permit["issued_on"]) if permit["issued_on"] else today
    days = max((end - start).days, 0)
    if not permit["issued_on"] and days > STALE_DAYS:
        status = "stale"
    elif days > target:
        status = "over"
    elif days > target * 0.75:
        status = "at_risk"
    else:
        status = "on_track"
    return days, status


STATUS_LABELS = {
    "on_track": "On track",
    "at_risk": "Close to the limit",
    "over": "Past the target",
    "stale": "Open 2+ years (likely never closed out)",
    "unknown": "No start date",
}


def summarize(today=None):
    target = current_app.config["PERMIT_TARGET_DAYS"]
    today = today or date.today()
    out = {"target": target}

    issued = query("SELECT * FROM permits WHERE source = 'issued'")
    days = [clock(p, target, today)[0] for p in issued if p["applied_on"]]
    homes = [p for p in issued if p["homes"] > 0]
    out["issued"] = {
        "count": len(issued),
        "median_days": statistics.median(days) if days else None,
        "within_target_pct": round(100 * sum(d <= target for d in days) / len(days)) if days else None,
        "all_estimates": all(p["applied_is_estimate"] for p in issued) if issued else False,
        "homes": sum(p["homes"] for p in homes),
        "home_permits": len(homes),
    }

    reviews = query("SELECT * FROM permits WHERE source = 'review'")
    rclock = [(p, *clock(p, target, today)) for p in reviews]
    active = [r for r in rclock if r[2] != "stale"]
    out["reviews"] = {
        "count": len(reviews),
        "active": len(active),
        "stale": sum(1 for r in rclock if r[2] == "stale"),
        "over": sum(1 for r in active if r[2] == "over"),
        "at_risk": sum(1 for r in active if r[2] == "at_risk"),
        "on_track": sum(1 for r in active if r[2] == "on_track"),
        "median_days": statistics.median([r[1] for r in active]) if active else None,
    }
    last = query("SELECT MAX(imported_at) m FROM permits", one=True)
    out["last_import"] = last["m"] if last else None
    return out


@bp.route("/")
def index():
    target = current_app.config["PERMIT_TARGET_DAYS"]
    view = request.args.get("view", "reviews")
    homes_only = request.args.get("homes") == "1"
    status_filter = request.args.get("status", "")
    q = request.args.get("q", "").strip()

    source = "issued" if view == "issued" else "review"
    sql = "SELECT * FROM permits WHERE source = ?"
    args = [source]
    if homes_only:
        sql += " AND homes > 0"
    if q:
        sql += " AND (address LIKE ? OR permit_number LIKE ? OR permit_type LIKE ?)"
        args += [f"%{q}%"] * 3
    rows = []
    for p in query(sql, args):
        days, status = clock(p, target)
        if status_filter and status != status_filter:
            continue
        rows.append({"p": p, "days": days, "status": status})
    # Active items first (longest wait on top); likely-abandoned records last.
    rows.sort(key=lambda r: (r["status"] == "stale", r["days"] is None, -(r["days"] or 0)))
    if view == "issued":
        rows.sort(key=lambda r: r["p"]["issued_on"] or "", reverse=True)
    return render_template("permits/index.html", s=summarize(), rows=rows[:500],
                           total=len(rows), view=view, homes_only=homes_only,
                           status_filter=status_filter, q=q, labels=STATUS_LABELS,
                           target=target)


@bp.route("/about")
def about():
    return render_template("permits/about.html", target=current_app.config["PERMIT_TARGET_DAYS"],
                           stale_days=STALE_DAYS)
