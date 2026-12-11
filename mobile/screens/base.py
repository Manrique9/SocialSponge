"""Base class every screen derives from."""
import flet as ft

from api import ApiError
from components import nav
from components.ui import error_state, loading
from theme import T


class Screen:
    """A screen owns one ft.View. Subclasses fill `self.body` (scrolling) and optionally
    `self.header` / `self.footer` (fixed) in `load()`, which runs after the screen is pushed."""

    route: str = "/"
    tab: str | None = None  # set on the six bottom-tab roots

    def __init__(self, app, **params):
        self.app = app
        self.params = params
        self.active = True
        self.header = ft.Container()
        self.body = ft.Column(scroll=ft.ScrollMode.AUTO, expand=True, spacing=0)
        self.footer = ft.Container(visible=False)
        extra = nav.tab_bar(app, self.tab) if self.tab else {}
        self.view = ft.View(
            route=self.route, padding=0, spacing=0, bgcolor=T.p.bg,
            controls=[ft.SafeArea(expand=True, avoid_intrusions_bottom=not self.tab,
                                  content=ft.Column([self.header, self.body, self.footer], spacing=0, expand=True))],
            **extra)

    # ----- lifecycle
    async def start(self) -> None:
        """Called once the view is on screen. Shows a spinner, runs load(), shows errors nicely."""
        self.body.controls = [loading(300)]
        self.app.page.update()
        await self.refresh()

    async def refresh(self) -> None:
        try:
            await self.load()
        except ApiError as e:
            self.body.controls = [error_state(e.message, lambda: self.app.page.run_task(self.start))]
        self.app.page.update()

    async def load(self) -> None:  # override
        pass

    def on_close(self) -> None:
        self.active = False

    # ----- helpers
    def set_header(self, control: ft.Control) -> None:
        self.header.content = control

    def set_footer(self, control: ft.Control | None) -> None:
        self.footer.content = control
        self.footer.visible = control is not None

    def update(self) -> None:
        self.app.page.update()

    def run(self, coro_fn, *args) -> None:
        """Schedule an async handler from a sync callback."""
        self.app.page.run_task(coro_fn, *args)
