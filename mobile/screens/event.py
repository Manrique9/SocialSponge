"""Event page (title, topic, host, about, share, RSVP, save) and the attendee list."""
import flet as ft
from components.ui import icon_for

import config
from api import ApiError
from components.dialogs import confirm, sheet
from components.ui import (W, avatar, badge, banner, caption, card, divider, empty_state, gap, h2, icon_btn, info_row,
                           link_button, outline_button, pad_x, primary_button, secondary_button, set_busy,
                           static_chip, text, top_bar)
from screens.base import Screen
from theme import SCREEN_PAD, T
from util import money, relative_time, when_long

STATUS_NOTES = {
    "pending": ("Waiting for approval. Only you can see this until a moderator approves it.", "warn"),
    "flagged": ("This event was flagged for review and is hidden for now.", "warn"),
    "cancelled": ("This event has been cancelled.", "error"),
    "removed": ("This event was removed by a moderator.", "error"),
}


def share_text(ev: dict) -> str:
    return f"{ev['title']}\n{when_long(ev['starts_at'], ev['ends_at'])}\n{ev['location_name']}\n\n{share_link(ev)}"


def share_link(ev: dict) -> str:
    return f"{config.SHARE_BASE_URL}/{ev['id']}"


async def share_event(app, ev: dict) -> None:
    """Open the OS share sheet. If the platform can't, fall back to copying the link."""
    try:
        await app.share.share_text(share_text(ev), title=ev["title"], subject=ev["title"])
    except Exception:
        await app.copy(share_link(ev), "Link copied")


class EventScreen(Screen):
    route = "/event"
    reload_on_return = True

    def __init__(self, app, event_id: int, **params):
        super().__init__(app, event_id=event_id, **params)
        self.event_id = event_id
        self.ev: dict = {}
        self.attendees: list[dict] = []
        self.people: list[dict] = []
        self.rsvp_btn = None

    async def load(self) -> None:
        self.ev = await self.app.api.get(f"/events/{self.event_id}")
        try:
            self.attendees = await self.app.api.get(f"/events/{self.event_id}/attendees")
        except ApiError:
            self.attendees = []
        try:
            self.people = await self.app.api.get(f"/events/{self.event_id}/people")
        except ApiError:
            self.people = []
        self._render()

    # ----- rendering
    def _render(self) -> None:
        ev = self.ev
        live = ev["status"] == "active"
        saved = ev["is_saved"]
        self.set_header(top_bar(
            on_back=self.app.pop,
            actions=[icon_btn(ft.Icons.IOS_SHARE, lambda _=None: self.run(share_event, self.app, self.ev),
                              tooltip="Share"),
                     icon_btn(ft.Icons.BOOKMARK if saved else ft.Icons.BOOKMARK_BORDER,
                              lambda _=None: self.run(self.toggle_save),
                              color=T.p.primary if saved else None, tooltip="Save")] if live else None))

        hero = ft.Container(
            height=170, bgcolor=T.p.primary_tint, alignment=ft.Alignment.CENTER, border_radius=8,
            image=ft.DecorationImage(src=ev["cover_url"], fit=ft.BoxFit.COVER) if ev.get("cover_url") else None,
            content=None if ev.get("cover_url") else ft.Icon(icon_for(ev["category"]["name"]), size=64, color=T.p.primary))
        host = ev["host"]
        rows: list[ft.Control] = []
        if ev["status"] in STATUS_NOTES:
            msg, tone = STATUS_NOTES[ev["status"]]
            rows += [banner(msg, tone=tone), gap(12)]
        rows += [
            hero, gap(16),
            ft.Row([static_chip(ev["category"]["name"]),
                    static_chip(money(ev["price_cents"]))], spacing=8),
            gap(10), text(ev["title"], 22, W.W_700), gap(8),
            ft.Container(ft.Row([avatar(host["display_name"], 36, host.get("avatar_url")),
                                 ft.Column([caption("Hosted by", 11), text(host["display_name"], 14, W.W_600)],
                                           spacing=0, expand=True),
                                 ft.Icon(ft.Icons.CHEVRON_RIGHT, size=20, color=T.p.muted)], spacing=10),
                         on_click=lambda _=None: self.app.go(f"/user/{host['id']}"), ink=True),
            gap(8), divider(), gap(8),
            info_row(ft.Icons.CALENDAR_MONTH_OUTLINED, when_long(ev["starts_at"], ev["ends_at"])),
            info_row(ft.Icons.PLACE_OUTLINED, ev["location_name"]),
            gap(8), divider(), gap(12),
            h2("About"), gap(4), text(ev["description"], 14), gap(16),
            self._going_block(), gap(12), self._people_block(), gap(24)]
        self.body.controls = [ft.Container(padding=ft.Padding.symmetric(horizontal=SCREEN_PAD), content=ft.Column(rows, spacing=0))]
        self._render_footer()

    def _going_block(self) -> ft.Control:
        n = self.ev["interested_count"]
        title = f"{n} interested" if n else "Be the first to say you're interested"
        faces = ft.Row([ft.Container(avatar(a["user"]["display_name"], 32, a["user"].get("avatar_url")),
                                     margin=ft.Margin.only(left=-8 if i else 0))
                        for i, a in enumerate(self.attendees[:5])], spacing=0)
        return card(ft.Row([ft.Column([text(title, 14, W.W_600), caption("See who's going")] if n else
                                      [text(title, 14, W.W_600)], spacing=2, expand=True),
                            faces, ft.Icon(ft.Icons.CHEVRON_RIGHT, size=20, color=T.p.muted)], spacing=8,
                           vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    on_click=(lambda _=None: self.app.go(f"/event/{self.event_id}/attendees")) if n else None)

    def _people_block(self) -> ft.Control:
        """Dropdown listing everyone on this event: the organizer on top, attendees underneath."""
        rows = []
        for p in self.people:
            u = p["user"]
            organizer = p["role"] == "organizer"
            rows.append(ft.Container(
                content=ft.Row([avatar(u["display_name"], 36, u.get("avatar_url")),
                                ft.Column([text(u["display_name"], 14, W.W_600), caption(f"@{u['username']}")],
                                          spacing=1, expand=True),
                                badge("Organizer") if organizer else badge("Attendee", T.p.border, T.p.text_2)],
                               spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                padding=ft.Padding.symmetric(horizontal=4, vertical=6), ink=True,
                on_click=lambda _=None, u=u: self.app.go(f"/user/{u['id']}")))
        return ft.ExpansionTile(
            title=ft.Text(f"People ({len(self.people)})", size=14, weight=W.W_600, color=T.p.text),
            subtitle=ft.Text("Organizer and attendees", size=12, color=T.p.text_2),
            controls=rows, bgcolor=T.p.surface, collapsed_bgcolor=T.p.surface,
            shape=ft.RoundedRectangleBorder(radius=6), collapsed_shape=ft.RoundedRectangleBorder(radius=6),
            controls_padding=ft.Padding.symmetric(horizontal=12, vertical=4))

    def _render_footer(self) -> None:
        ev = self.ev
        if ev["status"] in ("cancelled", "removed"):
            self.set_footer(None)
            return
        buttons: list[ft.Control] = []
        if ev["is_host"]:
            buttons.append(secondary_button("Edit event", lambda: self.app.go(f"/event/{self.event_id}/edit"),
                                            expand=True))
            if ev["status"] != "cancelled":
                buttons.append(outline_button("Attendees", lambda: self.app.go(f"/event/{self.event_id}/attendees"),
                                              expand=True))
        elif ev["status"] == "active":
            if ev["is_interested"]:
                self.rsvp_btn = secondary_button("Interested", lambda: self.run(self.toggle_interest), expand=True, icon=ft.Icons.CHECK)
            else:
                self.rsvp_btn = primary_button("I'm Interested", lambda: self.run(self.toggle_interest), expand=True)
            buttons.append(self.rsvp_btn)
            if ev["price_cents"] > 0:
                buttons.append(outline_button(f"Get ticket · {money(ev['price_cents'])}",
                                              lambda: self.app.go(f"/event/{self.event_id}/checkout"), expand=True))
        if not buttons:
            self.set_footer(None)
            return
        self.set_footer(ft.Container(content=ft.Row(buttons, spacing=12),
                                     padding=ft.Padding.symmetric(horizontal=SCREEN_PAD, vertical=12),
                                     border=ft.Border.only(top=ft.BorderSide(1, T.p.border)), bgcolor=T.p.bg))

    # ----- actions
    async def toggle_interest(self) -> None:
        if self.rsvp_btn:
            set_busy(self.rsvp_btn, True)
            self.update()
        try:
            if self.ev["is_interested"]:
                state = await self.app.api.delete(f"/events/{self.event_id}/interest")
            else:
                state = await self.app.api.post(f"/events/{self.event_id}/interest")
            self.ev["is_interested"] = state["interested"]
            self.ev["interested_count"] = state["interested_count"]
            self.attendees = await self.app.api.get(f"/events/{self.event_id}/attendees")
            self.people = await self.app.api.get(f"/events/{self.event_id}/people")
            if state["interested"]:
                self.app.toast("Added. We'll remind you before it starts.")
        except ApiError as e:
            self.app.toast(e.message, error=True)
        self._render()
        self.update()

    async def toggle_save(self) -> None:
        try:
            if self.ev["is_saved"]:
                await self.app.api.delete(f"/events/{self.event_id}/save")
            else:
                await self.app.api.post(f"/events/{self.event_id}/save")
            self.ev["is_saved"] = not self.ev["is_saved"]
            self.app.toast("Saved to your list" if self.ev["is_saved"] else "Removed from saved")
        except ApiError as e:
            self.app.toast(e.message, error=True)
        self._render()
        self.update()


class AttendeesScreen(Screen):
    """'View interest': everyone who tapped Interested."""
    route = "/event/attendees"

    def __init__(self, app, event_id: int, **params):
        super().__init__(app, event_id=event_id, **params)
        self.event_id = event_id

    async def load(self) -> None:
        people = await self.app.api.get(f"/events/{self.event_id}/attendees")
        self.set_header(top_bar(f"Interested ({len(people)})", on_back=self.app.pop))
        if not people:
            self.body.controls = [empty_state(ft.Icons.PEOPLE, "Nobody yet", "Tap Interested and you're first on the list.")]
            return
        rows = []
        for a in people:
            u = a["user"]
            rows.append(ft.Container(
                content=ft.Row([avatar(u["display_name"], 44, u.get("avatar_url")),
                                ft.Column([text(u["display_name"], 14, W.W_600), caption(f"@{u['username']}")],
                                          spacing=2, expand=True),
                                caption(relative_time(a["interested_at"]))], spacing=12),
                padding=ft.Padding.symmetric(vertical=8), ink=True,
                on_click=lambda _=None, u=u: self.app.go(f"/user/{u['id']}")))
        self.body.controls = [ft.Container(padding=ft.Padding.symmetric(horizontal=SCREEN_PAD, vertical=8),
                                           content=ft.Column(rows, spacing=0))]
