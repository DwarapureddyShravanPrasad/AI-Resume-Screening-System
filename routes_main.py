"""
routes_main.py
---------------
Public-facing routes that don't require authentication.
"""

from flask import Blueprint, render_template, request, flash, redirect, url_for

from models import ContactMessageRepository

main_bp = Blueprint("main", __name__)


@main_bp.route("/")
def landing():
    return render_template("landing.html")


@main_bp.route("/about")
def about():
    return render_template("about.html")


@main_bp.route("/pricing")
def pricing():
    return render_template("pricing.html")


@main_bp.route("/faq")
def faq():
    return render_template("faq.html")


@main_bp.route("/contact", methods=["GET", "POST"])
def contact():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        subject = request.form.get("subject", "").strip()
        message = request.form.get("message", "").strip()

        if not name or "@" not in email or not message:
            flash("Please fill in your name, a valid email, and a message.", "danger")
            return render_template("contact.html", name=name, email=email, subject=subject, message=message)

        ContactMessageRepository.create(name, email, subject, message)
        flash("Thanks for reaching out! We'll get back to you soon.", "success")
        return redirect(url_for("main.contact"))

    return render_template("contact.html")
