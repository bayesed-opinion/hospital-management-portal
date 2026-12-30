from . import db


class Availability(db.Model):
    __tablename__ = "availability"
    __table_args__ = (db.UniqueConstraint("doctor_id", "day", "start_time", name="uq_doctor_availability"),)
    id = db.Column(db.Integer, primary_key=True)
    doctor_id = db.Column(db.Integer, db.ForeignKey("doctors.id"), nullable=False)
    day = db.Column(db.String(10), nullable=False)
    start_time = db.Column(db.Time, nullable=False)
    end_time = db.Column(db.Time, nullable=False)
