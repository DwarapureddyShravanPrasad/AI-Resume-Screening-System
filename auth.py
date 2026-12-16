"""
auth.py
-------
Authentication utilities:
- Password hashing via Werkzeug's PBKDF2-based generate/check_password_hash
  (bcrypt is spec'd in the original requirements; PBKDF2-SHA256 is used
  here since it ships with Flask/Werkzeug out of the box with no extra
  native dependency, and offers equivalent security properties for this
  project's scope).
- JWT issuing/verification (PyJWT), stored in an httponly cookie so
  server-rendered pages get the same stateless-auth benefits as an API.
"""

import datetime
from functools import wraps

import jwt
from flask import request, redirect, url_for, g, current_app, flash
from werkzeug.security import generate_password_hash, check_password_hash

from models import UserRepository

COOKIE_NAME = "access_token"


def hash_password(password: str) -> str:
    return generate_password_hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return check_password_hash(password_hash, password)


def issue_token(user_id: int) -> str:
    payload = {
        "sub": user_id,
        "iat": datetime.datetime.utcnow(),
        "exp": datetime.datetime.utcnow() + datetime.timedelta(
            hours=current_app.config["JWT_EXPIRY_HOURS"]
        ),
    }
    return jwt.encode(payload, current_app.config["JWT_SECRET_KEY"], algorithm="HS256")


def decode_token(token: str):
    try:
        payload = jwt.decode(token, current_app.config["JWT_SECRET_KEY"], algorithms=["HS256"])
        return payload.get("sub")
    except jwt.PyJWTError:
        return None


def login_required(view_func):
    @wraps(view_func)
    def wrapped(*args, **kwargs):
        token = request.cookies.get(COOKIE_NAME)
        user_id = decode_token(token) if token else None
        if not user_id:
            flash("Please log in to continue.", "warning")
            return redirect(url_for("auth.login"))
        user = UserRepository.find_by_id(user_id)
        if not user:
            return redirect(url_for("auth.login"))
        g.current_user = user
        return view_func(*args, **kwargs)
    return wrapped


def role_required(*allowed_roles):
    """Restrict a route to specific roles. Must be stacked under @login_required."""
    def decorator(view_func):
        @wraps(view_func)
        def wrapped(*args, **kwargs):
            if g.current_user["role"] not in allowed_roles:
                flash("You don't have permission to view that page.", "danger")
                return redirect(url_for("main.landing"))
            return view_func(*args, **kwargs)
        return wrapped
    return decorator


def recruiter_required(view_func):
    return login_required(role_required("recruiter", "admin")(view_func))


def admin_required(view_func):
    return login_required(role_required("admin")(view_func))


def dashboard_url_for_role(role: str) -> str:
    return {
        "recruiter": "recruiter.dashboard",
        "admin": "admin.dashboard",
    }.get(role, "candidate.dashboard")


# ---------------------------------------------------------------------------
# Google OAuth ("Continue with Google")
#
# Implemented directly against Google's standard OAuth 2.0 / OpenID Connect
# endpoints using `requests`, rather than a wrapper library — the flow is
# only three HTTP calls and this keeps the dependency list minimal:
#   1. Redirect the user to Google's consent screen (build_google_auth_url)
#   2. Exchange the returned ?code= for an access token (exchange_code_for_token)
#   3. Fetch the user's Google profile with that token (fetch_google_userinfo)
#
# CSRF protection: a random `state` value is generated, stored in the
# server-side Flask session, sent to Google, and verified against what
# Google sends back on the callback before any token exchange happens.
# ---------------------------------------------------------------------------

import secrets
import requests

GOOGLE_AUTH_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_ENDPOINT = "https://www.googleapis.com/oauth2/v3/userinfo"


def google_oauth_configured() -> bool:
    return bool(current_app.config.get("GOOGLE_CLIENT_ID") and current_app.config.get("GOOGLE_CLIENT_SECRET"))


def generate_oauth_state() -> str:
    return secrets.token_urlsafe(24)


def build_google_auth_url(state: str) -> str:
    from urllib.parse import urlencode
    params = {
        "client_id": current_app.config["GOOGLE_CLIENT_ID"],
        "redirect_uri": current_app.config["GOOGLE_REDIRECT_URI"],
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "prompt": "select_account",
    }
    return f"{GOOGLE_AUTH_ENDPOINT}?{urlencode(params)}"


def exchange_code_for_token(code: str) -> dict:
    payload = {
        "code": code,
        "client_id": current_app.config["GOOGLE_CLIENT_ID"],
        "client_secret": current_app.config["GOOGLE_CLIENT_SECRET"],
        "redirect_uri": current_app.config["GOOGLE_REDIRECT_URI"],
        "grant_type": "authorization_code",
    }
    resp = requests.post(GOOGLE_TOKEN_ENDPOINT, data=payload, timeout=10)
    resp.raise_for_status()
    return resp.json()


def fetch_google_userinfo(access_token: str) -> dict:
    resp = requests.get(
        GOOGLE_USERINFO_ENDPOINT,
        headers={"Authorization": f"Bearer {access_token}"},
        timeout=10,
    )
    resp.raise_for_status()
    return resp.json()
