import pytest
from werkzeug.security import check_password_hash

from app import create_app
from models import Appointment, Doctor, Patient, db
from tests.conftest import LATER

PUBLIC = {
    "/",
    "/about_us",
    "/services",
    "/contact_us",
    "/login",
    "/register",
    "/logout",
    "/static/<path:filename>",
}


def private_rules(app):
    return [rule for rule in app.url_map.iter_rules() if rule.rule not in PUBLIC]


def call(client, rule):
    url = rule.build({name: "diagnosis" if name == "kind" else 1 for name in rule.arguments})[1]
    return client.open(url, method="POST" if "POST" in rule.methods else "GET")


def test_every_private_page_needs_a_sign_in(app):
    with app.test_request_context():
        assert len(private_rules(app)) > 30
        for rule in private_rules(app):
            response = call(app.test_client(), rule)
            assert response.location == "/login", rule.rule


@pytest.mark.parametrize(
    "username, blueprint", [("root", "web"), ("drasha", "doctor"), ("chitra", "patient")]
)
def test_roles_cannot_open_each_others_pages(app, sign_in, username, blueprint):
    with app.test_request_context():
        for rule in private_rules(app):
            if not rule.endpoint.startswith(f"{blueprint}."):
                assert call(sign_in(username), rule).location == "/login", rule.rule


@pytest.mark.parametrize("field", ["diagnosis", "prescription", "notes"])
def test_doctor_cannot_reach_another_doctors_appointment(app, sign_in, appointment, field):
    other = sign_in("drbela")
    assert other.get(f"/doctor/{field}/1").status_code == 404
    assert other.get(f"/doctor/add_{field}/1").status_code == 404
    assert other.post(f"/doctor/add_{field}/1", data={field: "changed"}).status_code == 404
    update = other.post("/doctor_dashboard/appointments/1/update", data={"status": "cancelled"})
    assert update.status_code == 404
    with app.app_context():
        saved = db.session.get(Appointment, 1)
        assert (saved.status, saved.treatment.diagnosis) == ("Booked", "Migraine")


def test_patient_history_needs_a_shared_appointment(sign_in, appointment):
    assert b"chitra" in sign_in("drasha").get("/doctor/patient_history/1").data
    assert sign_in("drbela").get("/doctor/patient_history/1").status_code == 404


def test_doctor_sees_the_diagnosis(sign_in, appointment):
    assert b"Migraine" in sign_in("drasha").get("/doctor/diagnosis/1").data
    assert b"No notes added." in sign_in("drasha").get("/doctor/notes/1").data


def test_patient_cannot_reach_another_patients_appointment(app, sign_in, appointment):
    other = sign_in("dev")
    assert other.get("/patient/appointment/1/diagnosis").status_code == 404
    assert other.post("/patient/cancel/1").status_code == 404
    assert other.post("/patient/reschedule/1/commit", data=LATER).status_code == 404
    assert b"Migraine" in sign_in("chitra").get("/patient/appointment/1/diagnosis").data


def test_account_ids_in_the_address_are_ignored(app, sign_in):
    data = {"username": "taken-over", "password": "stolen password"}
    sign_in("dev").post("/patient/profile?patient_id=1", data=data)
    sign_in("drbela").post("/doctor_dashboard/profile?doctor_id=1", data=data)
    assert (
        b"chitra"
        not in sign_in("taken-over", "stolen password").get("/doctor_dashboard/profile?doctor_id=1").data
    )
    with app.app_context():
        for victim in (db.session.get(Patient, 1), db.session.get(Doctor, 1)):
            assert victim.username != "taken-over"
            assert not check_password_hash(victim.password, "stolen password")


def test_admin_record_must_belong_to_the_patient(sign_in, appointment):
    admin = sign_in("root")
    assert b"Migraine" in admin.get("/admin_dashboard/patient_history/1/diagnosis/1").data
    assert admin.get("/admin_dashboard/patient_history/2/diagnosis/1").status_code == 404


def test_blocked_account_is_signed_out(sign_in):
    patient = sign_in("chitra")
    assert patient.get("/patient_dashboard").status_code == 200
    sign_in("root").post("/admin_dashboard/delete_patient/1")
    assert patient.get("/patient_dashboard").location == "/login"


def test_forms_need_a_csrf_token(app, sign_in):
    patient = sign_in("chitra")
    app.config["WTF_CSRF_ENABLED"] = True
    patient.post("/patient/book/1", data={"date": LATER["date"], "start_time": "10:00"})
    with app.app_context():
        assert Appointment.query.count() == 0


@pytest.mark.parametrize("secret", [None, "ABC"])
def test_app_refuses_to_start_without_a_strong_secret(secret):
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        create_app({"SECRET_KEY": secret})
