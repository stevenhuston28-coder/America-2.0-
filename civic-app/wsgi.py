"""Entry point for web servers (gunicorn wsgi:app)."""
from civic import create_app

app = create_app()
