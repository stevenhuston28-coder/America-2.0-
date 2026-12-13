"""Commands you run in the terminal, like `flask --app civic create-admin`."""
from datetime import date, timedelta
from pathlib import Path

import click

from .db import execute, init_db, query


def register(app):
    @app.cli.command("init-db")
    def init_db_cmd():
        """Create the database tables (safe to run again)."""
        init_db()
        click.echo("Database ready.")

    @app.cli.command("create-admin")
    @click.option("--email", prompt=True)
    @click.option("--name", prompt="Full name")
    @click.option("--address", prompt="Street address")
    @click.password_option()
    def create_admin(email, name, address, password):
        """Make the first administrator account."""
        from .auth import create_user
        if query("SELECT 1 FROM users WHERE email = ?", (email.lower(),), one=True):
            execute("UPDATE users SET role='admin', status='verified' WHERE email = ?",
                    (email.lower(),))
            click.echo("That account already existed. It is now a verified admin.")
            return
        create_user(email, password, name, address, role="admin", status="verified")
        click.echo(f"Admin account created for {email}.")

    @app.cli.command("import-permits")
    @click.argument("paths", nargs=-1, type=click.Path(exists=True, dir_okay=False))
    def import_permits(paths):
        """Load one or more Fargo permit CSV exports."""
        from .permits import import_csv
        if not paths:
            default = Path(app.root_path).parent.parent / "fargo-dashboard" / "data"
            paths = sorted(str(p) for p in default.glob("*.csv"))
            if not paths:
                raise click.UsageError("Give the path to a CSV file.")
        for p in paths:
            kind, loaded, skipped = import_csv(Path(p).read_text(encoding="utf-8-sig"))
            click.echo(f"{Path(p).name}: {loaded} {kind} rows loaded, {skipped} skipped.")

    @app.cli.command("send-digests")
    def send_digests_cmd():
        """Send today's digest email to each member (once per day)."""
        from .digest import send_digests
        n = send_digests(out=click.echo)
        click.echo(f"{n} digest(s) handled.")

    @app.cli.command("seed-demo")
    def seed_demo():
        """Fill the site with sample people and posts so you can try it out."""
        seed(app)
        click.echo("Demo data added. Sign in as admin@example.org / demo-password-1")


DEMO_PASSWORD = "demo-password-1"


def seed(app):
    from .auth import create_user
    if query("SELECT 1 FROM users WHERE email = 'admin@example.org'", one=True):
        return
    people = [
        ("admin@example.org", "Avery Admin", "200 3rd St N", "Downtown", "admin", "verified"),
        ("mod@example.org", "Morgan Moderator", "1500 University Dr S", "Hawthorne", "moderator", "verified"),
        ("staff@example.org", "Sam Planner", "225 4th St N", "Downtown", "staff", "verified"),
        ("ana@example.org", "Ana Lindqvist", "1312 8th St S", "Hawthorne", "resident", "verified"),
        ("dev@example.org", "Dev Patel", "4510 32nd Ave S", "Southpointe", "resident", "verified"),
        ("ruth@example.org", "Ruth Olson", "1017 10th St N", "Roosevelt", "resident", "verified"),
        ("new@example.org", "Jordan Newcomer", "5429 49th Ave S", "Southpointe", "resident", "pending"),
    ]
    ids = {}
    for email, name, addr, hood, role, status in people:
        ids[email] = create_user(email, DEMO_PASSWORD, name, addr, hood, role, status)
    mod = ids["mod@example.org"]

    def post(who, title, body, parent=None, status="approved"):
        return execute(
            "INSERT INTO posts (user_id, parent_id, title, body, status, reviewed_by, reviewed_at)"
            " VALUES (?, ?, ?, ?, ?, ?, datetime('now'))",
            (ids[who], parent, title, body, status, mod if status == "approved" else None))

    p1 = post("ana@example.org", "Snow removal on 8th Street",
              "The plow skipped our block again after Tuesday's storm. Has anyone called the"
              " city line? I'd like to know if there's a schedule we can see.")
    post("ruth@example.org", "", "I called on Wednesday. They said side streets are done within"
         " 48 hours of the snow stopping. Ours was done Thursday.", parent=p1)
    post("dev@example.org", "Free kids' skate night at Island Park",
         "The rink is open Friday 6 to 8 pm with free skate rental. We'll bring cocoa.")
    execute("INSERT INTO posts (user_id, title, body) VALUES (?, ?, ?)",
            (ids["dev@example.org"], "Lost cat near Southpointe",
             "Grey tabby, answers to Pickles. Please text if you see him."))
    execute("INSERT INTO posts (user_id, title, body, status, reviewed_by, reviewed_at,"
            " hold_rule, moderator_note) VALUES (?, ?, ?, 'rejected', ?, datetime('now'), ?, ?)",
            (ids["dev@example.org"], "Heard the school is closing",
             "Someone told me the elementary school is closing next year.", mod,
             "unverified_claim", "Could you share where you heard this? Or post it as a question."))
    q = post("ana@example.org", "When will the 8th Street potholes be fixed?",
             "There are three deep ones between 12th and 13th Ave. Has anyone heard a date?")
    execute("INSERT INTO posts (user_id, parent_id, body, kind, status, reviewed_by, reviewed_at)"
            " VALUES (?, ?, ?, 'city_answer', 'approved', ?, datetime('now'))",
            (ids["staff@example.org"], q, "Thanks for flagging these. Street crews have 8th Street"
             " on next Tuesday's patching list, weather permitting.", mod))
    from datetime import datetime as _dt, timezone as _tz
    gid = execute("INSERT INTO groups (name, kind, description, meets, contact, created_by, status)"
                  " VALUES (?, ?, ?, ?, ?, ?, 'approved')",
                  ("8th Street Block Club", "block",
                   "Neighbors on 8th Street between 10th and 14th Ave. We shovel for each other,"
                   " swap tools and throw one block party a year.",
                   "Second Sunday, 4 pm, rotating porches", "", ids["ana@example.org"]))
    for who in ("ana@example.org", "ruth@example.org"):
        execute("INSERT INTO group_members (group_id, user_id) VALUES (?, ?)", (gid, ids[who]))
    soon = (_dt.now() + timedelta(days=3)).replace(hour=17, minute=30)
    eid = execute("INSERT INTO events (title, description, starts_at, location, group_id,"
                  " created_by, status) VALUES (?, ?, ?, ?, ?, ?, 'approved')",
                  ("Soup swap and sledding", "Bring a pot of soup (or just a bowl). Kids sled,"
                   " grown-ups talk. Newcomers especially welcome.",
                   soon.strftime("%Y-%m-%dT%H:%M"), "Horace Mann Park warming house", gid,
                   ids["ana@example.org"]))
    execute("INSERT INTO rsvps (event_id, user_id) VALUES (?, ?)", (eid, ids["ruth@example.org"]))
    def ask(who, topic, title, body, days_ago, answer=None, took=None):
        approved = (_dt.now(_tz.utc).replace(tzinfo=None) - timedelta(days=days_ago)).strftime("%Y-%m-%d %H:%M:%S")
        answered = ((_dt.now(_tz.utc).replace(tzinfo=None) - timedelta(days=days_ago - took)).strftime("%Y-%m-%d %H:%M:%S")
                    if answer else None)
        execute("INSERT INTO questions (user_id, topic, title, body, status, approved_at, answer,"
                " answered_by, answered_at, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (ids[who], topic, title, body, "answered" if answer else "open", approved,
                 answer or "", ids["staff@example.org"] if answer else None, answered, approved))

    ask("ruth@example.org", "parks", "Will the Horace Mann rink be flooded this winter?",
        "Last year it opened in late January. Families are asking.", 9,
        "Yes. Parks crews plan to flood it the week of December 15, once nights stay below"
        " 10 degrees. We'll post here if the weather delays it.", 4)
    ask("dev@example.org", "streets", "Why was 10th Street plowed before 8th Street?",
        "8th has the school bus route.", 13)
    ask("ana@example.org", "housing", "How are income-restricted units checked each year?",
        "For projects like Hawthorne Commons, who makes sure the rents stay affordable?", 3)
    for who, bio, helps, langs in [
        ("ruth@example.org", "Retired nurse, 30 years on 10th Street. Usually out with the dog around 7.",
         "rides,visits,forms", "English, Norwegian"),
        ("ana@example.org", "Grad student at NDSU. I have a snowblower and too much free time in January.",
         "snow,tech,tutoring", "English, Spanish"),
    ]:
        execute("UPDATE users SET bio = ?, helps_with = ?, languages = ?, in_directory = 1"
                " WHERE id = ?", (bio, helps, langs, ids[who]))
    from .db import set_setting
    set_setting("pilot_area", "Horace Mann")
    for code in ("FOUND3R1", "FOUND3R2", "FOUND3R3"):
        execute("INSERT INTO invites (code, label, founding) VALUES (?, 'Founding members', 1)",
                (code,))

    staff = ids["staff@example.org"]
    for title, summary, src, url in [
        ("City Commission meets Monday on downtown parking",
         "Commissioners will vote on changing two downtown lots to two-hour parking. Public"
         " comment is open at the start of the meeting.", "City of Fargo", "https://fargond.gov"),
        ("New permits show 42-unit apartment building approved in south Fargo",
         "Permit data shows two 42-unit residential permits issued this fall.", "Permit clock", ""),
    ]:
        execute("INSERT INTO news (title, summary, source_name, source_url, author_id, label)"
                " VALUES (?, ?, ?, ?, ?, ?)", (title, summary, src, url, mod,
                                               "official" if url else "data"))

    today = date.today()

    def project(name, addr, homes, desc, opens):
        return execute(
            "INSERT INTO projects (name, address, homes, description, comment_opens,"
            " comment_closes, created_by) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (name, addr, homes, desc, opens.isoformat(),
             (opens + timedelta(days=21)).isoformat(), staff))

    open_p = project("Hawthorne Commons", "1400 9th St S", 24,
                     "A three-story building with 24 apartments, six of them income-restricted,"
                     " on a lot that is now a parking area.", today - timedelta(days=6))
    closed_p = project("Roosevelt Rowhomes", "1100 10th St N", 8,
                       "Eight two-story rowhomes replacing a vacant duplex.",
                       today - timedelta(days=30))
    project("Southpointe Senior Housing", "4600 32nd Ave S", 60,
            "A 60-unit senior apartment building.", today + timedelta(days=5))

    def comment(pid, who, stance, topics, concern, suggestion=""):
        execute("INSERT INTO project_comments (project_id, user_id, stance, topics, concern,"
                " suggestion, status, reviewed_by, reviewed_at)"
                " VALUES (?, ?, ?, ?, ?, ?, 'approved', ?, datetime('now'))",
                (pid, ids[who], stance, topics, concern, suggestion, mod))

    comment(open_p, "ana@example.org", "support", "affordability",
            "We need more homes people can afford near the university.",
            "Keep the income-restricted units for at least 30 years.")
    comment(open_p, "ruth@example.org", "mixed", "traffic,design",
            "I like the homes, but 9th Street is already tight for parking.",
            "Could the building include more off-street parking or a car-share spot?")
    comment(closed_p, "ruth@example.org", "support", "design",
            "These look like they fit the neighborhood.")
    comment(closed_p, "dev@example.org", "mixed", "environment,construction",
            "Please save the two big elm trees on the lot.")
    execute("UPDATE projects SET report_heard = ?, report_changed = ?, report_not_changed = ?,"
            " report_posted_at = datetime('now'), report_posted_by = ? WHERE id = ?",
            ("Two residents commented. Both liked the design. One asked us to keep the two"
             " mature elm trees on the lot.",
             "The builder moved the east rowhome 12 feet so the larger elm can stay.",
             "The smaller elm is diseased and will still be removed. The city forester"
             " confirmed it can't be saved; a replacement tree will be planted.",
             staff, closed_p))
