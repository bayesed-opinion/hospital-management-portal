from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

# The models need db, so they are imported after it is created.
from .admin import Admin  # noqa: E402
from .appointment import Appointment  # noqa: E402
from .availability import Availability  # noqa: E402
from .department import Department  # noqa: E402
from .doctor import Doctor  # noqa: E402
from .patient import Patient  # noqa: E402
from .treatment import Treatment  # noqa: E402

__all__ = ["Admin", "Appointment", "Availability", "Department", "Doctor", "Patient", "Treatment", "db"]
