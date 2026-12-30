"""Consulting hours: one-hour slots over the next seven days."""

from datetime import date, datetime, time, timedelta

from flask import request

from controllers.forms import InvalidInput

HOURS = (10, 11, 12, 13, 17, 18, 19)
DAYS_AHEAD = 7


def upcoming_days():
    return [date.today() + timedelta(days=i) for i in range(DAYS_AHEAD)]


def has_started(day, start):
    return datetime.combine(day, start) <= datetime.now()


def end_of(start):
    return start.replace(hour=start.hour + 1)


def requested_slot():
    """The date and start time from the form, if they are a real slot that is still ahead."""
    try:
        day = date.fromisoformat(request.form.get("date", ""))
        start = datetime.strptime(request.form.get("start_time", ""), "%H:%M").time()
    except ValueError:
        raise InvalidInput("Please choose a valid slot.") from None
    if day not in upcoming_days() or start not in [time(hour) for hour in HOURS] or has_started(day, start):
        raise InvalidInput("That slot is not open for booking.")
    return day, start


def slot_grid(state_of):
    """Seven days of slots. state_of(day, start) returns extra values for each one."""
    return [
        {
            "date": day,
            "date_str": day.isoformat(),
            "weekday": day.strftime("%a"),
            "slots": [
                {
                    "start_time": f"{hour:02}:00",
                    "end_time": f"{hour + 1:02}:00",
                    **state_of(day, time(hour)),
                }
                for hour in HOURS
            ],
        }
        for day in upcoming_days()
    ]
