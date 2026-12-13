"""Local news: short items written or approved by moderators.

Every item has a source and a label saying what kind of item it is, so
readers can tell a city announcement from a report or an opinion. Mistakes
are fixed in public: corrections are shown on the item and on one page.
"""
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from .auth import role_required
from .db import execute, query

bp = Blueprint("news", __name__, url_prefix="/news")

LABELS = {
    "report": ("Reported", "What a news outlet or our volunteers found out, with the source linked."),
    "official": ("City announcement", "Comes straight from the City of Fargo or another public agency."),
    "data": ("From public data", "Based on public records, like the permit data on this site."),
    "event": ("Community event", "Something happening that neighbors can go to."),
    "opinion": ("Opinion", "One person's view, labelled so it isn't mistaken for news."),
}

ITEM_SQL = ("SELECT n.*, u.full_name AS author,"
            " (SELECT COUNT(*) FROM corrections c WHERE c.news_id = n.id) AS n_corrections"
            " FROM news n LEFT JOIN users u ON u.id = n.author_id")


@bp.app_template_global()
def news_label(key):
    return LABELS.get(key, LABELS["report"])[0]


@bp.route("/")
def index():
    label = request.args.get("label", "")
    if label in LABELS:
        items = query(ITEM_SQL + " WHERE n.label = ? ORDER BY n.published_at DESC LIMIT 100",
                      (label,))
    else:
        label = ""
        items = query(ITEM_SQL + " ORDER BY n.published_at DESC LIMIT 100")
    return render_template("news/index.html", items=items, LABELS=LABELS, label=label)


@bp.route("/<int:item_id>")
def show(item_id):
    item = query(ITEM_SQL + " WHERE n.id = ?", (item_id,), one=True)
    if not item:
        abort(404)
    corrections = query("SELECT c.*, u.full_name FROM corrections c LEFT JOIN users u"
                        " ON u.id = c.author_id WHERE news_id = ? ORDER BY c.created_at",
                        (item_id,))
    return render_template("news/show.html", item=item, corrections=corrections, LABELS=LABELS)


@bp.route("/new", methods=["GET", "POST"])
@role_required("moderator")
def new():
    f = request.form
    if request.method == "POST":
        url = f.get("source_url", "").strip()
        label = f.get("label", "report")
        if not f.get("title", "").strip() or not f.get("summary", "").strip():
            flash("A news item needs a headline and a summary.")
        elif label not in LABELS:
            flash("Choose what kind of item this is.")
        elif url and not url.startswith(("http://", "https://")):
            flash("The source link should start with http:// or https://")
        elif label in ("report", "official", "data") and not (url or f.get("source_name", "").strip()):
            flash("News needs a source. Add where this came from.")
        else:
            execute("INSERT INTO news (title, summary, source_name, source_url, author_id, label)"
                    " VALUES (?, ?, ?, ?, ?, ?)",
                    (f["title"].strip(), f["summary"].strip(), f.get("source_name", "").strip(),
                     url, g.user["id"], label))
            flash("Published. It will appear in tomorrow's digest.")
            return redirect(url_for("news.index"))
    return render_template("news/new.html", form=f, LABELS=LABELS)


@bp.route("/<int:item_id>/correct", methods=["POST"])
@role_required("moderator")
def correct(item_id):
    if not query("SELECT 1 FROM news WHERE id = ?", (item_id,), one=True):
        abort(404)
    body = request.form.get("body", "").strip()
    if not body:
        flash("Write what was wrong and what's right.")
    else:
        execute("INSERT INTO corrections (news_id, body, author_id) VALUES (?, ?, ?)",
                (item_id, body, g.user["id"]))
        flash("Correction published. It's shown on the item and on the corrections page.")
    return redirect(url_for("news.show", item_id=item_id))


@bp.route("/corrections")
def corrections():
    rows = query("SELECT c.*, n.title, u.full_name FROM corrections c JOIN news n"
                 " ON n.id = c.news_id LEFT JOIN users u ON u.id = c.author_id"
                 " ORDER BY c.created_at DESC")
    return render_template("news/corrections.html", rows=rows)
