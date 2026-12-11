"""Event Calendar: month grid with a dot on days that have events, and a list for the selected day."""
import calendar as pycal
from datetime import date, datetime, timedelta

import flet as ft

from api import ApiError
from components.ui import (W, caption, empty_state, event_card, gap, icon_btn, loading, pad_x, screen_title, text)
from screens.base import Screen
from theme import SCREEN_PAD, T
from util import MONTH_NAMES, is_happening_now, local_day_start_utc

WEEKDAYS = ["S", "M", "T", "W", "T", "F", "S"]


class CalendarScreen(Screen):
    route = "/calendar"
    tab = "/calendar"
    reload_on_return = True

    def __init__(self, app, **params):
        super().__init__(app, **params)
        today = date.today()
        self.month = today.replace(day=1)
        self.selected = today
        self.counts: dict[str, int] = {}
        self.day_events: list[dict] = []
        self.grid = ft.Column(spacing=4)
        self.day_box = ft.Column(spacing=10)

    async def load(self) -> None:
        await self._load_month()
        await self._load_day()
        self._render()

    async def _load_month(self) -> None:
        offset = int(datetime.now().astimezone().utcoffset().total_seconds() // 60)
        data = await self.app.api.get("/events/calendar/summary", year=self.month.year, month=self.month.month,
                                      tz_offset_minutes=offset)
        self.counts = data["days"]

    async def _load_day(self) -> None:
        d = self.selected
        events = await self.app.api.get("/events", date_from=local_day_start_utc(d),
                                        date_to=local_day_start_utc(d + timedelta(days=1)), limit=50)
        # "Near you" first when we already know where the user is, others after
        loc = self.app.last_location
        if loc:
            near = await self.app.api.get("/events", date_from=local_day_start_utc(d),
                                          date_to=local_day_start_utc(d + timedelta(days=1)), lat=loc[0], lng=loc[1],
                                          radius_km=10, sort="distance", limit=50)
            near_ids = {e["id"] for e in near}
            self.day_events = near + [e for e in events if e["id"] not in near_ids]
            self._near_ids = near_ids
        else:
            self.day_events = events
            self._near_ids = set()

    # ----- rendering
    def _render(self) -> None:
        self.set_header(screen_title("Calendar"))
        self._render_grid()
        self._render_day()
        self.body.controls = [pad_x(ft.Column([self._month_bar(), gap(8), self.grid], spacing=0)), gap(16),
                              pad_x(self.day_box), gap(24)]

    def _month_bar(self) -> ft.Control:
        return ft.Row([icon_btn(ft.Icons.CHEVRON_LEFT, lambda _=None: self._shift(-1)),
                       text(f"{MONTH_NAMES[self.month.month - 1]} {self.month.year}", 16, W.W_700,
                            text_align=ft.TextAlign.CENTER, expand=True),
                       icon_btn(ft.Icons.CHEVRON_RIGHT, lambda _=None: self._shift(1))],
                      vertical_alignment=ft.CrossAxisAlignment.CENTER)

    def _render_grid(self) -> None:
        rows: list[ft.Control] = [ft.Row([ft.Container(caption(w, 12, W.W_600, text_align=ft.TextAlign.CENTER),
                                                       expand=True, alignment=ft.Alignment.CENTER) for w in WEEKDAYS])]
        today = date.today()
        for week in pycal.Calendar(firstweekday=6).monthdatescalendar(self.month.year, self.month.month):
            cells = []
            for d in week:
                in_month = d.month == self.month.month
                sel = d == self.selected
                n = self.counts.get(d.isoformat(), 0) if in_month else 0
                label = text(str(d.day), 14, W.W_600 if sel or d == today else W.W_400,
                             T.p.on_primary if sel else (T.p.text if in_month else T.p.muted))
                dot = ft.Container(width=5, height=5, border_radius=3,
                                   bgcolor=(T.p.on_primary if sel else T.p.primary) if n else None)
                cells.append(ft.Container(
                    content=ft.Column([label, dot], spacing=2, horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                                      alignment=ft.MainAxisAlignment.CENTER),
                    expand=True, height=46, border_radius=12, bgcolor=T.p.primary if sel else None,
                    border=ft.Border.all(1, T.p.primary) if d == today and not sel else None,
                    on_click=(lambda _=None, d=d: self._select(d)) if in_month else None))
            rows.append(ft.Row(cells, spacing=2))
        self.grid.controls = rows

    def _render_day(self) -> None:
        d = self.selected
        title = "Today" if d == date.today() else f"{MONTH_NAMES[d.month - 1]} {d.day}"
        rows: list[ft.Control] = [text(title, 16, W.W_600)]
        if not self.day_events:
            rows.append(empty_state(ft.Icons.EVENT_BUSY_OUTLINED, "Free day", "Nothing on this date. Pick another or post your own."))
        else:
            near = [e for e in self.day_events if e["id"] in self._near_ids]
            other = [e for e in self.day_events if e["id"] not in self._near_ids]
            if near:
                rows.append(caption("NEAR YOU", 11, W.W_700))
                rows += [self._row(e) for e in near]
            if other:
                if near:
                    rows.append(caption("OTHER EVENTS", 11, W.W_700))
                rows += [self._row(e) for e in other]
        self.day_box.controls = rows

    def _row(self, e: dict) -> ft.Control:
        return event_card(e, lambda _=None, e=e: self.app.go(f"/event/{e['id']}"),
                          badge_text="Now" if is_happening_now(e) else None)

    # ----- interaction
    def _shift(self, delta: int) -> None:
        m = self.month.month - 1 + delta
        self.month = date(self.month.year + m // 12, m % 12 + 1, 1)
        self.selected = date.today() if (self.month.year, self.month.month) == (date.today().year, date.today().month) \
            else self.month
        self.run(self._reload)

    def _select(self, d: date) -> None:
        self.selected = d
        self.run(self._reload_day)

    async def _reload(self) -> None:
        try:
            await self._load_month()
            await self._load_day()
        except ApiError as e:
            self.app.toast(e.message, error=True)

        # Update the calendar and month title
        # Actualizar el calendario y el titulo del mes
        self._render()
        self.update()

    async def _reload_day(self) -> None:
        self._render_grid()
        self.day_box.controls = [loading(100)]
        self.update()
        try:
            await self._load_day()
        except ApiError as e:
            self.app.toast(e.message, error=True)
        self._render_day()
        self.update()
