# Fargo Commons: the civic stack app

This folder is a working website for Fargo residents. It has four parts:

1. **Neighbors (the forum).** People join with their real name and street address. A volunteer moderator confirms they live here before they can post. Every post waits for a moderator to approve it. There are no likes, no follower counts and no algorithm: posts show up newest first.
2. **Local news.** Moderators add short news summaries, each with its source.
3. **Housing projects.** City staff post a project. Residents get 21 days to comment with a short form (support, oppose or mixed, which topics, what matters to them, what would make it better). After the window closes, staff publish three things: *what we heard*, *what changed*, and *what didn't change and why*.
4. **Permit clock.** A public page that loads the City of Fargo's permit spreadsheets and shows how each application is doing against a 60-day target.

It also has:

5. **Ask the city.** Residents ask questions; city staff answer in public under their own names. A clock shows how long every question has waited, against a 10-day goal.
6. **Groups and gatherings.** Block clubs, congregations, teams and volunteer crews can list themselves, and anyone can propose an in-person get-together that neighbors can say they'll attend.
7. **Honesty and grace built in.** News items are labelled (report, city announcement, public data, event, opinion) and need a source; corrections are public and permanent. Forum posts can say "how do you know?". Before a heated post is sent, the site offers a gentle pause to reread it (it never blocks). Housing comments can answer "what might a neighbor who disagrees be worried about?"
8. **City scorecard.** One public page that checks three promises: answering questions within 10 days, responding to housing comments within 14 days of the window closing, and deciding permits within 60 days.
9. **Neighbor directory.** An opt-in list of neighbors and what they're glad to help with (snow, rides, tools, translating and more). Neighbors can send each other short notes, checked by a moderator first.
10. **Launch tools** for starting in one neighborhood: invite codes, an allowed-streets list, named moderation rules with a public monthly report, official "city answer" posts and a printable QR-code sign-up flyer.

Every verified member gets one **daily digest**: a single page (and, once you set up email, a single email) with everything new from the last day. When they reach the bottom, they're done.

---

## Try it on your own computer

You need **Python 3.10 or newer**. On a Mac, open the Terminal app. On Windows, open "PowerShell". (If typing `python3 --version` shows a version number, you have it. If not, install it from [python.org/downloads](https://www.python.org/downloads/).)

Then copy and paste these lines one at a time.

**1. Go to this folder** (change the path to wherever you downloaded the project):

```
cd America-2.0-/civic-app
```

**2. Set up a private Python space for the app and install it** (one time only):

Mac or Linux:
```
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Windows:
```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

**3. Load sample people and posts, plus the real Fargo permit data:**

```
flask --app civic seed-demo
flask --app civic import-permits
```

**4. Start the site:**

```
flask --app civic run
```

Open **http://localhost:5000** in your web browser. Sign in with:

| Who | Email | Password |
|---|---|---|
| Admin (can do everything) | admin@example.org | demo-password-1 |
| Moderator | mod@example.org | demo-password-1 |
| City staff | staff@example.org | demo-password-1 |
| A resident | ana@example.org | demo-password-1 |

To stop the site, press **Ctrl + C** in the Terminal. Next time, you only need step 1, the `source .venv/bin/activate` line (or the Windows one), and step 4.

**Start fresh:** delete the `instance` folder inside `civic-app`. That holds the database.

---

## Who can do what

| Role | Can do |
|---|---|
| **Resident** (waiting) | Read news, housing projects and the permit clock. |
| **Resident** (verified) | Also read and write in the forum, comment on housing projects, get the daily digest. |
| **Moderator** | Also verify new residents, approve or hold posts and comments, send questions to the city, approve groups and gatherings, add news and publish corrections. A moderator can't approve their own posts. |
| **Staff** | City staff: post housing projects, write the "what we heard" response, answer "Ask the city" questions, post official city answers, upload permit data. |
| **Admin** | Everything, plus change anyone's role (under *Moderate → People and roles*). |

To create the real first admin account (instead of the demo one), run:

```
flask --app civic create-admin
```

It asks for your email, name, address and a password.

---

## Launching in one neighborhood (like Horace Mann)

Sign in as an admin and click **Settings**:

- **Pilot neighborhood name:** shown on the sign-up page and flyers.
- **Allowed streets:** one street per line (for example `8th St N`). Only addresses on those streets can sign up. Spelling is forgiving: "Eighth Street North" matches "8th St N".
- **Require an invite code:** turn on while you're bringing in founding members.

Then, under **Moderate**:

- **Invite codes:** make a batch (for example 25 founding-member codes). Each code works once, and founding members are marked as such.
- **Printable sign-up flyer:** a page with a QR code that phones can scan to reach the sign-up page, plus the invite code if you pick one. Print it for door hangers. (Set `SITE_URL` to your real web address first, so the QR code points to the live site.)
- **Holding a post:** moderators must pick which rule a post breaks and can add a kind note. The author sees both. The public **Moderation report** page (linked at the bottom of every page) shows monthly totals by rule, with no names or content.
- **City answers:** staff can tick "Post as an official city answer" on a post or reply. It's shown with a "City answer" label, their name and the date.

To rename the site (for example to "Horace Mann Neighbors"), set the `SITE_NAME` setting.

---

## Updating the permit clock

1. Download the latest export from the City of Fargo permit portal (the "issued permits" list or the "commercial plan reviews" list) as a CSV file.
2. Sign in as staff or admin, click **Staff**, and upload the file.

Uploading a newer file updates the records that are already there. You can also do it from the Terminal: `flask --app civic import-permits path/to/file.csv`.

**What the data can't tell us yet:** the issued-permits file doesn't include the date someone applied. Until it does, the app estimates it from the permit number (`2612-...` means filed in December 2026) and marks every estimate with an asterisk. If a future export has an "Application Date" column, the app uses it automatically. Reviews that have been open more than two years are shown separately, because most are probably records nobody closed.

---

## The daily digest email

Without email settings, the digest only appears on the site (the **Today** page). To see what the emails would say, run `flask --app civic send-digests`. It prints them instead of sending them.

To actually send emails you need an email-sending service (for example Postmark, Mailgun, Amazon SES or Brevo; several have free tiers). **That means creating an account, so I haven't done it.** Once you have one, it gives you four settings. Add them to the site's settings (see "Settings" below): `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD` and `MAIL_FROM`.

Each member gets at most one digest per day, even if the command runs twice.

---

## Putting it on the internet

**Nothing here has been put online, and no accounts have been created.** These are the steps when you're ready.

### Recommended: Render (about $7.25 a month)

[Render](https://render.com) runs the site for you and connects straight to this GitHub repository. The free plan isn't a good fit, because it doesn't keep saved files: the database would be wiped every time the site restarts. The paid setup is about $7 a month for the site plus $0.25 a month for 1 GB of storage ([Render pricing](https://render.com/pricing)).

1. Create a Render account and connect your GitHub.
2. Click **New → Blueprint** and choose this repository. Render reads `civic-app/render.yaml` and sets everything up, including a private secret key and a saved disk for the database.
3. When it finishes, Render gives you an address like `https://fargo-commons.onrender.com`.
4. In Render, open the site's **Shell** tab and run `flask --app civic create-admin` to make your admin account, then `flask --app civic import-permits` to load the permit data.
5. Optional: to send the digest every morning, add two secrets to the GitHub repository (*Settings → Secrets and variables → Actions*): `SITE_URL` (your Render address) and `DIGEST_TOKEN` (copy it from the site's Environment tab in Render). The included GitHub Action then calls the site each morning at 7 AM Fargo time.

### Free option for trying it out: PythonAnywhere

[PythonAnywhere](https://www.pythonanywhere.com) has a free plan that keeps your files, which is enough for a small pilot. The limits: one site, 512 MB of storage, you must click a button once a month to keep it running, and new free accounts can't schedule the daily digest ([free plan details](https://help.pythonanywhere.com/pages/FreeAccountsFeatures/)). Upload this folder, create a "Flask" web app pointing at `wsgi.py`, and run `pip install -r requirements.txt` in its console.

---

## Settings

The site reads these settings from the environment. All are optional when running on your own computer.

| Setting | What it does | Default |
|---|---|---|
| `SITE_NAME` | Name shown at the top | Fargo Commons |
| `CITY_NAME` | City name used in the text | Fargo |
| `PERMIT_TARGET_DAYS` | The permit clock target | 60 |
| `QUESTION_TARGET_DAYS` | The goal for answering "Ask the city" questions | 10 |
| `REPORT_TARGET_DAYS` | Days staff have to post "what we heard" after comments close | 14 |
| `SECRET_KEY` | Keeps sign-ins secure. Set a long random value when online. | Made automatically |
| `DATABASE_PATH` | Where the database file lives | `instance/civic.sqlite3` |
| `SITE_URL` | The site's public address, used in digest links | http://localhost:5000 |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `MAIL_FROM` | Email sending for the digest | Off |
| `DIGEST_TOKEN` | Password that lets the daily scheduler trigger the digest | Off |
| `SESSION_COOKIE_SECURE` | Set to `1` when the site uses https | Off |

---

## For developers

- Python + [Flask](https://flask.palletsprojects.com/), one SQLite database file, plain HTML templates. No JavaScript build step.
- Code is in `civic/`: `forum.py`, `news.py`, `projects.py`, `permits.py`, `digest.py`, `moderation.py`, `auth.py`, `ask.py` (Ask the city), `community.py` (groups and gatherings), `pilot.py` (launch tools), `grace.py` (posting nudges), `directory.py` (neighbor directory and notes), `scorecard.py` (city scorecard).
- Updating the app never wipes the data: new database columns are added automatically on startup. The database layout is `civic/schema.sql`.
- Run the tests: `pip install pytest` then `pytest -q tests`.
- Every form is protected against cross-site forgery, passwords are hashed, and user text is never rendered as HTML.
