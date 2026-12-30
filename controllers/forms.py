"""Reading and checking form fields shared by the admin, doctor and patient pages."""

import re

from flask import request
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash

from controllers.auth import MIN_PASSWORD_LENGTH
from models import Department, db


class InvalidInput(ValueError):
    """The message is shown to the user."""


def text(field, max_length, current=None):
    """The trimmed value, or the current one if the field was left empty."""
    value = request.form.get(field, "").strip()
    if not value:
        if current is None:
            raise InvalidInput(f"Please fill in the {field}.")
        return current
    if len(value) > max_length:
        raise InvalidInput(f"The {field} must be {max_length} characters or fewer.")
    return value


def age(current=None):
    value = request.form.get("age", "").strip()
    if not value and current is not None:
        return current
    if not value.isdecimal() or not 1 <= int(value) <= 120:
        raise InvalidInput("The age must be a number from 1 to 120.")
    return int(value)


def contact(current=None):
    value = text("contact", 15, current or "")
    if value and value != current and not re.fullmatch(r"\d{10}", value):
        raise InvalidInput("Please enter a 10 digit contact number.")
    return value


def password_hash(current=None):
    value = request.form.get("password", "")
    if not value and current is not None:
        return current
    if len(value) < MIN_PASSWORD_LENGTH:
        raise InvalidInput(f"The password needs at least {MIN_PASSWORD_LENGTH} characters.")
    return generate_password_hash(value)


def department(current=None):
    """The department with this name, created if it is new."""
    name = text("specialisation", 100, "")
    if not name:
        return current
    found = Department.query.filter(func.lower(Department.name) == name.lower()).first()
    return found or Department(name=name)


def commit_account():
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise InvalidInput("That username is already in use.") from None
