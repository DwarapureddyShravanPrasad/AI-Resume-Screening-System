"""
config.py
---------
Central application configuration. Values are read from environment
variables (see .env.example) with sensible development defaults.
"""

import os

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-key-change-in-production")
    JWT_SECRET_KEY = os.environ.get("JWT_SECRET_KEY", "dev-jwt-secret-change-in-production")
    JWT_EXPIRY_HOURS = int(os.environ.get("JWT_EXPIRY_HOURS", "24"))

    DATABASE_PATH = os.environ.get("DATABASE_PATH", os.path.join(BASE_DIR, "instance", "app.db"))

    UPLOAD_FOLDER = os.environ.get("UPLOAD_FOLDER", os.path.join(BASE_DIR, "uploads"))
    ALLOWED_EXTENSIONS = {"pdf", "docx"}
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024  # 5 MB max resume upload

    REPORTS_FOLDER = os.environ.get("REPORTS_FOLDER", os.path.join(BASE_DIR, "instance", "reports"))

    # Google OAuth ("Continue with Google"). Leave blank to disable the
    # button (the login/register pages hide it automatically when unset).
    # See README.md > "Setting up Google Login" for how to obtain these
    # from Google Cloud Console.
    GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "")
    GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "")
    GOOGLE_REDIRECT_URI = os.environ.get("GOOGLE_REDIRECT_URI", "http://localhost:5000/auth/google/callback")

    DEBUG = os.environ.get("FLASK_DEBUG", "true").lower() == "true"
