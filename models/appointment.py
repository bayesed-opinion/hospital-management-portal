from . import db

BOOKED = "Booked"
COMPLETED = "completed"
CANCELLED = "cancelled"
STATUSES = (BOOKED, COMPLETED, CANCELLED)

_active = db.text(f"status != '{CANCELLED}'")


class Appointment(db.Model):
    __tablename__ = "appointments"
    # The database allows one active appointment per slot, even if two patients book at the same moment.
    __table_args__ = (
        db.Index(
            "uq_doctor_slot",
            "doctor_id",
            "date",
            "time",
            unique=True,
            sqlite_where=_active,
            postgresql_where=_active,
        ),
    )
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey("patients.id"), nullable=False)
    doctor_id = db.Column(db.Integer, db.ForeignKey("doctors.id"), nullable=False)
    date = db.Column(db.Date, nullable=False)
    time = db.Column(db.Time, nullable=False)
    status = db.Column(db.String(20), default=BOOKED, nullable=False)
    treatment = db.relationship("Treatment", backref="appointment", uselist=False)
