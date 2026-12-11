"""Clubs tab: browse and join / leave clubs, open a club's group chat."""
import flet as ft
from components.ui import icon_for, sticker

from api import ApiError
from components.ui import (W, caption, card, empty_state, outline_button, primary_button, screen_title, secondary_button,
                           text)
from screens.base import Screen
from theme import SCREEN_PAD, T


class ClubsScreen(Screen):
    route = "/clubs"
    tab = "/clubs"
    reload_on_return = True

    def __init__(self, app, **params):
        super().__init__(app, **params)
        self.clubs: list[dict] = []

    async def load(self) -> None:
        self.clubs = await self.app.api.get("/clubs")
        self._render()

    def _render(self) -> None:
        self.set_header(screen_title("Clubs"))
        if not self.clubs:
            self.body.controls = [empty_state(ft.Icons.GROUPS_OUTLINED, "No clubs yet", "Nobody has started one. Admins can add clubs.")]
            return
        mine = [c for c in self.clubs if c["is_member"]]
        rest = [c for c in self.clubs if not c["is_member"]]
        rows: list[ft.Control] = []
        if mine:
            rows += [text("Your clubs", 16, W.W_600)] + [self._card(c) for c in mine]
        if rest:
            rows += [text("Discover clubs", 16, W.W_600)] + [self._card(c) for c in rest]
        self.body.controls = [ft.Container(padding=ft.Padding.symmetric(horizontal=SCREEN_PAD, vertical=8),
                                           content=ft.Column(rows, spacing=10))]

    def _card(self, c: dict) -> ft.Control:
        member = c["is_member"]
        action = (secondary_button("Joined", lambda _=None, c=c: self.run(self.toggle, c), height=36)
                  if member else primary_button("Join", lambda _=None, c=c: self.run(self.toggle, c), height=36))
        sub = f"{c['member_count']} member{'s' if c['member_count'] != 1 else ''}"
        if c.get("category"):
            sub += f" · {c['category']['name']}"
        return card(ft.Row([
            sticker(icon_for(c["name"]), 48, tilt=-0.04 if c["id"] % 2 else 0.04),
            ft.Column([text(c["name"], 14, W.W_600), caption(sub)], spacing=2, expand=True), action], spacing=12,
            vertical_alignment=ft.CrossAxisAlignment.CENTER),
            on_click=(lambda _=None, c=c: self.app.go(f"/chat/club/{c['id']}")) if member else None)

    async def toggle(self, club: dict) -> None:
        try:
            if club["is_member"]:
                updated = await self.app.api.delete(f"/clubs/{club['id']}/join")
            else:
                updated = await self.app.api.post(f"/clubs/{club['id']}/join")
        except ApiError as e:
            self.app.toast(e.message, error=True)
            return
        club.update(updated)
        self._render()
        self.update()
