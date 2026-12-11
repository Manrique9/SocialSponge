"""Native date / time picker helpers."""
from datetime import date, datetime, time, timedelta

import flet as ft


def _as_date(v) -> date | None:
    if isinstance(v, datetime):
        return v.astimezone().date() if v.tzinfo else v.date()
    return v


def pick_date(app, initial: date | None, on_pick, *, first: date | None = None, last: date | None = None) -> None:
    first = first or date.today() - timedelta(days=365)
    last = last or date.today() + timedelta(days=730)
    dp = ft.DatePicker(
        value=datetime.combine(initial, time(12, 0)) if initial else None,
        first_date=datetime.combine(first, time(0, 0)), last_date=datetime.combine(last, time(0, 0)),
        on_change=lambda e: on_pick(_as_date(e.control.value)))
    app.page.show_dialog(dp)


def pick_time(app, initial: time | None, on_pick) -> None:
    tp = ft.TimePicker(value=initial or time(18, 0), on_change=lambda e: on_pick(e.control.value))
    app.page.show_dialog(tp)
