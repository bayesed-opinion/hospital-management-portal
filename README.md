# Darwin: Hospital Management System

A web app for hospital appointments and treatment records, with separate dashboards for admins, doctors and patients. Built with Flask, SQLAlchemy and SQLite.

![Darwin home page](docs/home.png)

## Features

- **Admin:** manage doctors, patients and departments, and view appointments and patient histories.
- **Doctor:** set availability, see upcoming and past appointments, and record diagnoses, prescriptions and notes.
- **Patient:** search doctors, book, reschedule or cancel appointments, and view treatment history.

## Access rules

- Doctors can open and change only their own appointments. They can see a patient's history with them, not with other doctors.
- Patients can open and change only their own appointments and profile.
- Admins can block an account, which also signs it out.
- Each slot holds one active appointment. The database enforces this, so two patients cannot book it at the same moment.

## Run it locally

You need Python 3.12 or later.

```bash
git clone https://github.com/bayesed-opinion/hospital-management-portal.git
cd hospital-management-portal
python -m venv venv
source venv/bin/activate   # venv\Scripts\activate on Windows
pip install -r requirements.txt
cp .env.example .env       # then set SECRET_KEY
flask create-admin
python app.py
```

Open http://127.0.0.1:5000. Sign in as the admin to add doctors. Patients register themselves.

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

## Layout

| Path | Contents |
| --- | --- |
| `app.py` | Application factory and the `create-admin` command |
| `controllers/` | Sign-in, admin, doctor and patient pages |
| `models/` | Database tables |
| `templates/`, `static/` | Pages and images |

The original write-up is in [docs/project-report.pdf](docs/project-report.pdf).

## Limitations

- There are no database migrations. A database created by an earlier version has to be recreated.
- There is no audit log of who viewed or changed a record.
- Sign-in attempts are not rate limited.
- Use it with made-up data only. It has not been assessed for real patient records.

## Licence

[MIT](LICENSE). Built for the IIT Madras BS in Data Science and Applications.
