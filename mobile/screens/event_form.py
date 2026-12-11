"""Create / edit / cancel an event, with required-field validation before anything is sent."""
from datetime import date, datetime, time

import flet as ft

from api import ApiError
from components.dialogs import confirm, prompt
from components.pickers import pick_date, pick_time
from components.ui import (W, apply_errors, banner, caption, danger_outline_button, dropdown, field, gap, labeled,
                           link_button, picker_field, primary_button, set_busy, text, top_bar)
from screens.base import Screen
from theme import SCREEN_PAD, T
from util import fmt_date, fmt_time, parse_dt, to_utc_iso


class EventFormScreen(Screen):
    route = "/event/new"

    def __init__(self, app, event_id: int | None = None, admin: bool = False, **params):
        super().__init__(app, event_id=event_id, admin=admin, **params)
        self.event_id = event_id
        self.admin = admin  # moderators edit via /admin/events/{id}
        self.existing: dict | None = None
        self.categories: list[dict] = []
        self.day: date | None = None
        self.start_t: time | None = None
        self.end_t: time | None = None
        self.coords: tuple[float, float] | None = None
        self.errors: dict[str, str] = {}
        self.title = field("e.g. Sunset Photo Walk", max_length=120)
        self.location = field("Where is it?", max_length=200)
        self.about = field("Tell people what to expect", multiline=True, min_lines=4, max_length=2000)
        self.price = field("0.00", keyboard=ft.KeyboardType.NUMBER, prefix=ft.Text("$ ", size=14, color=T.p.text))
        self.cover = field("https://… (optional)")
        self.category: str | None = None
        self.btn = primary_button("Create event", lambda: self.run(self.submit), expand=True)

    @property
    def editing(self) -> bool:
        return self.event_id is not None

    async def load(self) -> None:
        self.categories = await self.app.api.get("/categories")
        if self.editing and self.existing is None:
            self.existing = await self.app.api.get(f"/events/{self.event_id}")
            ev = self.existing
            self.title.value, self.location.value, self.about.value = ev["title"], ev["location_name"], ev["description"]
            self.price.value = f"{ev['price_cents'] / 100:.2f}" if ev["price_cents"] else ""
            self.cover.value = ev.get("cover_url") or ""
            self.category = str(ev["category"]["id"])
            s = parse_dt(ev["starts_at"])
            self.day, self.start_t = s.date(), s.time()
            self.end_t = parse_dt(ev["ends_at"]).time() if ev.get("ends_at") else None
            if ev.get("latitude") is not None:
                self.coords = (ev["latitude"], ev["longitude"])
        self._render()

    # ----- rendering
    def _render(self) -> None:
        self.set_header(top_bar("Edit Event" if self.editing else "Create Event", on_back=self.app.pop))
        e = self.errors
        for f, key in ((self.title, "title"), (self.location, "location_name"), (self.about, "description"),
                       (self.price, "price_cents"), (self.cover, "cover_url")):
            f.error = e.get(key)
        cat = dropdown([(str(c["id"]), c["name"]) for c in self.categories], self.category,
                       self._set_category, "Choose a topic")
        cat.error = e.get("category_id")
        loc_note = (f"Pinned on the map ({self.coords[0]:.4f}, {self.coords[1]:.4f})" if self.coords
                    else "Add a map pin so people can find it on Near You.")
        self.body.controls = [ft.Container(padding=ft.Padding.symmetric(horizontal=SCREEN_PAD, vertical=8), content=ft.Column([
            labeled("Title *", self.title), labeled("Topic *", cat),
            labeled("Location *", self.location),
            ft.Row([caption(loc_note, 12, expand=True),
                    link_button("Use my location", lambda: self.run(self.use_my_location))]),
            labeled("Date *", picker_field(fmt_date(self.day) if self.day else "", "Pick a date", self._pick_day,
                                           icon=ft.Icons.CALENDAR_TODAY, error=e.get("starts_at"))),
            ft.Row([ft.Container(labeled("Starts *", picker_field(fmt_time(datetime.combine(date.today(), self.start_t))
                                                                 if self.start_t else "", "Start time", self._pick_start,
                                                                 icon=ft.Icons.SCHEDULE)), expand=True),
                    ft.Container(labeled("Ends", picker_field(fmt_time(datetime.combine(date.today(), self.end_t))
                                                              if self.end_t else "", "Optional", self._pick_end,
                                                              icon=ft.Icons.SCHEDULE, error=e.get("ends_at"))),
                                 expand=True)], spacing=12, vertical_alignment=ft.CrossAxisAlignment.START),
            labeled("About *", self.about), labeled("Ticket price (USD)", self.price),
            caption("Leave blank for a free event.", 12), labeled("Cover image link", self.cover),
            *self._cancel_button(), gap(24)], spacing=14))]
        self.btn.data = ("Save changes" if self.editing else "Create event", self.btn.data[1])
        set_busy(self.btn, False)
        self.set_footer(ft.Container(padding=ft.Padding.symmetric(horizontal=SCREEN_PAD, vertical=12),
                                     content=ft.Row([self.btn]),
                                     border=ft.Border.only(top=ft.BorderSide(1, T.p.border)), bgcolor=T.p.bg))

    def _cancel_button(self) -> list[ft.Control]:
        if self.editing and not self.admin and self.existing and self.existing["status"] not in ("cancelled", "removed"):
            return [gap(8), danger_outline_button("Cancel this event", lambda: self.run(self.cancel_event))]
        return []

    def _redraw(self) -> None:
        self._render()
        self.update()

    # ----- inputs
    def _set_category(self, e) -> None:
        self.category = e.control.value
        self.errors.pop("category_id", None)

    def _pick_day(self, _=None) -> None:
        pick_date(self.app, self.day, self._set_day, first=date.today())

    def _set_day(self, d) -> None:
        self.day = d
        self.errors.pop("starts_at", None)
        self._redraw()

    def _pick_start(self, _=None) -> None:
        pick_time(self.app, self.start_t, self._set_start)

    def _set_start(self, t) -> None:
        self.start_t = t
        self.errors.pop("starts_at", None)
        self._redraw()

    def _pick_end(self, _=None) -> None:
        pick_time(self.app, self.end_t, self._set_end)

    def _set_end(self, t) -> None:
        self.end_t = t
        self.errors.pop("ends_at", None)
        self._redraw()

    async def use_my_location(self) -> None:
        r = await self.app.get_location()
        if r.coords:
            self.coords = r.coords
            self._redraw()
            self.app.toast("Pinned to your current location")
        else:
            self.app.toast("Couldn't get your location. Check your location permission.", error=True)

    # ----- validation + submit
    def validate(self) -> dict[str, str]:
        err: dict[str, str] = {}
        if len((self.title.value or "").strip()) < 3:
            err["title"] = "Give your event a title (at least 3 characters)"
        if not self.category:
            err["category_id"] = "Choose a topic"
        if len((self.location.value or "").strip()) < 2:
            err["location_name"] = "Where is it happening?"
        if len((self.about.value or "").strip()) < 10:
            err["description"] = "Tell people a bit more (at least 10 characters)"
        if not self.day or not self.start_t:
            err["starts_at"] = "Pick a date and start time"
        else:
            start = datetime.combine(self.day, self.start_t)
            if not self.editing and start <= datetime.now():
                err["starts_at"] = "Start time must be in the future"
            if self.end_t and datetime.combine(self.day, self.end_t) <= start:
                err["ends_at"] = "End time must be after the start"
        raw = (self.price.value or "").strip().lstrip("$")
        if raw:
            try:
                if float(raw) < 0 or float(raw) > 1000:
                    err["price_cents"] = "Price must be between $0 and $1,000"
            except ValueError:
                err["price_cents"] = "Enter a number like 12.50"
        return err

    def payload(self) -> dict:
        start = datetime.combine(self.day, self.start_t)
        raw = (self.price.value or "").strip().lstrip("$")
        data = {
            "title": self.title.value.strip(), "category_id": int(self.category),
            "location_name": self.location.value.strip(), "description": self.about.value.strip(),
            "starts_at": to_utc_iso(start),
            "ends_at": to_utc_iso(datetime.combine(self.day, self.end_t)) if self.end_t else None,
            "price_cents": round(float(raw) * 100) if raw else 0,
            "cover_url": (self.cover.value or "").strip() or None}
        if self.coords:
            data["latitude"], data["longitude"] = self.coords
        return data

    async def submit(self) -> None:
        self.errors = self.validate()
        if self.errors:
            self._redraw()
            self.app.toast("Please fix the highlighted fields", error=True)
            return
        set_busy(self.btn, True)
        self.update()
        try:
            data = self.payload()
            if self.editing:
                path = f"/admin/events/{self.event_id}" if self.admin else f"/events/{self.event_id}"
                ev = await self.app.api.patch(path, data)
                self.app.toast("Event updated")
            else:
                ev = await self.app.api.post("/events", data)
                self.app.toast("Posted. It's live.")
        except ApiError as e:
            if e.fields:
                mapped = {k: v for k, v in e.fields.items()}
                self.errors = mapped
                known = {"title", "category_id", "location_name", "description", "starts_at", "ends_at",
                         "price_cents", "cover_url"}
                if not (set(mapped) & known):
                    self.app.toast(e.message, error=True)
            else:
                self.app.toast(e.message, error=True)
            self._redraw()
            return
        self.app.pop()
        if not self.editing:
            self.app.go(f"/event/{ev['id']}")

    async def cancel_event(self) -> None:
        ok = await confirm(self.app, "Cancel this event?",
                           "Everyone who showed interest will be notified. This can't be undone.",
                           "Yes, cancel event", "Keep event", danger=True)
        if not ok:
            return
        try:
            await self.app.api.post(f"/events/{self.event_id}/cancel")
        except ApiError as e:
            self.app.toast(e.message, error=True)
            return
        self.app.toast("Event cancelled")
        self.app.pop()
