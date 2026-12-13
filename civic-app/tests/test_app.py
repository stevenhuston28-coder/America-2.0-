from datetime import date, timedelta

from conftest import login

from civic.db import execute, query


def test_public_pages_load(client):
    for url in ["/", "/about", "/news/", "/projects/", "/permits/", "/permits/about"]:
        assert client.get(url).status_code == 200, url


def test_forum_requires_verified_resident(client):
    assert client.get("/forum/").status_code == 302
    client.post("/join", data={"full_name": "New Person", "email": "n@x.org",
                               "street_address": "10 Elm St", "password": "longpassword",
                               "pledge": "1"})
    r = client.get("/forum/", follow_redirects=True)
    assert b"moderator needs to verify" in r.data


def test_signup_requires_real_name_and_pledge(client):
    r = client.post("/join", data={"full_name": "Cher", "email": "c@x.org",
                                   "street_address": "10 Elm St", "password": "longpassword"},
                    follow_redirects=True)
    assert b"real first and last name" in r.data
    assert b"community pledge" in r.data


def test_post_waits_for_moderator(app, client):
    login(client, "res@x.org")
    client.post("/forum/new", data={"title": "Hello", "body": "Hi neighbors"})
    assert b"Hi neighbors" not in client.get("/forum/").data
    with app.app_context():
        pid = query("SELECT id FROM posts", one=True)["id"]
    client.post("/signout")
    login(client, "mod@x.org")
    assert b"Hi neighbors" in client.get("/moderate/").data
    client.post(f"/moderate/post/{pid}", data={"decision": "approved"})
    assert b"Hello" in client.get("/forum/").data


def test_moderator_cannot_approve_own_post(app, client):
    login(client, "mod@x.org")
    client.post("/forum/new", data={"title": "Mine", "body": "Own post"})
    with app.app_context():
        pid = query("SELECT id FROM posts", one=True)["id"]
    client.post(f"/moderate/post/{pid}", data={"decision": "approved"})
    with app.app_context():
        assert query("SELECT status FROM posts WHERE id=?", (pid,), one=True)["status"] == "pending"


def test_resident_cannot_moderate(client):
    login(client, "res@x.org")
    assert client.get("/moderate/").status_code == 403


def _project(app, opens):
    with app.app_context():
        return execute("INSERT INTO projects (name, address, description, comment_opens,"
                       " comment_closes) VALUES ('P', 'A', 'D', ?, ?)",
                       (opens.isoformat(), (opens + timedelta(days=21)).isoformat()))


def test_staff_creates_project_with_21_day_window(app, client):
    login(client, "staff@x.org")
    client.post("/projects/new", data={"name": "Elm Flats", "address": "5 Elm", "homes": "12",
                                       "description": "Apartments", "comment_opens": "2027-01-01"})
    with app.app_context():
        p = query("SELECT * FROM projects", one=True)
    assert p["comment_closes"] == "2027-01-22"


def test_comment_only_while_open_and_once(app, client):
    pid = _project(app, date.today() - timedelta(days=3))
    login(client, "res@x.org")
    data = {"stance": "mixed", "topics": ["traffic"], "concern": "Parking"}
    client.post(f"/projects/{pid}/comment", data=data)
    client.post(f"/projects/{pid}/comment", data=data)
    with app.app_context():
        assert query("SELECT COUNT(*) n FROM project_comments", one=True)["n"] == 1
    closed = _project(app, date.today() - timedelta(days=40))
    client.post(f"/projects/{closed}/comment", data=data)
    with app.app_context():
        assert query("SELECT COUNT(*) n FROM project_comments WHERE project_id=?",
                     (closed,), one=True)["n"] == 0


def test_report_only_after_close_and_needs_all_three_parts(app, client):
    open_p = _project(app, date.today() - timedelta(days=3))
    closed = _project(app, date.today() - timedelta(days=30))
    login(client, "staff@x.org")
    parts = {"heard": "h", "changed": "c", "not_changed": "n"}
    client.post(f"/projects/{open_p}/report", data=parts)
    client.post(f"/projects/{closed}/report", data={"heard": "h", "changed": "c"})
    with app.app_context():
        assert query("SELECT COUNT(*) n FROM projects WHERE report_posted_at IS NOT NULL",
                     one=True)["n"] == 0
    client.post(f"/projects/{closed}/report", data=parts)
    r = client.get(f"/projects/{closed}")
    assert b"What didn&#39;t change, and why" in r.data or b"What didn't change, and why" in r.data


ISSUED = """Permit Number,Type,Parcel Number,Address,Date Issued,Contractors,Valuation,Work Class,Units
2610-0001-NEW,New Building,1,10 Oak St,12/01/2026,,0,IND,42
2612-0002-MEC,Mechanical,2,11 Oak St,12/11/2026,,0,IHT,0
"""
REVIEWS = """Project,Address,Filed,Type,Description,Inspections,Planning,Engineering,Health,Fire
2612-0310-REN,1212 36 St S,12/01/26,Remodel / Repair,Remodel,Pending,Pending,Pending,N/A,Pending
2601-0001-NEWC,1 Old St,01/02/26,New Building,Old one,Pending,Approved,Pending,N/A,Pending
1909-0819-NEWC,1113 University Dr N,09/26/19,New Building,Stale,Pending,Pending,Pending,N/A,Pending
"""


def test_permit_import_and_clock(app):
    from civic.permits import clock, import_csv, summarize
    with app.app_context():
        assert import_csv(ISSUED)[:2] == ("issued", 2)
        assert import_csv(REVIEWS)[:2] == ("review", 3)
        assert import_csv(REVIEWS)[1] == 3  # re-import updates, doesn't duplicate
        assert query("SELECT COUNT(*) n FROM permits", one=True)["n"] == 5
        big = query("SELECT * FROM permits WHERE permit_number='2610-0001-NEW'", one=True)
        assert big["applied_on"] == "2026-10-15" and big["applied_is_estimate"] == 1
        assert clock(big, 60) == (47, "at_risk")
        same_month = query("SELECT * FROM permits WHERE permit_number='2612-0002-MEC'", one=True)
        assert same_month["applied_on"] == "2026-12-11"
        old = query("SELECT * FROM permits WHERE permit_number='1909-0819-NEWC'", one=True)
        assert clock(old, 60, date(2026, 12, 12))[1] == "stale"
        s = summarize(date(2026, 12, 12))
        assert s["reviews"]["stale"] == 1 and s["issued"]["homes"] == 42


def test_import_rejects_unknown_csv(app):
    import pytest
    from civic.permits import import_csv
    with app.app_context(), pytest.raises(ValueError):
        import_csv("a,b\n1,2\n")


def test_digest_sends_once_per_day(app):
    from civic.digest import send_digests
    out = []
    with app.app_context():
        assert send_digests(out=out.append) == 3
        assert send_digests(out=out.append) == 0
    assert "Good morning, Rae." in "".join(out)


def test_csrf_blocks_forged_posts(tmp_path):
    from civic import create_app
    app = create_app({"TESTING": True, "DATABASE": str(tmp_path / "c.db"), "SECRET_KEY": "x"})
    r = app.test_client().post("/signin", data={"email": "a", "password": "b"})
    assert r.status_code == 400


def test_digest_send_endpoint_needs_token(app):
    app.config["DIGEST_TOKEN"] = "s3cret"
    c = app.test_client()
    assert c.post("/digest/send").status_code == 403
    assert c.post("/digest/send", headers={"Authorization": "Bearer nope"}).status_code == 403
    r = c.post("/digest/send", headers={"Authorization": "Bearer s3cret"})
    assert r.get_json() == {"handled": 3}


def test_normalize_street():
    from civic.pilot import normalize_street
    assert normalize_street("1312 Eighth Street North, Apt 2") == "8 st n"
    assert normalize_street("1312 8th St. N") == "8 st n"
    assert normalize_street("0 8 St N") == "8 st n"


def test_allowed_streets_and_invites(app, client):
    from civic.db import set_setting
    with app.app_context():
        set_setting("allowed_streets", "8th St N\n10th Ave N")
        set_setting("require_invite", "1")
        execute("INSERT INTO invites (code, founding, max_uses) VALUES ('ABCD2345', 1, 1)")
    base = {"full_name": "Pat Pilot", "email": "p@x.org", "password": "longpassword", "pledge": "1"}
    r = client.post("/join", data=dict(base, street_address="5 Elm St", invite="ABCD2345"),
                    follow_redirects=True)
    assert b"only open to residents" in r.data
    r = client.post("/join", data=dict(base, street_address="1010 Eighth Street North"),
                    follow_redirects=True)
    assert b"need an invite code" in r.data
    client.post("/join", data=dict(base, street_address="1010 Eighth Street North",
                                   invite="abcd2345"))
    with app.app_context():
        u = query("SELECT * FROM users WHERE email='p@x.org'", one=True)
        assert u["founding_member"] == 1 and u["status"] == "pending"
        assert query("SELECT uses FROM invites", one=True)["uses"] == 1
    client.post("/signout")
    r = client.post("/join", data=dict(base, email="q@x.org", street_address="1 8th St N",
                                       invite="ABCD2345"), follow_redirects=True)
    assert b"already been used" in r.data


def test_hold_needs_rule_and_shows_in_report(app, client):
    login(client, "res@x.org")
    client.post("/forum/new", data={"title": "Rumor", "body": "I heard..."})
    with app.app_context():
        pid = query("SELECT id FROM posts", one=True)["id"]
    client.post("/signout")
    login(client, "mod@x.org")
    client.post(f"/moderate/post/{pid}", data={"decision": "rejected"})
    with app.app_context():
        assert query("SELECT status FROM posts", one=True)["status"] == "pending"
    client.post(f"/moderate/post/{pid}", data={"decision": "rejected", "rule": "unverified_claim",
                                               "note": "Can you say where you heard it?"})
    r = client.get("/transparency")
    assert b"States a rumor as fact" in r.data and b"I heard" not in r.data


def test_city_answer_only_for_staff(app, client):
    login(client, "res@x.org")
    client.post("/forum/new", data={"title": "Q", "body": "b", "city_answer": "1"})
    client.post("/signout")
    login(client, "staff@x.org")
    client.post("/forum/new", data={"title": "A", "body": "b", "city_answer": "1"})
    with app.app_context():
        kinds = [r["kind"] for r in query("SELECT kind FROM posts ORDER BY id")]
    assert kinds == ["post", "city_answer"]


def test_flyer_has_qr_and_code(app, client):
    login(client, "mod@x.org")
    r = client.get("/moderate/flyer?code=ABCD2345")
    assert b"<svg" in r.data and b"invite=ABCD2345" in r.data


def test_old_database_gets_new_columns(tmp_path):
    import sqlite3
    from civic import create_app
    db = tmp_path / "old.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE posts (id INTEGER PRIMARY KEY, user_id INTEGER, parent_id INTEGER,"
                " title TEXT, body TEXT, status TEXT, reviewed_by INTEGER, reviewed_at TEXT,"
                " moderator_note TEXT, created_at TEXT)")
    con.commit()
    con.close()
    create_app({"TESTING": True, "DATABASE": str(db), "SECRET_KEY": "x"})
    cols = {r[1] for r in sqlite3.connect(db).execute("PRAGMA table_info(posts)")}
    assert {"kind", "hold_rule"} <= cols


def test_news_needs_source_and_corrections_are_public(app, client):
    login(client, "mod@x.org")
    client.post("/news/new", data={"title": "T", "summary": "S", "label": "report"})
    with app.app_context():
        assert query("SELECT COUNT(*) n FROM news", one=True)["n"] == 0
    client.post("/news/new", data={"title": "Rink opens", "summary": "S", "label": "event"})
    client.post("/news/new", data={"title": "Budget", "summary": "S", "label": "official",
                                   "source_name": "City of Fargo"})
    with app.app_context():
        nid = query("SELECT id FROM news WHERE title='Budget'", one=True)["id"]
    client.post(f"/news/{nid}/correct", data={"body": "The vote is Tuesday, not Monday."})
    assert b"not Monday" in client.get(f"/news/{nid}").data
    assert b"not Monday" in client.get("/news/corrections").data
    assert b"Corrected" in client.get("/news/").data
    r = client.get("/news/?label=event")
    assert b"Rink opens" in r.data and b"Budget" not in r.data


def test_forum_post_keeps_how_you_know(app, client):
    login(client, "res@x.org")
    client.post("/forum/new", data={"title": "Ice", "body": "Rink is open",
                                    "source_note": "I skated there today"})
    with app.app_context():
        assert query("SELECT source_note FROM posts", one=True)["source_note"] == "I skated there today"


def test_groups_and_gatherings(app, client):
    login(client, "res@x.org")
    client.post("/groups/new", data={"name": "Elm Block Club", "kind": "block",
                                     "description": "Neighbors on Elm"})
    soon = (date.today() + timedelta(days=2)).isoformat() + "T18:00"
    client.post("/gatherings/new", data={"title": "Chili night", "description": "Bring a dish",
                                         "location": "Park shelter", "starts_at": soon})
    client.post("/gatherings/new", data={"title": "Past", "description": "x", "location": "y",
                                         "starts_at": "2020-01-01T10:00"})
    assert b"Chili night" not in client.get("/gatherings/").data  # waits for a moderator
    with app.app_context():
        assert query("SELECT COUNT(*) n FROM events", one=True)["n"] == 1
        gid = query("SELECT id FROM groups", one=True)["id"]
        eid = query("SELECT id FROM events", one=True)["id"]
    client.post("/signout")
    login(client, "mod@x.org")
    client.post("/moderate/community", data={"type": "group", "id": gid, "decision": "approved"})
    client.post("/moderate/community", data={"type": "event", "id": eid, "decision": "approved"})
    client.post(f"/gatherings/{eid}/rsvp")
    client.post(f"/gatherings/{eid}/rsvp")
    client.post(f"/groups/{gid}/join")
    assert b"1 going" in client.get("/gatherings/").data
    assert b"2 members" in client.get("/groups/").data
    from civic.digest import build_digest
    with app.app_context():
        assert [e["title"] for e in build_digest(None)["events"]] == ["Chili night"]


def test_ask_the_city_clock(app, client):
    login(client, "res@x.org")
    client.post("/ask/new", data={"topic": "parks", "title": "When does the rink open",
                                  "body": "Kids are asking"})
    assert b"When does the rink open" not in client.get("/ask/").data.split(b"Waiting, oldest")[1]
    with app.app_context():
        qid = query("SELECT id, title FROM questions", one=True)
        assert qid["title"].endswith("?")
        qid = qid["id"]
    client.post("/signout")
    login(client, "mod@x.org")
    client.post(f"/ask/{qid}/review", data={"decision": "open"})
    with app.app_context():
        execute("UPDATE questions SET approved_at = datetime('now', '-12 days') WHERE id = ?", (qid,))
    client.post("/signout")
    r = client.get("/ask/")
    assert b"waiting 12 days" in r.data
    login(client, "res@x.org")
    client.post(f"/ask/{qid}/answer", data={"answer": "Soon"})  # residents can't answer
    client.post("/signout")
    login(client, "staff@x.org")
    client.post(f"/ask/{qid}/answer", data={"answer": "December 15."})
    r = client.get(f"/ask/{qid}")
    assert b"December 15." in r.data and b"answered in 12 days" in r.data and b"Stef Staff" in r.data
    from civic.ask import stats
    with app.app_context():
        s = stats()
        assert s["answered"] == 1 and s["within_target_pct"] == 0


def test_demo_seed_runs_and_pages_render(tmp_path):
    from civic import create_app
    from civic.cli import seed
    app = create_app({"TESTING": True, "SKIP_CSRF": True,
                      "DATABASE": str(tmp_path / "demo.db"), "SECRET_KEY": "x"})
    with app.app_context():
        seed(app)
    c = app.test_client()
    c.post("/signin", data={"email": "admin@example.org", "password": "demo-password-1"})
    for url in ["/", "/digest/", "/forum/", "/ask/", "/ask/1", "/gatherings/", "/groups/",
                "/projects/", "/projects/1", "/projects/2", "/news/", "/moderate/",
                "/moderate/community", "/transparency", "/moderate/invites"]:
        assert c.get(url).status_code == 200, url


def test_grace_nudge_pauses_but_does_not_block(app, client):
    from civic.grace import check
    assert check("The council made a bad call on parking.") == []
    assert check("These idiots on the council") and check("THIS IS VERY VERY BAD")
    login(client, "res@x.org")
    r = client.post("/forum/new", data={"title": "Council", "body": "They are idiots"})
    assert b"take a second look" in r.data and b"They are idiots" in r.data
    with app.app_context():
        assert query("SELECT COUNT(*) n FROM posts", one=True)["n"] == 0
    client.post("/forum/new", data={"title": "Council", "body": "They are idiots",
                                    "send_anyway": "1"})
    with app.app_context():
        assert query("SELECT status FROM posts", one=True)["status"] == "pending"


def test_project_comment_other_side(app, client):
    pid = _project(app, date.today() - timedelta(days=1))
    login(client, "res@x.org")
    client.post(f"/projects/{pid}/comment", data={"stance": "support", "concern": "Homes",
                                                  "other_side": "Parking on my street"})
    with app.app_context():
        assert query("SELECT other_side FROM project_comments", one=True)["other_side"] == "Parking on my street"


def test_reply_nudge_keeps_draft(app, client):
    with app.app_context():
        uid = query("SELECT id FROM users WHERE email='res@x.org'", one=True)["id"]
        pid = execute("INSERT INTO posts (user_id, title, body, status) VALUES (?, 'T', 'B', 'approved')", (uid,))
    login(client, "res@x.org")
    r = client.post(f"/forum/{pid}/reply", data={"body": "you people never listen"})
    assert b"take a second look" in r.data and b"you people never listen" in r.data


def test_delete_account_erases_personal_details(app, client):
    login(client, "res@x.org")
    client.post("/forum/new", data={"title": "Hi", "body": "Hello all"})
    client.post("/account/delete", data={"password": "wrong"})
    with app.app_context():
        assert query("SELECT status FROM users WHERE email='res@x.org'", one=True)
    client.post("/account/delete", data={"password": "password123", "remove_content": "1"})
    with app.app_context():
        u = query("SELECT * FROM users WHERE full_name='Former member'", one=True)
        assert u["status"] == "deleted" and u["street_address"] == "" and "res@x.org" not in u["email"]
        assert query("SELECT COUNT(*) n FROM posts", one=True)["n"] == 0  # pending posts removed
    assert login(client, "res@x.org").status_code == 200  # can't sign in again
    assert client.get("/account").status_code == 302


def test_admin_password_reset_and_change(app, client):
    from civic.auth import create_user
    import re
    with app.app_context():
        create_user("boss@x.org", "password123", "Ada Admin", "1 A St", role="admin", status="verified")
        uid = query("SELECT id FROM users WHERE email='res@x.org'", one=True)["id"]
    login(client, "boss@x.org")
    r = client.post("/moderate/people", data={"user_id": uid, "reset_password": "1"},
                    follow_redirects=True)
    temp = re.search(rb"Temporary password: ([0-9a-f-]+)", r.data).group(1).decode()
    client.post("/signout")
    r = client.post("/signin", data={"email": "res@x.org", "password": temp})
    assert r.status_code == 302
    client.post("/account/password", data={"current": temp, "new": "brand-new-password"})
    client.post("/signout")
    assert client.post("/signin", data={"email": "res@x.org",
                                         "password": "brand-new-password"}).status_code == 302


def test_directory_opt_in_and_moderated_notes(app, client):
    from civic.auth import create_user
    with app.app_context():
        create_user("sam@x.org", "password123", "Sam Shovel", "4 Main St", status="verified")
    login(client, "sam@x.org")
    client.post("/neighbors/me", data={"in_directory": "1", "bio": "Have a snowblower",
                                       "helps_with": ["snow", "bogus"]})
    client.post("/signout")
    login(client, "res@x.org")
    r = client.get("/neighbors/?help=snow")
    assert b"Sam Shovel" in r.data and b"Shoveling snow" in r.data
    assert b"<h3>Rae Resident" not in client.get("/neighbors/").data  # not opted in
    with app.app_context():
        sam = query("SELECT id FROM users WHERE email='sam@x.org'", one=True)["id"]
    client.post(f"/neighbors/{sam}/contact", data={"body": "Could you help Saturday?"})
    client.post("/signout")
    login(client, "sam@x.org")
    assert b"Could you help" not in client.get("/neighbors/inbox").data
    client.post("/signout")
    login(client, "mod@x.org")
    with app.app_context():
        nid = query("SELECT id FROM messages", one=True)["id"]
    client.post(f"/moderate/note/{nid}", data={"decision": "approved"})
    client.post("/signout")
    login(client, "sam@x.org")
    assert b"Directory (1)" in client.get("/").data
    r = client.get("/neighbors/inbox")
    assert b"Could you help" in r.data and b"res@x.org" in r.data
    assert b"Directory (1)" not in client.get("/").data


def test_scorecard(app, client):
    from civic.scorecard import grade, project_responses
    assert grade(None) is None and grade(95) == "Keeping its promise" and grade(50) == "Falling behind"
    on_time = _project(app, date.today() - timedelta(days=40))   # closed 19 days ago
    late = _project(app, date.today() - timedelta(days=60))      # closed 39 days ago
    _project(app, date.today() - timedelta(days=30))             # closed 9 days ago, waiting
    with app.app_context():
        execute("UPDATE projects SET report_posted_at = date('now', '-15 days') WHERE id = ?", (on_time,))
        execute("UPDATE projects SET report_posted_at = date('now', '-1 days') WHERE id = ?", (late,))
        p = project_responses()
    assert p["responded"] == 2 and p["within_target_pct"] == 50 and len(p["waiting"]) == 1
    assert p["overdue"] == 0
    assert client.get("/scorecard").status_code == 200


def test_kept_pct_counts_overdue_as_missed():
    from civic.scorecard import kept_pct
    assert kept_pct(1, 100, 1) == 50
    assert kept_pct(0, None, 0) is None
    assert kept_pct(4, 75, 0) == 75


def test_signin_slows_password_guessing(client):
    for _ in range(10):
        client.post("/signin", data={"email": "res@x.org", "password": "guess"})
    r = client.post("/signin", data={"email": "res@x.org", "password": "password123"})
    assert r.status_code == 429
