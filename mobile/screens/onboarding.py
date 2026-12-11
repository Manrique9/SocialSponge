"""Onboarding: three intro slides, then 'What are you into?' interests. Skip is available on every step."""
import flet as ft
from components.ui import sticker

from api import ApiError
from components.interests import InterestPicker
from components.ui import W, caption, gap, h1, link_button, primary_button, set_busy, text
from screens.base import Screen
from screens.splash import logo_mark
from theme import SCREEN_PAD, T

SLIDES = [
    (ft.Icons.CELEBRATION, "See what's on in Denton", "Shows, study groups, pickup games. Whatever's happening around campus and the Square."),
    (ft.Icons.EXPLORE_OUTLINED, "What's close to you", "A live map of events near wherever you're standing. Walk over."),
    (ft.Icons.HANDSHAKE_OUTLINED, "Throw your own thing", "Post an event, join a club, find the people who'd actually show up."),
]


class OnboardingScreen(Screen):
    route = "/onboarding"

    def __init__(self, app, **params):
        super().__init__(app, **params)
        self.step = 0  # 0..2 slides, 3 interests
        self.picker: InterestPicker | None = None
        self.btn = primary_button("Next", lambda: self.run(self.next), expand=True)
        self.skip = link_button("Skip", lambda: self.run(self.finish, False), T.p.text_2, size=14)

    async def load(self) -> None:
        interests = await self.app.api.get("/interests")
        mine = await self.app.api.get("/me/interests")
        self.picker = InterestPicker(interests, {i["id"] for i in mine if not i["is_custom"]},
                                     [i["name"] for i in mine if i["is_custom"]], on_change=self._sync_button)
        self._render()

    def _dots(self) -> ft.Control:
        return ft.Row([ft.Container(width=22 if i == self.step else 8, height=8, border_radius=4,
                                    bgcolor=T.p.primary if i == self.step else T.p.border,
                                    animate_size=200) for i in range(4)],
                      alignment=ft.MainAxisAlignment.CENTER, spacing=6)

    def _sync_button(self) -> None:
        if self.step == 3:
            self.btn.disabled = not self.picker.has_selection
            try:
                self.btn.update()
            except RuntimeError:
                pass

    def _render(self) -> None:
        top = ft.Container(content=ft.Row([self.skip], alignment=ft.MainAxisAlignment.END),
                           padding=ft.Padding.only(left=24, right=24, top=12))
        if self.step < 3:
            icon, title, sub = SLIDES[self.step]
            hero = ft.Container(
                content=ft.Column([sticker(icon, 132, tilt=(-0.07, 0.05, -0.03)[self.step]),
                                   gap(28), h1(title, text_align=ft.TextAlign.CENTER),
                                   caption(sub, 14, text_align=ft.TextAlign.CENTER)],
                                  horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=8),
                padding=ft.Padding.symmetric(horizontal=SCREEN_PAD), alignment=ft.Alignment.CENTER, height=480)
            self.btn.disabled = False
            self._set_label("Next")
            self.body.controls = [hero]
        else:
            self.body.controls = [ft.Container(padding=ft.Padding.symmetric(horizontal=SCREEN_PAD), content=ft.Column([
                gap(20), h1("What are you into?"), caption("Pick a few. You can change them later.", 14),
                gap(16), self.picker.control, gap(24)], spacing=4))]
            self._set_label("Continue")
            self._sync_button()
        self.set_header(top)
        self.set_footer(ft.Container(
            padding=ft.Padding.symmetric(horizontal=SCREEN_PAD, vertical=16),
            content=ft.Column([self._dots(), ft.Row([self.btn])], spacing=16)))

    def _set_label(self, label: str) -> None:
        self.btn.data = (label, self.btn.data[1])
        self.btn.content = ft.Text(label, size=15, weight=W.W_600, color=self.btn.data[1])

    async def next(self) -> None:
        if self.step < 3:
            self.step += 1
            self._render()
            self.update()
        else:
            await self.finish(True)

    async def finish(self, save_interests: bool) -> None:
        """Skip (save_interests=False) or Continue (True): mark onboarding done, then go home."""
        set_busy(self.btn, True)
        self.update()
        try:
            if save_interests and self.picker and self.picker.has_selection:
                await self.app.api.put("/me/interests", {"interest_ids": sorted(self.picker.selected),
                                                         "custom": self.picker.customs})
            await self.app.update_settings(onboarding_completed=True)
            await self.app.refresh_account()
            self.app.go_root("/home")
        except ApiError as e:
            self.app.toast(e.message, error=True)
            set_busy(self.btn, False)
            self.update()
