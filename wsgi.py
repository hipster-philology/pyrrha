"""Generic WSGI entry point.

    gunicorn wsgi:app

The configuration name defaults to ``prod`` and can be changed with the
``PYRRHA_CONFIG`` environment variable (``dev``, ``prod``).
"""
import os

from app import create_app

app = create_app(os.environ.get("PYRRHA_CONFIG", "prod"))
