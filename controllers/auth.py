"""Registration, sign-in and the check that protects every private page."""

from functools import wraps

from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for
from flask_wtf import FlaskForm
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash
from wtforms import IntegerField, PasswordField, StringField
from wtforms.validators import DataRequired, Length, NumberRange, Regexp

from models import Admin, Doctor, Patient, db

MIN_PASSWORD_LENGTH = 8
ACCOUNTS = {"admin": Admin, "doctor": Doctor, "patient": Patient}
HOME = {
    "admin": "web.admin_dashboard",
    "doctor": "doctor.doctor_dashboard",
    "patient": "patient.patient_dashboard",
}

auth = Blueprint("auth", __name__)


def is_blocked(account):
    return getattr(account, "is_blacklisted", False)


def login_required(role):
    """Allow one role and load the account from the session. Pages use g.user, never an id from the URL."""

    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if "role" not in session:
                flash("Please log in to access that page.", "danger")
                return redirect(url_for("auth.login"))
            if session["role"] != role:
                flash("You do not have permission to access that page.", "danger")
                return redirect(url_for("auth.login"))
            g.user = db.session.get(ACCOUNTS[role], session["user_id"])
            if g.user is None or is_blocked(g.user):
                session.clear()
                flash("Your account is no longer active. Please contact the admin.", "danger")
                return redirect(url_for("auth.login"))
            return view(*args, **kwargs)

        return wrapped

    return decorator


class RegistrationForm(FlaskForm):
    name = StringField("Name", validators=[DataRequired(), Length(min=2, max=100)])
    age = IntegerField("Age", validators=[DataRequired(), NumberRange(min=1, max=120)])
    username = StringField("Username", validators=[DataRequired(), Length(min=3, max=50)])
    password = PasswordField(
        "Password",
        validators=[
            DataRequired(),
            Length(
                min=MIN_PASSWORD_LENGTH,
                max=100,
                message=f"Password must have at least {MIN_PASSWORD_LENGTH} characters",
            ),
        ],
    )
    contact = StringField(
        "Contact number",
        validators=[DataRequired(), Regexp(r"^\d{10}$", message="Please enter a 10 digit contact number")],
    )
    address = StringField("Address", validators=[DataRequired(), Length(max=200)])


@auth.route("/register", methods=["GET", "POST"])
def register():
    form = RegistrationForm()
    if not form.validate_on_submit():
        return render_template("register.html", form=form)
    db.session.add(
        Patient(
            name=form.name.data,
            age=form.age.data,
            username=form.username.data,
            password=generate_password_hash(form.password.data),
            contact=form.contact.data,
            address=form.address.data,
        )
    )
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return render_template("register.html", form=form, error="Username already exists")
    flash("Registration successful. Please log in.", "success")
    return redirect(url_for("auth.login"))


@auth.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("login.html")
    username = request.form.get("username", "")
    password = request.form.get("password", "")
    for role, model in ACCOUNTS.items():
        account = model.query.filter_by(username=username).first()
        if account is None or not check_password_hash(account.password, password):
            continue
        if is_blocked(account):
            return render_template(
                "login.html", error="Your account has been blocked. Please contact the admin."
            )
        session.clear()
        session["role"] = role
        session["user_id"] = account.id
        return redirect(url_for(HOME[role]))
    return render_template("login.html", error="Invalid username or password")


@auth.route("/logout")
def logout():
    session.clear()
    flash("Logged out.", "info")
    return redirect(url_for("auth.login"))
