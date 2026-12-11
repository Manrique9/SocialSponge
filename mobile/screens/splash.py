"""Welcome / loading screen: logo, wordmark, progress bar while the saved session is restored."""
import asyncio

import flet as ft

from api import ApiError
from components.ui import W, caption, display, error_state, primary_button, text
from screens.base import Screen
from theme import T


def logo_mark(size: float = 96) -> ft.Control:
    """Three overlapping circles: the SocialSponge mark."""
    d = size * 0.62

    def ring(left, top, color, op):
        return ft.Container(width=d, height=d, left=left, top=top, border_radius=d / 2, bgcolor=color, opacity=op)

    return ft.Stack([ring(0, size * 0.05, T.p.primary, 0.9), ring(size - d, size * 0.05, T.p.accent, 0.9),
                     ring((size - d) / 2, size - d, T.p.primary, 0.55)], width=size, height=size)


class SplashScreen(Screen):
    route = "/"

    def __init__(self, app, **params):
        super().__init__(app, **params)
        self.track = ft.ProgressBar(width=120, height=4, color=T.p.primary, bgcolor=T.p.surface, value=None)
        self.status = caption("Loading", 12, text_align=ft.TextAlign.CENTER)
        pores = [(300, -70, 190), (-52, 700, 140), (338, 650, 52), (40, 170, 26)]
        deco = [ft.Container(width=s, height=s, left=x, top=y, border_radius=s / 2, bgcolor=T.p.primary_tint)
                for x, y, s in pores]
        brand = ft.Column([logo_mark(), ft.Container(height=24),
                           display("SocialSponge", 28),
                           caption("What's happening in Denton.", 13)],
                          horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=4)
        self.stage = ft.Container(content=brand, alignment=ft.Alignment.CENTER, expand=True)
        loader = ft.Column([self.track, self.status], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=14)
        self.view.controls = [ft.Container(expand=True, bgcolor=T.p.bg, content=ft.Stack(
            deco + [self.stage, ft.Container(content=loader, alignment=ft.Alignment.BOTTOM_CENTER,
                                             padding=ft.Padding.only(bottom=64), left=0, right=0, bottom=0)],
            expand=True))]

    async def start(self) -> None:
        self.app.page.update()
        await self.boot()

    async def boot(self) -> None:
        try:
            minimum = asyncio.create_task(asyncio.sleep(1.0))  # let the logo breathe
            signed_in = await self.app.restore_session()
            await minimum
        except ApiError as e:
            self.stage.content = error_state(e.message)
            self.track.visible = False
            self.status.value = ""
            self.view.controls[0].content.controls.append(ft.Container(
                content=ft.Container(primary_button("Try again", lambda: self.run(self._retry)), width=200),
                alignment=ft.Alignment.BOTTOM_CENTER, padding=ft.Padding.only(bottom=120), left=0, right=0, bottom=0))
            self.app.page.update()
            return
        if signed_in:
            self.app.enter_app()
        else:
            self.app.go_root("/login")

    async def _retry(self) -> None:
        self.app.reset(SplashScreen)
