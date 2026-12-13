"""Tools for launching in one neighborhood at a time.

* An allowed-streets list: only addresses on these streets can sign up.
* Invite codes, including codes for founding members.
* Named moderation rules, and a public monthly count of held posts by rule.
* A printable sign-up page with a QR code, for door hangers and flyers.
"""
import io
import re
import secrets
from collections import defaultdict

from flask import (Blueprint, abort, current_app, flash, g, redirect,
                   render_template, request, url_for)
from markupsafe import Markup

from .auth import role_required
from .db import execute, get_setting, query, set_setting

bp = Blueprint("pilot", __name__)

# The rules moderators use when they hold a post. Every hold names one,
# so the monthly report can show which rules are used and how often.
RULES = {
    "personal_attack": ("Attacks a person, not an idea",
                        "Disagree with decisions and ideas. Don't insult, mock or threaten neighbors."),
    "private_info": ("Shares private information",
                     "No home addresses, phone numbers, photos of private people or rumors about them."),
    "unverified_claim": ("States a rumor as fact",
                         "Say how you know. If you're not sure, say that, or ask a question instead."),
    "not_local": ("Not about life here",
                  "Keep it about our neighborhood and our city. National politics belongs elsewhere."),
    "selling": ("Advertising or selling",
                "No ads or sales pitches. Local events, free items and recommendations are welcome."),
    "duplicate": ("Already posted", "This was already covered in another post."),
    "other": ("Something else", "The moderator's note explains why."),
}

STREET_WORDS = {
    "street": "st", "avenue": "ave", "av": "ave", "boulevard": "blvd", "drive": "dr",
    "road": "rd", "lane": "ln", "court": "ct", "place": "pl", "parkway": "pkwy",
    "circle": "cir", "terrace": "ter", "north": "n", "south": "s", "east": "e", "west": "w",
    "first": "1", "second": "2", "third": "3", "fourth": "4", "fifth": "5", "sixth": "6",
    "seventh": "7", "eighth": "8", "ninth": "9", "tenth": "10",
}


def normalize_street(text):
    """'1312 Eighth Street South, Apt 2' -> '8 st s'. Drops the house number."""
    text = text.lower().split(",")[0]
    text = re.sub(r"[.#]", " ", text)
    words = text.split()
    if words and re.match(r"^\d+[a-z]?$", words[0]):
        words = words[1:]
    out = []
    for w in words:
        w = STREET_WORDS.get(w, w)
        w = re.sub(r"^(\d+)(st|nd|rd|th)$", r"\1", w)
        if w in ("apt", "unit", "suite"):
            break
        out.append(w)
    return " ".join(out)


def allowed_streets():
    return [s.strip() for s in get_setting("allowed_streets").splitlines() if s.strip()]


def street_allowed(address):
    """True if there's no list, or the address is on a listed street."""
    streets = allowed_streets()
    if not streets:
        return True
    street = normalize_street(address)
    return any(street == normalize_street("0 " + s) for s in streets)


def invite_required():
    return get_setting("require_invite") == "1"


def find_invite(code):
    code = (code or "").strip().upper()
    if not code:
        return None
    inv = query("SELECT * FROM invites WHERE code = ?", (code,), one=True)
    if inv and inv["uses"] < inv["max_uses"]:
        return inv
    return None


def use_invite(invite_id):
    execute("UPDATE invites SET uses = uses + 1 WHERE id = ?", (invite_id,))


def new_code():
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O or 1/I mix-ups
    return "".join(secrets.choice(alphabet) for _ in range(8))


@bp.app_template_global()
def pilot_area():
    return get_setting("pilot_area", "")


@bp.app_template_global()
def rule_label(key):
    return RULES.get(key, ("", ""))[0]


@bp.route("/moderate/settings", methods=["GET", "POST"])
@role_required("admin")
def settings():
    if request.method == "POST":
        set_setting("pilot_area", request.form.get("pilot_area", "").strip())
        set_setting("allowed_streets", request.form.get("allowed_streets", "").strip())
        set_setting("require_invite", "1" if request.form.get("require_invite") else "0")
        flash("Settings saved.")
        return redirect(url_for("pilot.settings"))
    return render_template("admin/settings.html", pilot_area=get_setting("pilot_area"),
                           allowed=get_setting("allowed_streets"), require_invite=invite_required())


@bp.route("/moderate/invites", methods=["GET", "POST"])
@role_required("admin")
def invites():
    if request.method == "POST":
        count = max(1, min(int(request.form.get("count") or 1), 200))
        uses = max(1, min(int(request.form.get("max_uses") or 1), 1000))
        founding = 1 if request.form.get("founding") else 0
        label = request.form.get("label", "").strip()
        for _ in range(count):
            execute("INSERT INTO invites (code, label, founding, max_uses, created_by)"
                    " VALUES (?, ?, ?, ?, ?)", (new_code(), label, founding, uses, g.user["id"]))
        flash(f"Made {count} invite code{'s' if count > 1 else ''}.")
        return redirect(url_for("pilot.invites"))
    rows = query("SELECT * FROM invites ORDER BY created_at DESC, id DESC")
    founders = query("SELECT COUNT(*) n FROM users WHERE founding_member = 1", one=True)["n"]
    return render_template("admin/invites.html", invites=rows, founders=founders)


def qr_svg(url):
    import segno
    buf = io.BytesIO()
    segno.make(url, error="m").save(buf, kind="svg", scale=8, border=2, xmldecl=False,
                                    svgns=True, dark="#1d2430")
    return Markup(buf.getvalue().decode())


@bp.route("/moderate/flyer")
@role_required("moderator")
def flyer():
    code = request.args.get("code", "").strip().upper()
    base = current_app.config["SITE_URL"].rstrip("/")
    url = base + url_for("auth.register") + (f"?invite={code}" if code else "")
    return render_template("flyer.html", url=url, code=code, qr=qr_svg(url))


@bp.route("/transparency")
def transparency():
    """Public monthly counts of held posts, by rule. No names, no content."""
    rows = query("SELECT strftime('%Y-%m', reviewed_at) AS month, status, hold_rule,"
                 " COUNT(*) AS n FROM posts WHERE reviewed_at IS NOT NULL"
                 " GROUP BY month, status, hold_rule ORDER BY month DESC")
    months = defaultdict(lambda: {"approved": 0, "held": 0, "rules": defaultdict(int)})
    for r in rows:
        m = months[r["month"]]
        if r["status"] == "approved":
            m["approved"] += r["n"]
        else:
            m["held"] += r["n"]
            m["rules"][r["hold_rule"] or "other"] += r["n"]
    users = query("SELECT strftime('%Y-%m', verified_at) AS month, status, COUNT(*) n FROM users"
                  " WHERE verified_at IS NOT NULL GROUP BY month, status")
    joins = defaultdict(dict)
    for r in users:
        joins[r["month"]][r["status"]] = r["n"]
    return render_template("transparency.html", months=dict(months), joins=joins, RULES=RULES)
