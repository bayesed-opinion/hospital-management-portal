from datetime import date, time, timedelta

import pytest
from werkzeug.security import generate_password_hash

from app import create_app
from models import Admin, Availability, Doctor, Patient, db

PASSWORD = "correct horse"
TOMORROW = date.today() + timedelta(days=1)
SLOT = {"date": TOMORROW.isoformat(), "start_time": "10:00"}
LATER = {"date": TOMORROW.isoformat(), "start_time": "11:00"}


@pytest.fixture
def app(tmp_path):
    app = create_app(
        {
            "SECRET_KEY": "test-secret-that-is-long-enough-to-use",
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{(tmp_path / 'test.db').as_posix()}",
            "WTF_CSRF_ENABLED": False,
            "TESTING": True,
        }
    )
    with app.app_context():
        password = generate_password_hash(PASSWORD, method="pbkdf2:sha256:1")
        db.session.add(Admin(username="root", password=password))
        for name in ("drasha", "drbela"):
            doctor = Doctor(name=name, age=40, username=name, password=password)
            doctor.availability = [
                Availability(day=TOMORROW.isoformat(), start_time=time(hour), end_time=time(hour + 1))
                for hour in (10, 11)
            ]
            db.session.add(doctor)
        for name in ("chitra", "dev"):
            db.session.add(
                Patient(
                    name=name,
                    age=30,
                    username=name,
                    password=password,
                    contact="0123456789",
                    address="Kolkata",
                )
            )
        db.session.commit()
    return app


@pytest.fixture
def sign_in(app):
    def sign_in(username, password=PASSWORD):
        client = app.test_client()
        response = client.post("/login", data={"username": username, "password": password})
        assert response.status_code == 302
        return client

    return sign_in


@pytest.fixture
def appointment(sign_in):
    """Chitra's appointment with Dr Asha, who has recorded a diagnosis."""
    sign_in("chitra").post("/patient/book/1", data=SLOT)
    sign_in("drasha").post("/doctor/add_diagnosis/1", data={"diagnosis": "Migraine"})
    return 1
