"""
routes_auth.py
---------------
Authentication routes: register, login, logout, and Google OAuth.
"""

import re
from flask import Blueprint, render_template, request, redirect, url_for, flash, make_response, session, current_app

from auth import (
    hash_password, verify_password, issue_token, COOKIE_NAME, dashboard_url_for_role,
    google_oauth_configured, generate_oauth_state, build_google_auth_url,
    exchange_code_for_token, fetch_google_userinfo,
)
from models import UserRepository, ActivityLogRepository

auth_bp = Blueprint("auth", __name__)

EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
SELF_SERVE_ROLES = {"candidate", "recruiter"}  # admin accounts are never self-registrable


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")
        role = request.form.get("role", "candidate").strip().lower()
        if role not in SELF_SERVE_ROLES:
            role = "candidate"

        errors = []
        if not full_name or len(full_name) < 2:
            errors.append("Please enter your full name.")
        if not EMAIL_RE.match(email):
            errors.append("Please enter a valid email address.")
        if len(password) < 6:
            errors.append("Password must be at least 6 characters long.")
        if password != confirm_password:
            errors.append("Passwords do not match.")
        if UserRepository.find_by_email(email):
            errors.append("An account with this email already exists.")

        if errors:
            for e in errors:
                flash(e, "danger")
            return render_template("register.html", full_name=full_name, email=email, role=role)

        user_id = UserRepository.create(full_name, email, hash_password(password), role=role)
        ActivityLogRepository.log(user_id, "register", f"role={role}")
        flash("Account created successfully! Welcome aboard.", "success")
        return _issue_and_redirect(user_id)

    return render_template("register.html", google_enabled=google_oauth_configured())


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        user = UserRepository.find_by_email(email)
        if not user or not user["password_hash"] or not verify_password(password, user["password_hash"]):
            if user and not user["password_hash"]:
                flash("This account was created with Google. Please use \"Continue with Google\" to log in.", "warning")
            else:
                flash("Invalid email or password.", "danger")
            return render_template("login.html", email=email, google_enabled=google_oauth_configured())

        ActivityLogRepository.log(user["id"], "login", "method=password")
        flash(f"Welcome back, {user['full_name']}!", "success")
        return _issue_and_redirect(user["id"])

    return render_template("login.html", google_enabled=google_oauth_configured())


@auth_bp.route("/logout")
def logout():
    resp = make_response(redirect(url_for("main.landing")))
    resp.delete_cookie(COOKIE_NAME)
    flash("You have been logged out.", "info")
    return resp


@auth_bp.route("/auth/google")
def google_login():
    if not google_oauth_configured():
        flash("Google login isn't configured on this server yet. See README.md for setup steps.", "warning")
        return redirect(url_for("auth.login"))

    state = generate_oauth_state()
    session["oauth_state"] = state
    return redirect(build_google_auth_url(state))


@auth_bp.route("/auth/google/callback")
def google_callback():
    if not google_oauth_configured():
        flash("Google login isn't configured on this server.", "danger")
        return redirect(url_for("auth.login"))

    error = request.args.get("error")
    if error:
        flash("Google sign-in was cancelled.", "info")
        return redirect(url_for("auth.login"))

    state = request.args.get("state")
    expected_state = session.pop("oauth_state", None)
    if not state or not expected_state or state != expected_state:
        flash("Google sign-in failed a security check. Please try again.", "danger")
        return redirect(url_for("auth.login"))

    code = request.args.get("code")
    if not code:
        flash("Google sign-in did not return an authorization code.", "danger")
        return redirect(url_for("auth.login"))

    try:
        token_data = exchange_code_for_token(code)
        userinfo = fetch_google_userinfo(token_data["access_token"])
    except Exception:
        flash("Something went wrong talking to Google. Please try again.", "danger")
        return redirect(url_for("auth.login"))

    google_id = userinfo.get("sub")
    email = (userinfo.get("email") or "").lower()
    full_name = userinfo.get("name") or email.split("@")[0]
    avatar_url = userinfo.get("picture")
    email_verified = userinfo.get("email_verified", False)

    if not google_id or not email or not email_verified:
        flash("Google account is missing a verified email address.", "danger")
        return redirect(url_for("auth.login"))

    user = UserRepository.find_by_google_id(google_id)
    if not user:
        existing = UserRepository.find_by_email(email)
        if existing:
            # An account with this email already exists (created via password
            # signup) - link the Google identity to it rather than creating
            # a duplicate account.
            UserRepository.link_google_account(existing["id"], google_id, avatar_url)
            user = UserRepository.find_by_id(existing["id"])
            ActivityLogRepository.log(user["id"], "google_link", "linked Google to existing account")
        else:
            user_id = UserRepository.create_google_user(full_name, email, google_id, avatar_url)
            user = UserRepository.find_by_id(user_id)
            ActivityLogRepository.log(user["id"], "register", "role=candidate method=google")
        flash(f"Welcome, {user['full_name']}!", "success")
    else:
        ActivityLogRepository.log(user["id"], "login", "method=google")
        flash(f"Welcome back, {user['full_name']}!", "success")

    return _issue_and_redirect(user["id"])


def _issue_and_redirect(user_id):
    user = UserRepository.find_by_id(user_id)
    token = issue_token(user_id)
    resp = make_response(redirect(url_for(dashboard_url_for_role(user["role"]))))
    resp.set_cookie(
        COOKIE_NAME, token, httponly=True, samesite="Lax",
        max_age=current_app.config["JWT_EXPIRY_HOURS"] * 3600,
    )
    return resp
