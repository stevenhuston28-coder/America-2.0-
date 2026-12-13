# Putting Fargo Commons online with PythonAnywhere (free)

This takes about 20 minutes. You'll copy and paste a few lines; you don't need to understand them. When you're done, the site will be at **https://YOURUSERNAME.pythonanywhere.com**.

**Before you start:** merge the pull request on GitHub (open [PR 1](https://github.com/stevenhuston28-coder/America-2.0-/pull/1), click **Merge pull request**, then **Confirm merge**). That puts the app on the main branch, which is what these steps download.

---

## 1. Create your free account

1. Go to [pythonanywhere.com](https://www.pythonanywhere.com) and click **Pricing & signup**, then **Create a Beginner account**.
2. Pick your **username carefully**: it becomes part of the web address. For example, `hmneighbors` gives you `hmneighbors.pythonanywhere.com`.
3. Confirm your email address when their email arrives.

## 2. Download the app and install it

1. In PythonAnywhere, click **Consoles** at the top, then **Bash**. A black window with a `$` prompt opens.
2. Copy and paste these lines **one at a time**, pressing Enter after each. Some take a minute; wait for the `$` to come back.

```
git clone https://github.com/stevenhuston28-coder/America-2.0-.git
```
```
mkvirtualenv civic --python=/usr/bin/python3.13
```
```
cd ~/America-2.0-/civic-app && pip install -r requirements.txt
```

3. Load the Fargo permit data:

```
flask --app civic import-permits
```

4. Make your administrator account. It asks for your email, name, street address and a password (the password won't show as you type; that's normal):

```
flask --app civic create-admin
```

Leave this tab open; you'll come back to it.

## 3. Create the website

1. Click **Web** at the top, then **Add a new web app**, then **Next**.
2. Choose **Manual configuration** (not "Flask"), then **Python 3.13**, then **Next**.
3. Scroll down to **Virtualenv**, click "Enter path to a virtualenv", type `civic` and click the check mark.
4. Scroll up to **Code** and click the link next to **WSGI configuration file** (it ends in `_wsgi.py`). An editor opens.
5. Select everything in that editor and delete it. Open [this file](https://github.com/stevenhuston28-coder/America-2.0-/blob/main/civic-app/deploy/pythonanywhere_wsgi.py), copy all of it, and paste it in.
6. Change `YOURUSERNAME` to your PythonAnywhere username. Click **Save**.
7. Go back to the **Web** tab. Under **Security**, turn on **Force HTTPS**.
8. Click the big green **Reload** button at the top.

Visit **https://YOURUSERNAME.pythonanywhere.com**. You should see the home page. Sign in with the admin account you made.

## 4. Set up the Horace Mann pilot

Signed in as admin:

1. Click **Settings**. Enter `Horace Mann` as the pilot neighborhood, list the allowed streets (one per line), and tick **Require an invite code** if you want to start with founding members only.
2. Click **Moderate**, then **Invite codes**, and make 25 founding-member codes. Each has a **Flyer** link with a QR code you can print.
3. Under **Moderate → People and roles**, give moderators the moderator role once they've joined, and city staff the staff role.

To rename the site (for example to "Horace Mann Neighbors"), change the `SITE_NAME` line in the WSGI file, save, and click **Reload**.

---

## Keeping it running

- **Once a month:** free sites switch off after a month unless you log in and click the button on the **Web** tab that extends it for another month. Put a monthly reminder in your calendar.
- **Getting updates:** when the app on GitHub changes, open a Bash console and run:

```
cd ~/America-2.0-/civic-app && git pull && workon civic && pip install -r requirements.txt
```

  Then click **Reload** on the Web tab. Your data is kept; it lives in the `instance` folder, which updates never touch.
- **Back up your data:** in the **Files** tab, open `America-2.0-/civic-app/instance/` and download `civic.sqlite3` every so often.
- **If something breaks:** on the Web tab, the **Error log** link shows what went wrong. Copy the last few lines and send them to me.

## What the free plan can't do

- **Daily digest emails.** New free accounts can't run scheduled tasks, and outside email services may be blocked. Members can still read their digest on the **Today** page. When you're ready for emails, a paid PythonAnywhere plan or Render can send them.
- **A custom web address** (like `hmneighbors.org`) needs a paid plan.
- **Space:** 512 MB, which is plenty for a neighborhood pilot.

Details: [PythonAnywhere free accounts](https://help.pythonanywhere.com/pages/FreeAccountsFeatures/).
