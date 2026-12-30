from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for
from sqlalchemy.exc import IntegrityError

from controllers import forms
from controllers.auth import login_required
from controllers.forms import InvalidInput
from controllers.slots import end_of, requested_slot, slot_grid
from models import Appointment, Availability, Patient, Treatment, db
from models.appointment import BOOKED, CANCELLED, COMPLETED, STATUSES

MAX_RECORD_LENGTH = 5000

doctor_bp = Blueprint("doctor", __name__)


def _own_appointment(appt_id):
    return Appointment.query.filter_by(id=appt_id, doctor_id=g.user.id).first_or_404()


def _own_appointments(status):
    return Appointment.query.filter_by(doctor_id=g.user.id, status=status)


@doctor_bp.route("/doctor_dashboard")
@login_required("doctor")
def doctor_dashboard():
    return render_template(
        "doctor_dashboard.html",
        doctor=g.user,
        completed_count=_own_appointments(COMPLETED).count(),
        upcoming_count=_own_appointments(BOOKED).count(),
    )


@doctor_bp.route("/doctor_dashboard/past")
@login_required("doctor")
def doctor_past():
    appointments = _own_appointments(COMPLETED).order_by(Appointment.date.desc(), Appointment.time.desc())
    entries = [{"appointment": a, "treatment": a.treatment, "patient": a.patient} for a in appointments]
    return render_template("doctor_past.html", doctor=g.user, entries=entries)


@doctor_bp.route("/doctor_dashboard/upcoming")
@login_required("doctor")
def doctor_upcoming():
    return render_template(
        "doctor_upcoming.html",
        doctor=g.user,
        appointments=_own_appointments(BOOKED).order_by(Appointment.date, Appointment.time).all(),
        cancelled_appointments=_own_appointments(CANCELLED)
        .order_by(Appointment.date.desc(), Appointment.time.desc())
        .all(),
    )


@doctor_bp.route("/doctor_dashboard/appointments/<int:appt_id>/update", methods=["POST"])
@login_required("doctor")
def update_appointment(appt_id):
    appointment = _own_appointment(appt_id)
    status = request.form.get("status")
    if status not in STATUSES:
        abort(400)
    appointment.status = status
    try:
        db.session.commit()
        flash("Appointment updated.", "success")
    except IntegrityError:
        db.session.rollback()
        flash("Another patient has booked that slot since.", "danger")
    return redirect(url_for("doctor.doctor_upcoming"))


@doctor_bp.route("/doctor_dashboard/availability")
@login_required("doctor")
def doctor_availability():
    open_slots = {(a.day, a.start_time) for a in g.user.availability}
    days = slot_grid(lambda day, start: {"available": (day.isoformat(), start) in open_slots})
    return render_template("doctor_availability.html", doctor=g.user, days=days)


@doctor_bp.route("/doctor_dashboard/availability/toggle", methods=["POST"])
@login_required("doctor")
def toggle_availability():
    try:
        day, start = requested_slot()
    except InvalidInput as error:
        flash(str(error), "danger")
        return redirect(url_for("doctor.doctor_availability"))
    slot = {"doctor_id": g.user.id, "day": day.isoformat(), "start_time": start}
    existing = Availability.query.filter_by(**slot).first()
    if existing:
        db.session.delete(existing)
    else:
        db.session.add(Availability(**slot, end_time=end_of(start)))
    try:
        db.session.commit()
    except IntegrityError:
        # A double click added the same slot twice.
        db.session.rollback()
    return redirect(url_for("doctor.doctor_availability"))


@doctor_bp.route("/doctor_dashboard/profile", methods=["GET", "POST"])
@login_required("doctor")
def doctor_profile():
    doctor = g.user
    if request.method == "POST":
        try:
            with db.session.no_autoflush:
                doctor.name = forms.text("name", 100, doctor.name)
                doctor.age = forms.age(doctor.age)
                doctor.username = forms.text("username", 50, doctor.username)
                doctor.password = forms.password_hash(doctor.password)
                doctor.department = forms.department(doctor.department)
            forms.commit_account()
            flash("Profile updated.", "success")
        except InvalidInput as error:
            db.session.rollback()
            flash(str(error), "danger")
        return redirect(url_for("doctor.doctor_profile"))
    specialization = doctor.department.name if doctor.department else ""
    return render_template("doctor_profile.html", doctor=doctor, specialization=specialization)


def _add_record(appt_id, field):
    """Show or save one part of the treatment record: diagnosis, prescription or notes."""
    appointment = _own_appointment(appt_id)
    if request.method == "POST":
        try:
            value = forms.text(field, MAX_RECORD_LENGTH)
        except InvalidInput as error:
            flash(str(error), "danger")
            return redirect(request.url)
        if appointment.treatment is None:
            appointment.treatment = Treatment()
        setattr(appointment.treatment, field, value)
        db.session.commit()
        flash(f"{field.capitalize()} saved.", "success")
        return redirect(url_for("doctor.doctor_upcoming"))
    return render_template(f"add_{field}.html", appointment=appointment, doctor=g.user)


def _view_record(appt_id, field):
    appointment = _own_appointment(appt_id)
    value = getattr(appointment.treatment, field, None) or f"No {field} added."
    return render_template(f"view_{field}.html", doctor=g.user, appointment=appointment, **{field: value})


@doctor_bp.route("/doctor/add_diagnosis/<int:appt_id>", methods=["GET", "POST"])
@login_required("doctor")
def add_diagnosis(appt_id):
    return _add_record(appt_id, "diagnosis")


@doctor_bp.route("/doctor/add_prescription/<int:appt_id>", methods=["GET", "POST"])
@login_required("doctor")
def add_prescription(appt_id):
    return _add_record(appt_id, "prescription")


@doctor_bp.route("/doctor/add_notes/<int:appt_id>", methods=["GET", "POST"])
@login_required("doctor")
def add_notes(appt_id):
    return _add_record(appt_id, "notes")


@doctor_bp.route("/doctor/diagnosis/<int:appt_id>")
@login_required("doctor")
def view_diagnosis(appt_id):
    return _view_record(appt_id, "diagnosis")


@doctor_bp.route("/doctor/prescription/<int:appt_id>")
@login_required("doctor")
def view_prescription(appt_id):
    return _view_record(appt_id, "prescription")


@doctor_bp.route("/doctor/notes/<int:appt_id>")
@login_required("doctor")
def view_notes(appt_id):
    return _view_record(appt_id, "notes")


@doctor_bp.route("/doctor/patient_history/<int:patient_id>")
@login_required("doctor")
def patient_history(patient_id):
    appointments = (
        Appointment.query.filter_by(doctor_id=g.user.id, patient_id=patient_id)
        .order_by(Appointment.date, Appointment.time)
        .all()
    )
    if not appointments:
        abort(404)
    patient = db.session.get(Patient, patient_id)
    return render_template("patient_history.html", doctor=g.user, patient=patient, appointments=appointments)
