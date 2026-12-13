# PythonAnywhere web app file for Fargo Commons.
#
# Copy everything in this file into the "WSGI configuration file" on the
# PythonAnywhere Web tab, replacing what's there. Then change YOURUSERNAME
# (two places below) to your PythonAnywhere username.

import os
import sys

USERNAME = "YOURUSERNAME"

# Where the app's code lives.
path = f"/home/{USERNAME}/America-2.0-/civic-app"
if path not in sys.path:
    sys.path.insert(0, path)

# Settings. Change the name if you like, e.g. "Horace Mann Neighbors".
os.environ.setdefault("SITE_NAME", "Fargo Commons")
os.environ.setdefault("SITE_URL", f"https://{USERNAME}.pythonanywhere.com")
os.environ.setdefault("SESSION_COOKIE_SECURE", "1")

from civic import create_app  # noqa: E402

application = create_app()
