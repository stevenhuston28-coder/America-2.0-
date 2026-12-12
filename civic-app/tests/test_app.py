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
