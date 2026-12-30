"""Public pages and the admin dashboard."""

from flask import Blueprint, flash, redirect, render_template, request, url_for

from controllers import forms
from controllers.auth import login_required
from controllers.forms import InvalidInput
from models import Appointment, Department, Doctor, Patient, db
from models.appointment import BOOKED, CANCELLED, COMPLETED

web = Blueprint("web", __name__)


@web.route("/")
def home():
    return render_template("index.html")


@web.route("/about_us")
def about_us():
    return render_template("about_us.html")


@web.route("/services")
def services():
    return render_template("services.html")


@web.route("/contact_us")
def contact_us():
    return render_template("contact_us.html")


def _count(model, **filters):
    return model.query.filter_by(**filters).count()


def _search(field):
    return request.args.get(field, "").strip()


def _save(change, done, page):
    """Run a change to an account, then return to the list with the result."""
    try:
        with db.session.no_autoflush:
            change()
        forms.commit_account()
        flash(done, "success")
    except InvalidInput as error:
        db.session.rollback()
        flash(str(error), "danger")
    return redirect(url_for(page))


@web.route("/admin_dashboard")
@login_required("admin")
def admin_dashboard():
    completed, upcoming = _count(Appointment, status=COMPLETED), _count(Appointment, status=BOOKED)
    return render_template(
        "admin_dashboard.html",
        doctors_count=_count(Doctor, is_blacklisted=False),
        patients_count=_count(Patient, is_blacklisted=False),
        appointments_count=completed + upcoming,
        completed_appts=completed,
        upcoming_appts=upcoming,
    )


@web.route("/admin_dashboard/mod_doc")
@login_required("admin")
def mod_doc():
    query = Doctor.query.filter_by(is_blacklisted=False)
    if doctor_id := _search("id"):
        query = query.filter(Doctor.id == (int(doctor_id) if doctor_id.isdecimal() else -1))
    if name := _search("name"):
        query = query.filter(Doctor.name.icontains(name, autoescape=True))
    if specialisation := _search("specialisation"):
        query = query.join(Department).filter(Department.name.icontains(specialisation, autoescape=True))
    doctors = [
        {
            "id": doctor.id,
            "name": doctor.name,
            "age": doctor.age,
            "username": doctor.username,
            "specialisation": doctor.department.name if doctor.department else "",
        }
        for doctor in query
    ]
    return render_template(
        "mod_doc.html",
        doctors=doctors,
        total_doctors=_count(Doctor, is_blacklisted=False),
        blacklisted_count=_count(Doctor, is_blacklisted=True),
    )


@web.route("/admin_dashboard/mod_doc/add", methods=["POST"])
@login_required("admin")
def mod_doc_add():
    def add():
        db.session.add(
            Doctor(
                name=forms.text("name", 100),
                age=forms.age(),
                username=forms.text("username", 50),
                password=forms.password_hash(),
                department=forms.department(),
            )
        )

    return _save(add, "Doctor added.", "web.mod_doc")


@web.route("/admin_dashboard/mod_doc/update/<int:doc_id>", methods=["POST"])
@login_required("admin")
def mod_doc_update(doc_id):
    doctor = db.get_or_404(Doctor, doc_id)

    def update():
        doctor.name = forms.text("name", 100, doctor.name)
        doctor.age = forms.age(doctor.age)
        doctor.username = forms.text("username", 50, doctor.username)
        doctor.department = forms.department(doctor.department)

    return _save(update, "Doctor updated.", "web.mod_doc")


@web.route("/admin_dashboard/mod_doc/delete/<int:doc_id>", methods=["POST"])
@login_required("admin")
def mod_doc_delete(doc_id):
    db.get_or_404(Doctor, doc_id).is_blacklisted = True
    db.session.commit()
    flash("Doctor blocked.", "warning")
    return redirect(url_for("web.mod_doc"))


@web.route("/admin_dashboard/mod_dept")
@login_required("admin")
def mod_dept():
    query = Department.query
    if search := _search("search"):
        query = query.filter(Department.name.icontains(search, autoescape=True))
    departments = [
        {
            "id": department.id,
            "name": department.name,
            "doctor_count": sum(not doctor.is_blacklisted for doctor in department.doctors),
        }
        for department in query
    ]
    return render_template(
        "mod_dept.html",
        departments=departments,
        total_doctors=_count(Doctor, is_blacklisted=False),
        total_departments=_count(Department),
    )


@web.route("/admin_dashboard/mod_pat")
@login_required("admin")
def mod_pat():
    query = Patient.query.filter_by(is_blacklisted=False)
    if name := _search("name"):
        query = query.filter(Patient.name.icontains(name, autoescape=True))
    if patient_id := _search("patient_id"):
        query = query.filter(Patient.id == (int(patient_id) if patient_id.isdecimal() else -1))
    if contact := _search("contact"):
        query = query.filter(Patient.contact.contains(contact, autoescape=True))
    return render_template(
        "mod_pat.html",
        patients=query.all(),
        total_patients=_count(Patient, is_blacklisted=False),
        blacklisted_patients=_count(Patient, is_blacklisted=True),
    )


@web.route("/admin_dashboard/add_patient", methods=["POST"])
@login_required("admin")
def add_patient():
    def add():
        db.session.add(
            Patient(
                name=forms.text("name", 100),
                age=forms.age(),
                username=forms.text("username", 50),
                password=forms.password_hash(),
                contact=forms.contact(),
                address=forms.text("address", 200, ""),
            )
        )

    return _save(add, "Patient added.", "web.mod_pat")


@web.route("/admin_dashboard/update_patient/<int:pat_id>", methods=["POST"])
@login_required("admin")
def update_patient(pat_id):
    patient = db.get_or_404(Patient, pat_id)

    def update():
        patient.name = forms.text("name", 100, patient.name)
        patient.age = forms.age(patient.age)
        patient.username = forms.text("username", 50, patient.username)
        patient.contact = forms.contact(patient.contact)
        patient.address = forms.text("address", 200, patient.address or "")

    return _save(update, "Patient updated.", "web.mod_pat")


@web.route("/admin_dashboard/delete_patient/<int:pat_id>", methods=["POST"])
@login_required("admin")
def delete_patient(pat_id):
    db.get_or_404(Patient, pat_id).is_blacklisted = True
    db.session.commit()
    flash("Patient blocked.", "warning")
    return redirect(url_for("web.mod_pat"))


@web.route("/admin_dashboard/mod_appt")
@login_required("admin")
def mod_appt():
    appointments = (
        db.session.query(Appointment, Doctor, Patient, Department)
        .join(Doctor, Appointment.doctor_id == Doctor.id)
        .join(Patient, Appointment.patient_id == Patient.id)
        .join(Department, Doctor.specialization_id == Department.id, isouter=True)
        .order_by(Appointment.date.desc(), Appointment.time.desc())
        .all()
    )
    return render_template(
        "mod_appt.html",
        appointments=appointments,
        total_appointments=len(appointments),
        completed_appointments=_count(Appointment, status=COMPLETED),
        upcoming_appointments=_count(Appointment, status=BOOKED),
        cancelled_appointments=_count(Appointment, status=CANCELLED),
    )


@web.route("/admin_dashboard/patient_history/<int:patient_id>")
@login_required("admin")
def admin_patient_history(patient_id):
    patient = db.get_or_404(Patient, patient_id)
    appointments = (
        Appointment.query.filter_by(patient_id=patient_id)
        .order_by(Appointment.date.desc(), Appointment.time.desc())
        .all()
    )
    return render_template("patient_history_admin.html", patient=patient, appointments=appointments)


def _view_record(patient_id, appt_id, field):
    appointment = Appointment.query.filter_by(id=appt_id, patient_id=patient_id).first_or_404()
    return render_template(
        "admin_view_detail.html",
        patient=appointment.patient,
        appointment=appointment,
        title=field.capitalize(),
        content=getattr(appointment.treatment, field, None) or "",
        back_url=url_for("web.admin_patient_history", patient_id=patient_id),
    )


@web.route("/admin_dashboard/patient_history/<int:patient_id>/diagnosis/<int:appt_id>")
@login_required("admin")
def admin_view_diagnosis(patient_id, appt_id):
    return _view_record(patient_id, appt_id, "diagnosis")


@web.route("/admin_dashboard/patient_history/<int:patient_id>/prescription/<int:appt_id>")
@login_required("admin")
def admin_view_prescription(patient_id, appt_id):
    return _view_record(patient_id, appt_id, "prescription")


@web.route("/admin_dashboard/patient_history/<int:patient_id>/notes/<int:appt_id>")
@login_required("admin")
def admin_view_notes(patient_id, appt_id):
    return _view_record(patient_id, appt_id, "notes")
