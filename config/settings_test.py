"""Settings used by pytest: SQLite in memory regardless of DATABASE_URL."""
import os

os.environ.setdefault("DJANGO_SECRET_KEY", "test-only-secret-key-at-least-32-bytes-long")
os.environ.setdefault("DJANGO_DEBUG", "True")

from .settings import *  # noqa: E402,F401,F403

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
