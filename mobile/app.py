"""App: navigation stack, session, theme, location, push permission and native services."""
import asyncio
import json
import re
from dataclasses import dataclass

import flet as ft

import config
from api import Api, ApiError, SecureTokens
from components.dialogs import toast
from theme import T


@dataclass
class Entry:
    cls: type
    params: dict
    screen: object


@dataclass
class LocationResult:
    status: str  # ok | denied | denied_forever | disabled | unavailable
    coords: tuple[float, float] | None = None


class App:
    def __init__(self, page: ft.Page, api: Api | None = None, services: dict | None = None):
        self.page = page
        self.user: dict | None = None
        self.settings: dict = {"theme": "system", "language": "en", "push_enabled": True,
                               "reminders_enabled": True, "onboarding_completed": False}
        self.stack: list[Entry] = []
        self.last_location: tuple[float, float] | None = None
        self._routes: list | None = None

        s = services if services is not None else self._make_services()
        self.share, self.geo = s.get("share"), s.get("geo")
        self.perms, self.launcher, self.clipboard = s.get("perms"), s.get("launcher"), s.get("clipboard")
        self.prefs = s.get("prefs")
        tokens = SecureTokens(s["storage"]) if s.get("storage") else None
        if tokens is None:
            from api import MemoryTokens
            tokens = MemoryTokens()
        platform = str(getattr(page, "platform", "") or "")
        self.api = api or Api(config.api_url(platform), tokens, on_logout=self.force_logout)

    @staticmethod
    def _make_services() -> dict:
        """Native services register themselves with the current page when constructed."""
        import flet_geolocator as ftg
        import flet_permission_handler as ftp
        import flet_secure_storage as ftss
        return {"share": ft.Share(), "geo": ftg.Geolocator(), "perms": ftp.PermissionHandler(),
                "launcher": ft.UrlLauncher(), "clipboard": ft.Clipboard(), "prefs": ft.SharedPreferences(),
                "storage": ftss.SecureStorage()}

    # ------------------------------------------------------------------ routing
    def _route_table(self) -> list:
        if self._routes is None:
            from screens import ROUTES
            self._routes = [(re.compile(f"^{p}$"), f) for p, f in ROUTES]
        return self._routes

    def resolve(self, route: str):
        for rx, factory in self._route_table():
            m = rx.match(route)
            if m:
                return factory(m)
        raise ValueError(f"Unknown route: {route}")

    def _make(self, cls, params) -> Entry:
        return Entry(cls, params, cls(self, **params))

    def render(self) -> None:
        views = self.page.views
        views.clear()
        views.extend(e.screen.view for e in self.stack)
        self.page.update()

    def _start(self, entry: Entry) -> None:
        self.page.run_task(entry.screen.start)

    def push(self, cls, **params) -> None:
        entry = self._make(cls, params)
        self.stack.append(entry)
        self.render()
        self._start(entry)

    def replace_top(self, cls, **params) -> None:
        if self.stack:
            self.stack.pop().screen.on_close()
        self.push(cls, **params)

    def reset(self, cls, **params) -> None:
        for e in self.stack:
            e.screen.on_close()
        self.stack = []
        self.push(cls, **params)

    def go(self, route: str) -> None:
        cls, params = self.resolve(route)
        self.push(cls, **params)

    def go_tab(self, route: str) -> None:
        if self.stack and self.stack[-1].screen.tab == route and len(self.stack) == 1:
            return
        cls, params = self.resolve(route)
        self.reset(cls, **params)

    def pop(self) -> None:
        if len(self.stack) > 1:
            self.stack.pop().screen.on_close()
            self.render()
            top = self.stack[-1].screen
            if getattr(top, "reload_on_return", False):
                self.page.run_task(top.refresh)

    def pop_to_root(self) -> None:
        while len(self.stack) > 1:
            self.stack.pop().screen.on_close()
        self.render()

    def rebuild(self) -> None:
        """Re-create every screen (used after a theme change, since colours are read at build time)."""
        old, self.stack = self.stack, []
        for e in old:
            e.screen.on_close()
            self.stack.append(self._make(e.cls, e.params))
        self.render()
        for e in self.stack:
            self._start(e)

    # ------------------------------------------------------------------ session
    def toast(self, message: str, error: bool = False) -> None:
        toast(self, message, error=error)

    async def restore_session(self) -> bool:
        """True if saved tokens are valid. Loads profile + settings."""
        if not await self.api.load_tokens():
            return False
        try:
            await self.refresh_account()
            return True
        except ApiError as e:
            if e.status == 0:  # offline: keep tokens, let the user retry
                raise
            await self.api.clear_tokens()
            return False

    async def refresh_account(self) -> None:
        self.user = await self.api.get("/me")
        self.settings = await self.api.get("/me/settings")
        T.apply(self.page, self.settings["theme"])

    async def sign_in(self, token_payload: dict) -> None:
        await self.api.set_tokens(token_payload["access_token"], token_payload["refresh_token"])
        await self.refresh_account()
        self.enter_app()

    def enter_app(self) -> None:
        if not self.settings.get("onboarding_completed"):
            self.go_root("/onboarding")
        else:
            self.go_root("/home")

    def go_root(self, route: str) -> None:
        cls, params = self.resolve(route)
        self.reset(cls, **params)

    async def logout(self) -> None:
        await self.api.clear_tokens()
        self.user = None
        T.apply(self.page, "system")
        self.go_root("/login")

    async def force_logout(self) -> None:
        """Called by the API client when a refresh fails (session revoked or expired)."""
        if self.user is not None:
            self.user = None
            await self.api.clear_tokens()
            self.go_root("/login")
            self.toast("Your session expired. Please log in again.", error=True)

    @property
    def is_admin(self) -> bool:
        return bool(self.user and self.user.get("role") == "admin")

    # ------------------------------------------------------------------ settings & theme
    async def update_settings(self, **changes) -> dict:
        self.settings = await self.api.patch("/me/settings", changes)
        return self.settings

    async def set_theme(self, mode: str) -> None:
        await self.update_settings(theme=mode)
        T.apply(self.page, mode)
        self.rebuild()

    def on_platform_brightness(self) -> None:
        if T.mode == "system":
            T.apply(self.page, "system")
            self.rebuild()

    # ------------------------------------------------------------------ location
    async def get_location(self, *, ask: bool = True) -> LocationResult:
        """Resolve the device location, requesting permission when allowed.
        SC_DEV_LOCATION overrides it for simulators/desktop."""
        dev = config.dev_location()
        if dev:
            self.last_location = dev
            return LocationResult("ok", dev)
        if self.geo is None:
            return LocationResult("unavailable")
        try:
            import flet_geolocator as ftg
            S = ftg.GeolocatorPermissionStatus
            if not await self.geo.is_location_service_enabled():
                return LocationResult("disabled")
            status = await self.geo.get_permission_status()
            if status in (S.DENIED, S.UNABLE_TO_DETERMINE) and ask:
                status = await self.geo.request_permission()
            if status == S.DENIED_FOREVER:
                return LocationResult("denied_forever")
            if status in (S.WHILE_IN_USE, S.ALWAYS):
                pos = await self.geo.get_current_position()
                self.last_location = (pos.latitude, pos.longitude)
                return LocationResult("ok", self.last_location)
            return LocationResult("denied")
        except Exception:
            return LocationResult("unavailable")

    async def open_location_settings(self, result: LocationResult) -> None:
        try:
            if result.status == "disabled":
                await self.geo.open_location_settings()
            else:
                await self.geo.open_app_settings()
        except Exception:
            pass

    # ------------------------------------------------------------------ push notifications
    async def notifications_allowed(self) -> bool:
        """Whether the OS currently lets us show notifications (assume yes where unsupported)."""
        if self.perms is None:
            return True
        try:
            import flet_permission_handler as ftp
            st = await self.perms.get_status(ftp.Permission.NOTIFICATION)
            return st in (ftp.PermissionStatus.GRANTED, ftp.PermissionStatus.PROVISIONAL, ftp.PermissionStatus.LIMITED)
        except Exception:
            return True

    async def request_notifications(self) -> str:
        """Ask the OS for notification permission -> granted | denied | permanent."""
        if self.perms is None:
            return "granted"
        try:
            import flet_permission_handler as ftp
            st = await self.perms.request(ftp.Permission.NOTIFICATION)
            if st in (ftp.PermissionStatus.GRANTED, ftp.PermissionStatus.PROVISIONAL, ftp.PermissionStatus.LIMITED):
                return "granted"
            return "permanent" if st == ftp.PermissionStatus.PERMANENTLY_DENIED else "denied"
        except Exception:
            return "granted"

    async def open_os_settings(self) -> None:
        try:
            await self.perms.open_app_settings()
        except Exception:
            pass

    # ------------------------------------------------------------------ small native helpers
    async def open_url(self, url: str) -> None:
        try:
            await self.launcher.launch_url(url)
        except Exception:
            self.toast("Couldn't open that link", error=True)

    async def copy(self, value: str, message: str = "Copied") -> None:
        try:
            await self.clipboard.set(value)
            self.toast(message)
        except Exception:
            self.toast("Couldn't copy", error=True)

    async def pref_get_json(self, key: str, default):
        try:
            raw = await self.prefs.get(key)
            return json.loads(raw) if raw else default
        except Exception:
            return default

    async def pref_set_json(self, key: str, value) -> None:
        try:
            await self.prefs.set(key, json.dumps(value))
        except Exception:
            pass

    async def run_guarded(self, coro) -> None:
        """Await a coroutine and show API errors as toasts (for button handlers)."""
        try:
            await coro
        except ApiError as e:
            self.toast(e.message, error=True)


async def sleep(seconds: float) -> None:
    await asyncio.sleep(seconds)
