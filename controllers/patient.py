from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for
from sqlalchemy.exc import IntegrityError

from controllers import forms
from controllers.auth import login_required
from controllers.forms import InvalidInput
from controllers.slots import has_started, requested_slot, slot_grid
from models import Appointment, Availability, Department, Doctor, db
from models.appointment import BOOKED, CANCELLED, COMPLETED

patient_bp = Blueprint("patient", __name__)


def _own_appointment(appt_id):
    return Appointment.query.filter_by(id=appt_id, patient_id=g.user.id).first_or_404()


def _own_appointments(status):
    return Appointment.query.filter_by(patient_id=g.user.id, status=status)


def _active_doctor(doctor_id):
    return Doctor.query.filter_by(id=doctor_id, is_blacklisted=False).first_or_404()


@patient_bp.route("/patient_dashboard")
@login_required("patient")
def patient_dashboard():
    return render_template(
        "patient_dashboard.html",
        patient=g.user,
        completed_count=_own_appointments(COMPLETED).count(),
        upcoming_count=_own_appointments(BOOKED).count(),
    )


@patient_bp.route("/patient/profile", methods=["GET", "POST"])
@login_required("patient")
def patient_profile():
    patient = g.user
    if request.method == "POST":
        try:
            patient.name = forms.text("name", 100, patient.name)
            patient.age = forms.age(patient.age)
            patient.username = forms.text("username", 50, patient.username)
            patient.contact = forms.contact(patient.contact)
            patient.address = forms.text("address", 200, patient.address or "")
            patient.password = forms.password_hash(patient.password)
            forms.commit_account()
            flash("Profile updated.", "success")
        except InvalidInput as error:
            db.session.rollback()
            flash(str(error), "danger")
        return redirect(url_for("patient.patient_profile"))
    return render_template("patient_profile.html", patient=patient)


@patient_bp.route("/patient/appointments")
@login_required("patient")
def patient_appointments():
    def entries(status, *order):
        return [
            {"appointment": a, "doctor": a.doctor, "treatment": a.treatment}
            for a in _own_appointments(status).order_by(*order)
        ]

    newest_first = (Appointment.date.desc(), Appointment.time.desc())
    return render_template(
        "patient_appointments.html",
        patient=g.user,
        upcoming_entries=entries(BOOKED, Appointment.date, Appointment.time),
        past_entries=entries(COMPLETED, *newest_first),
        cancelled_entries=entries(CANCELLED, *newest_first),
    )


@patient_bp.route("/patient/cancel/<int:appt_id>", methods=["POST"])
@login_required("patient")
def cancel_appointment(appt_id):
    appointment = _own_appointment(appt_id)
    if appointment.status == BOOKED:
        appointment.status = CANCELLED
        db.session.commit()
        flash("Appointment cancelled.", "warning")
    else:
        flash("Only an upcoming appointment can be cancelled.", "danger")
    return redirect(url_for("patient.patient_appointments"))


@patient_bp.route("/patient/appointment/<int:appt_id>/<string:kind>")
@login_required("patient")
def appointment_detail(appt_id, kind):
    if kind not in ("diagnosis", "prescription", "notes"):
        abort(404)
    appointment = _own_appointment(appt_id)
    return render_template(
        "patient_treatment_detail.html",
        patient=g.user,
        appointment=appointment,
        detail_type=kind.capitalize(),
        content=getattr(appointment.treatment, kind, None) or "",
    )


def _search_doctors():
    query = Doctor.query.filter_by(is_blacklisted=False).join(
        Department, Doctor.specialization_id == Department.id, isouter=True
    )
    name = request.args.get("name", "").strip()
    specialisation = request.args.get("specialisation", "").strip()
    if name:
        query = query.filter(Doctor.name.icontains(name, autoescape=True))
    if specialisation:
        query = query.filter(Department.name.icontains(specialisation, autoescape=True))
    return query.order_by(Department.name.asc().nullsfirst(), Doctor.name).all()


@patient_bp.route("/patient/doctors")
@login_required("patient")
def patient_doctors():
    return render_template("patient_doctors.html", patient=g.user, doctors=_search_doctors())


@patient_bp.route("/patient/schedule")
@login_required("patient")
def patient_schedule():
    return render_template("patient_schedule.html", patient=g.user, doctors=_search_doctors())


def _doctor_slots(doctor):
    open_slots = {(a.day, a.start_time) for a in doctor.availability}
    taken = {(a.date, a.time): a for a in doctor.appointments if a.status != CANCELLED}

    def state_of(day, start):
        appointment = taken.get((day, start))
        if appointment and appointment.patient_id == g.user.id:
            return {"state": "booked", "appt_id": appointment.id}
        if appointment:
            return {"state": "engaged"}
        is_open = (day.isoformat(), start) in open_slots and not has_started(day, start)
        return {"state": "available" if is_open else "unavailable"}

    return slot_grid(state_of)


@patient_bp.route("/patient/schedule/<int:doctor_id>")
@login_required("patient")
def patient_schedule_doctor(doctor_id):
    doctor = _active_doctor(doctor_id)
    return render_template(
        "patient_schedule_doctor.html", patient=g.user, doctor=doctor, days=_doctor_slots(doctor)
    )


def _take_slot(appointment, doctor_id):
    """Move the appointment to the slot in the form. The database refuses a slot that is already taken."""
    day, start = requested_slot()
    if not Availability.query.filter_by(doctor_id=doctor_id, day=day.isoformat(), start_time=start).first():
        raise InvalidInput("The doctor is not available then.")
    appointment.date, appointment.time = day, start
    db.session.add(appointment)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise InvalidInput("That slot has just been booked. Please choose another one.") from None


@patient_bp.route("/patient/book/<int:doctor_id>", methods=["POST"])
@login_required("patient")
def patient_book(doctor_id):
    doctor = _active_doctor(doctor_id)
    try:
        _take_slot(Appointment(patient_id=g.user.id, doctor_id=doctor.id, status=BOOKED), doctor.id)
        flash("Appointment booked.", "success")
    except InvalidInput as error:
        flash(str(error), "danger")
    return redirect(url_for("patient.patient_schedule_doctor", doctor_id=doctor_id))


@patient_bp.route("/patient/reschedule/<int:appt_id>")
@login_required("patient")
def reschedule(appt_id):
    appointment = _own_appointment(appt_id)
    return render_template(
        "patient_reschedule.html",
        patient=g.user,
        appointment=appointment,
        doctor=appointment.doctor,
        days=_doctor_slots(appointment.doctor),
    )


@patient_bp.route("/patient/reschedule/<int:appt_id>/commit", methods=["POST"])
@login_required("patient")
def reschedule_commit(appt_id):
    appointment = _own_appointment(appt_id)
    if appointment.status != BOOKED:
        flash("Only an upcoming appointment can be moved.", "danger")
        return redirect(url_for("patient.patient_appointments"))
    try:
        with db.session.no_autoflush:
            _take_slot(appointment, appointment.doctor_id)
        flash("Appointment rescheduled.", "success")
        return redirect(url_for("patient.patient_appointments"))
    except InvalidInput as error:
        flash(str(error), "danger")
        return redirect(url_for("patient.reschedule", appt_id=appt_id))
