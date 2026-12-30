import os

import click
from dotenv import load_dotenv
from flask import Flask, flash, redirect, url_for
from flask.cli import with_appcontext
from flask_wtf.csrf import CSRFError, CSRFProtect
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash

from controllers.auth import MIN_PASSWORD_LENGTH, auth
from controllers.doctor import doctor_bp
from controllers.patient import patient_bp
from controllers.web import web
from models import Admin, db

csrf = CSRFProtect()


def create_app(overrides=None):
    load_dotenv()
    app = Flask(__name__)
    app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY")
    app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL", "sqlite:///darwin.db")
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config.update(overrides or {})
    if len(app.config["SECRET_KEY"] or "") < 32:
        raise RuntimeError("Set SECRET_KEY to a random value of at least 32 characters.")

    db.init_app(app)
    csrf.init_app(app)
    for blueprint in (auth, web, doctor_bp, patient_bp):
        app.register_blueprint(blueprint)
    app.register_error_handler(CSRFError, form_expired)
    app.cli.add_command(create_admin)
    with app.app_context():
        db.create_all()
    return app


def form_expired(error):
    flash("The form expired. Please try again.", "danger")
    return redirect(url_for("auth.login"))


@click.command("create-admin")
@click.option("--username", prompt=True)
@click.password_option()
@with_appcontext
def create_admin(username, password):
    """Create an administrator account."""
    if len(password) < MIN_PASSWORD_LENGTH:
        raise click.ClickException(f"The password needs at least {MIN_PASSWORD_LENGTH} characters.")
    db.session.add(Admin(username=username, password=generate_password_hash(password)))
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise click.ClickException("That username is already in use.") from None
    click.echo(f"Created admin {username}.")


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5000, debug=os.environ.get("FLASK_DEBUG") == "1")
