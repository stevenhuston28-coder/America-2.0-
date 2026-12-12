"""Groups and gatherings: the neighborhood's mediating institutions.

Block clubs, congregations, sports teams and volunteer crews can list
themselves, and anyone verified can propose an in-person gathering. A
moderator approves both. The point is to get neighbors into the same room.
"""
from datetime import datetime

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from .auth import can_moderate, role_required, verified_required
from .db import execute, query

bp = Blueprint("community", __name__)

GROUP_KINDS = {
    "block": "Block club or neighborhood association",
    "faith": "Congregation or faith group",
    "school": "School or parent group",
    "sports": "Sports, games or hobby",
    "volunteer": "Volunteer or service group",
    "union": "Union or work group",
    "other": "Something else",
}


def _parse_when(text):
    try:
        return datetime.strptime(text, "%Y-%m-%dT%H:%M")
    except (TypeError, ValueError):
        return None


@bp.app_template_filter("when")
def when(value):
    dt = _parse_when(value)
    if not dt:
        return value
    hour = dt.strftime("%I").lstrip("0")
    return f"{dt:%A, %B} {dt.day} at {hour}:{dt:%M} {dt:%p}".replace(":00 ", " ")


def upcoming_events(limit=50, until=None):
    now = datetime.now().strftime("%Y-%m-%dT%H:%M")
    sql = ("SELECT e.*, gr.name AS group_name, u.full_name AS host,"
           " (SELECT COUNT(*) FROM rsvps r WHERE r.event_id = e.id) AS going"
           " FROM events e LEFT JOIN groups gr ON gr.id = e.group_id"
           " JOIN users u ON u.id = e.created_by WHERE e.status = 'approved' AND e.starts_at >= ?")
    args = [now]
    if until:
        sql += " AND e.starts_at <= ?"
        args.append(until)
    return query(sql + " ORDER BY e.starts_at LIMIT ?", args + [limit])


# ----- Groups -----

@bp.route("/groups/")
def groups():
    rows = query("SELECT gr.*, (SELECT COUNT(*) FROM group_members m WHERE m.group_id = gr.id)"
                 " AS members FROM groups gr WHERE gr.status = 'approved' ORDER BY gr.name")
    return render_template("community/groups.html", groups=rows, KINDS=GROUP_KINDS)


@bp.route("/groups/<int:group_id>")
def group(group_id):
    gr = query("SELECT * FROM groups WHERE id = ?", (group_id,), one=True)
    if not gr or (gr["status"] != "approved" and not can_moderate(g.user)
                  and (not g.user or g.user["id"] != gr["created_by"])):
        abort(404)
    members = query("SELECT u.full_name, u.neighborhood, u.id FROM group_members m JOIN users u"
                    " ON u.id = m.user_id WHERE m.group_id = ? ORDER BY m.joined_at", (group_id,))
    events = [e for e in upcoming_events() if e["group_id"] == group_id]
    is_member = bool(g.user) and any(m["id"] == g.user["id"] for m in members)
    return render_template("community/group.html", gr=gr, members=members, events=events,
                           is_member=is_member, KINDS=GROUP_KINDS)


@bp.route("/groups/new", methods=["GET", "POST"])
@verified_required
def new_group():
    f = request.form
    if request.method == "POST":
        if not f.get("name", "").strip() or not f.get("description", "").strip():
            flash("A group needs a name and a description.")
        else:
            gid = execute("INSERT INTO groups (name, kind, description, meets, contact, created_by)"
                          " VALUES (?, ?, ?, ?, ?, ?)",
                          (f["name"].strip(), f.get("kind") if f.get("kind") in GROUP_KINDS else "other",
                           f["description"].strip(), f.get("meets", "").strip(),
                           f.get("contact", "").strip(), g.user["id"]))
            execute("INSERT INTO group_members (group_id, user_id) VALUES (?, ?)", (gid, g.user["id"]))
            flash("Thanks! A moderator will add your group to the list soon.")
            return redirect(url_for("community.groups"))
    return render_template("community/group_new.html", form=f, KINDS=GROUP_KINDS)


@bp.route("/groups/<int:group_id>/join", methods=["POST"])
@verified_required
def join_group(group_id):
    if not query("SELECT 1 FROM groups WHERE id = ? AND status = 'approved'", (group_id,), one=True):
        abort(404)
    if request.form.get("leave"):
        execute("DELETE FROM group_members WHERE group_id = ? AND user_id = ?", (group_id, g.user["id"]))
        flash("You've left the group.")
    else:
        execute("INSERT OR IGNORE INTO group_members (group_id, user_id) VALUES (?, ?)",
                (group_id, g.user["id"]))
        flash("You've joined. Say hello at the next gathering.")
    return redirect(url_for("community.group", group_id=group_id))


# ----- Gatherings -----

@bp.route("/gatherings/")
def events():
    return render_template("community/events.html", events=upcoming_events())


@bp.route("/gatherings/<int:event_id>")
def event(event_id):
    e = query("SELECT e.*, gr.name AS group_name, u.full_name AS host FROM events e"
              " LEFT JOIN groups gr ON gr.id = e.group_id JOIN users u ON u.id = e.created_by"
              " WHERE e.id = ?", (event_id,), one=True)
    if not e or (e["status"] != "approved" and not can_moderate(g.user)
                 and (not g.user or g.user["id"] != e["created_by"])):
        abort(404)
    going = query("SELECT u.full_name, u.id FROM rsvps r JOIN users u ON u.id = r.user_id"
                  " WHERE r.event_id = ? ORDER BY r.created_at", (event_id,))
    me_going = bool(g.user) and any(x["id"] == g.user["id"] for x in going)
    return render_template("community/event.html", e=e, going=going, me_going=me_going)


@bp.route("/gatherings/new", methods=["GET", "POST"])
@verified_required
def new_event():
    f = request.form
    my_groups = query("SELECT gr.* FROM groups gr JOIN group_members m ON m.group_id = gr.id"
                      " WHERE m.user_id = ? AND gr.status = 'approved' ORDER BY gr.name",
                      (g.user["id"],))
    if request.method == "POST":
        starts = _parse_when(f.get("starts_at"))
        group_id = int(f.get("group_id") or 0) or None
        if group_id and group_id not in {x["id"] for x in my_groups}:
            group_id = None
        if not (f.get("title", "").strip() and f.get("description", "").strip()
                and f.get("location", "").strip() and starts):
            flash("A gathering needs a title, a description, a place and a date and time.")
        elif starts < datetime.now():
            flash("That time has already passed.")
        else:
            execute("INSERT INTO events (title, description, starts_at, location, group_id,"
                    " created_by) VALUES (?, ?, ?, ?, ?, ?)",
                    (f["title"].strip(), f["description"].strip(), f["starts_at"],
                     f["location"].strip(), group_id, g.user["id"]))
            flash("Thanks! Your gathering will be listed once a moderator approves it.")
            return redirect(url_for("community.events"))
    return render_template("community/event_new.html", form=f, my_groups=my_groups)


@bp.route("/gatherings/<int:event_id>/rsvp", methods=["POST"])
@verified_required
def rsvp(event_id):
    if not query("SELECT 1 FROM events WHERE id = ? AND status = 'approved'", (event_id,), one=True):
        abort(404)
    if request.form.get("cancel"):
        execute("DELETE FROM rsvps WHERE event_id = ? AND user_id = ?", (event_id, g.user["id"]))
        flash("Got it. Maybe next time.")
    else:
        execute("INSERT OR IGNORE INTO rsvps (event_id, user_id) VALUES (?, ?)",
                (event_id, g.user["id"]))
        flash("See you there! Bring a neighbor who hasn't been before.")
    return redirect(url_for("community.event", event_id=event_id))


@bp.route("/moderate/community", methods=["GET", "POST"])
@role_required("moderator")
def review():
    if request.method == "POST":
        table = {"group": "groups", "event": "events"}.get(request.form.get("type"))
        decision = request.form.get("decision")
        if not table or decision not in ("approved", "rejected"):
            abort(400)
        execute(f"UPDATE {table} SET status = ? WHERE id = ?",
                (decision, int(request.form.get("id", 0))))
        flash("Done.")
        return redirect(url_for("community.review"))
    pending_groups = query("SELECT gr.*, u.full_name FROM groups gr JOIN users u"
                           " ON u.id = gr.created_by WHERE gr.status = 'pending'")
    pending_events = query("SELECT e.*, u.full_name FROM events e JOIN users u"
                           " ON u.id = e.created_by WHERE e.status = 'pending' ORDER BY e.starts_at")
    return render_template("community/review.html", groups=pending_groups, events=pending_events,
                           KINDS=GROUP_KINDS)
