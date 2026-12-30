from datetime import date, time, timedelta

import pytest
from sqlalchemy.exc import IntegrityError

from models import Appointment, Patient, db
from tests.conftest import LATER, PASSWORD, SLOT, TOMORROW


def appointments(app):
    with app.app_context():
        return [(a.patient_id, a.time.hour, a.status) for a in Appointment.query]


def test_a_slot_can_be_booked_once(app, sign_in):
    first = sign_in("chitra").post("/patient/book/1", data=SLOT, follow_redirects=True)
    assert b"Appointment booked." in first.data
    second = sign_in("dev").post("/patient/book/1", data=SLOT, follow_redirects=True)
    assert b"just been booked" in second.data
    assert appointments(app) == [(1, 10, "Booked")]


def test_the_database_refuses_a_double_booking(app):
    with app.app_context(), pytest.raises(IntegrityError):
        for patient_id in (1, 2):
            db.session.add(Appointment(patient_id=patient_id, doctor_id=1, date=TOMORROW, time=time(10)))
        db.session.commit()


def test_a_cancelled_slot_is_free_again(app, sign_in):
    chitra = sign_in("chitra")
    chitra.post("/patient/book/1", data=SLOT)
    chitra.post("/patient/cancel/1")
    sign_in("dev").post("/patient/book/1", data=SLOT)
    assert appointments(app) == [(1, 10, "cancelled"), (2, 10, "Booked")]
    reopen = sign_in("drasha").post(
        "/doctor_dashboard/appointments/1/update", data={"status": "Booked"}, follow_redirects=True
    )
    assert b"Another patient has booked that slot" in reopen.data
    assert appointments(app)[0] == (1, 10, "cancelled")


def test_rescheduling(app, sign_in):
    chitra = sign_in("chitra")
    chitra.post("/patient/book/1", data=SLOT)
    chitra.post("/patient/reschedule/1/commit", data=LATER)
    assert appointments(app) == [(1, 11, "Booked")]
    sign_in("dev").post("/patient/book/1", data=SLOT)
    clash = chitra.post("/patient/reschedule/1/commit", data=SLOT, follow_redirects=True)
    assert b"just been booked" in clash.data
    assert appointments(app)[0] == (1, 11, "Booked")


def test_completed_appointments_stay_completed(app, sign_in, appointment):
    sign_in("drasha").post("/doctor_dashboard/appointments/1/update", data={"status": "completed"})
    chitra = sign_in("chitra")
    chitra.post("/patient/cancel/1")
    chitra.post("/patient/reschedule/1/commit", data=LATER)
    assert appointments(app) == [(1, 10, "completed")]


def test_unknown_status_is_rejected(app, sign_in, appointment):
    response = sign_in("drasha").post("/doctor_dashboard/appointments/1/update", data={"status": "lost"})
    assert response.status_code == 400


@pytest.mark.parametrize(
    "slot",
    [
        {"date": TOMORROW.isoformat(), "start_time": "12:00"},
        {"date": TOMORROW.isoformat(), "start_time": "10:30"},
        {"date": (date.today() - timedelta(days=1)).isoformat(), "start_time": "10:00"},
        {"date": "tomorrow", "start_time": "10:00"},
        {},
    ],
)
def test_slots_that_cannot_be_booked(app, sign_in, slot):
    sign_in("chitra").post("/patient/book/1", data=slot)
    assert appointments(app) == []


def test_availability_can_be_switched_off_and_on(app, sign_in):
    doctor, patient = sign_in("drasha"), sign_in("chitra")
    doctor.post("/doctor_dashboard/availability/toggle", data=SLOT)
    patient.post("/patient/book/1", data=SLOT)
    assert appointments(app) == []
    doctor.post("/doctor_dashboard/availability/toggle", data=SLOT)
    patient.post("/patient/book/1", data=SLOT)
    assert len(appointments(app)) == 1


REGISTRATION = {
    "name": "Esha",
    "age": "25",
    "username": "esha",
    "password": "long enough",
    "contact": "0987654321",
    "address": "Pune",
}


def test_registration_keeps_leading_zeros(app, sign_in):
    response = app.test_client().post("/register", data=REGISTRATION)
    assert response.location == "/login"
    assert b"0987654321" in sign_in("esha", "long enough").get("/patient/profile").data


@pytest.mark.parametrize(
    "changes", [{"username": "chitra"}, {"password": "short"}, {"contact": "12345"}, {"age": "200"}]
)
def test_registration_rejects_bad_input(app, changes):
    assert app.test_client().post("/register", data=REGISTRATION | changes).status_code == 200
    with app.app_context():
        assert Patient.query.count() == 2


def test_patient_added_by_the_admin_can_sign_in(app, sign_in):
    sign_in("root").post("/admin_dashboard/add_patient", data=REGISTRATION)
    assert sign_in("esha", "long enough").get("/patient_dashboard").status_code == 200


def test_a_username_that_is_taken_changes_nothing(app, sign_in):
    data = {"name": "New name", "username": "dev"}
    response = sign_in("chitra").post("/patient/profile", data=data, follow_redirects=True)
    assert b"already in use" in response.data
    assert sign_in("chitra", PASSWORD).get("/patient/profile").status_code == 200


def test_admin_pages(sign_in, appointment):
    admin = sign_in("root")
    for page in (
        "",
        "/mod_doc?name=asha&id=1&specialisation=",
        "/mod_dept?search=a",
        "/mod_pat?contact=0123",
        "/mod_appt",
    ):
        assert admin.get(f"/admin_dashboard{page}").status_code == 200
    data = {
        "name": "Dr Farid",
        "age": "50",
        "username": "farid",
        "password": "long enough",
        "specialisation": "ENT",
    }
    assert (
        b"Doctor added." in admin.post("/admin_dashboard/mod_doc/add", data=data, follow_redirects=True).data
    )
    assert b"ENT" in admin.get("/admin_dashboard/mod_doc?specialisation=ent").data
    assert b"Dr Farid" in sign_in("chitra").get("/patient/doctors?specialisation=ENT").data


def test_create_admin_command(app, sign_in):
    run = app.test_cli_runner().invoke
    assert run(args=["create-admin", "--username", "boss", "--password", "short"]).exit_code != 0
    assert run(args=["create-admin", "--username", "boss", "--password", "long enough"]).exit_code == 0
    assert sign_in("boss", "long enough").get("/admin_dashboard").status_code == 200
