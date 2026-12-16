"""
app.py
------
Flask application factory. Registers blueprints, initializes the database,
and wires up error handlers and template context.
"""

from flask import Flask, render_template, g

from config import Config
from database import init_db
from routes_main import main_bp
from routes_auth import auth_bp
from routes_candidate import candidate_bp
from routes_recruiter import recruiter_bp
from routes_admin import admin_bp


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    init_db(app)

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(candidate_bp)
    app.register_blueprint(recruiter_bp)
    app.register_blueprint(admin_bp)

    @app.context_processor
    def inject_user():
        return {"current_user": getattr(g, "current_user", None)}

    @app.errorhandler(404)
    def not_found(e):
        return render_template("404.html"), 404

    @app.errorhandler(413)
    def file_too_large(e):
        from flask import flash, redirect, url_for
        flash("File too large. Maximum upload size is 5MB.", "danger")
        return redirect(url_for("candidate.upload"))

    @app.cli.command("promote-admin")
    def promote_admin():
        """Promote an existing user to the admin role.

        Usage: flask --app app.py promote-admin
        (Admin accounts are never self-registrable through the website for
        security reasons, so the first admin must be created this way.)
        """
        import click
        from models import UserRepository

        email = click.prompt("Email of the account to promote to admin").strip().lower()
        with app.app_context():
            user = UserRepository.find_by_email(email)
            if not user:
                click.echo(f"No account found with email '{email}'. Register that account on the site first.")
                return
            UserRepository.update_role(user["id"], "admin")
            click.echo(f"'{email}' is now an admin. Log out and back in for the change to take effect.")

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=app.config["DEBUG"], host="0.0.0.0", port=5000)
