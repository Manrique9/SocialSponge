"""Near You: interactive map with a placemarker per event, a selected-event card and location permission handling."""
import flet as ft
from components.ui import icon_for
import flet_map as ftm

import config
from api import ApiError
from components.ui import (W, badge, banner, caption, icon_btn, link_button, loading, primary_button, screen_title,
                           text)
from screens.base import Screen
from theme import RADIUS_PILL, T
from util import distance_label, is_happening_now, when_short


F = ftm.InteractionFlag
_FLAGS = (F.DRAG | F.FLING_ANIMATION | F.PINCH_MOVE | F.PINCH_ZOOM | F.DOUBLE_TAP_ZOOM | F.SCROLL_WHEEL_ZOOM)


class NearScreen(Screen):
    route = "/near"
    tab = "/near"
    reload_on_return = True

    def __init__(self, app, **params):
        super().__init__(app, **params)
        self.events: list[dict] = []
        self.center = app.last_location or config.DEFAULT_CENTER
        self.me: tuple[float, float] | None = None
        self.loc_status = "unknown"
        self.selected: dict | None = None
        self.card = ft.Container()
        self.banner_box = ft.Container()
        self.map_box = ft.Container(expand=True)

    async def load(self) -> None:
        result = await self.app.get_location()
        self.loc_status = result.status
        self.me = result.coords
        if self.me:
            self.center = self.me
        params = {"limit": 100}
        if self.me:
            params.update(lat=self.me[0], lng=self.me[1], radius_km=config.NEAR_RADIUS_KM * 2, sort="distance")
        self.events = [e for e in await self.app.api.get("/events", **params) if e.get("latitude") is not None]
        if self.selected:
            self.selected = next((e for e in self.events if e["id"] == self.selected["id"]), None)
        self._render(result)

    def _render(self, result=None) -> None:
        recenter = icon_btn(ft.Icons.MY_LOCATION, lambda _=None: self.run(self.recenter), tooltip="My location")
        self.set_header(screen_title("Near You", recenter))
        self.banner_box.content = self._permission_banner(result) if self.loc_status not in ("ok", "unknown") else None
        self.banner_box.padding = ft.Padding.symmetric(horizontal=24, vertical=4) if self.banner_box.content else 0
        self._render_map()
        self._render_card()
        self.body.expand = True
        self.body.scroll = None
        place = ft.Container(text("Denton, Texas", 13, W.W_700), bgcolor=T.p.bg, border_radius=RADIUS_PILL,
                             padding=ft.Padding.symmetric(horizontal=14, vertical=7), top=12, left=16,
                             shadow=ft.BoxShadow(blur_radius=6, color="#33000000"))
        self.body.controls = [self.banner_box, ft.Stack([self.map_box, place,
                                                         ft.Container(self.card, bottom=16, left=16, right=16)],
                                                         expand=True)]

    def _permission_banner(self, result) -> ft.Control | None:
        msgs = {"denied": "Location is off. Allow it to see events around you.",
                "denied_forever": "Location access is blocked. Enable it in Settings.",
                "disabled": "Turn on location services to see what's near you.",
                "unavailable": "Couldn't determine your location."}
        action = None
        if self.loc_status in ("denied_forever", "disabled"):
            action = link_button("Open settings", lambda: self.run(self._open_settings, result))
        elif self.loc_status == "denied":
            action = link_button("Allow", lambda: self.run(self.recenter))
        return banner(msgs.get(self.loc_status, ""), tone="warn", action=action)

    async def _open_settings(self, result) -> None:
        await self.app.open_location_settings(result)

    def _event_marker(self, ev: dict) -> ftm.Marker:
        sel = self.selected is not None and self.selected["id"] == ev["id"]
        pin = ft.Container(
            content=ft.Icon(icon_for(ev["category"]["name"]), size=18 if not sel else 22, color=T.p.on_primary if sel else T.p.primary),
            width=40 if sel else 34, height=40 if sel else 34, border_radius=20, alignment=ft.Alignment.CENTER,
            bgcolor=T.p.primary if sel else T.p.bg, border=ft.Border.all(2, T.p.primary),
            shadow=ft.BoxShadow(blur_radius=6, color="#33000000"),
            on_click=lambda _=None, ev=ev: self._select(ev))
        return ftm.Marker(content=pin, coordinates=ftm.MapLatitudeLongitude(ev["latitude"], ev["longitude"]),
                          width=44, height=44)

    def _render_map(self) -> None:
        layers: list = [ftm.TileLayer(url_template=config.MAP_TILE_URL, user_agent_package_name=config.MAP_USER_AGENT)]
        if self.me:
            layers.append(ftm.CircleLayer(circles=[
                ftm.CircleMarker(radius=9, coordinates=ftm.MapLatitudeLongitude(*self.me), color="#4A90E2",
                                 border_color="#FFFFFF", border_stroke_width=3)]))
        layers.append(ftm.MarkerLayer(markers=[self._event_marker(e) for e in self.events]))
        self.map_box.content = ftm.Map(
            layers=layers, initial_center=ftm.MapLatitudeLongitude(*self.center), initial_zoom=13,
            on_tap=lambda _=None: self._select(None),
            interaction_configuration=ftm.InteractionConfiguration(
                flags=_FLAGS))

    def _render_card(self) -> None:
        ev = self.selected
        if not ev:
            self.card.content = (ft.Container(content=caption(
                f"{len(self.events)} event{'s' if len(self.events) != 1 else ''} nearby. Tap a pin for details.", 13),
                bgcolor=T.p.bg, border_radius=12, padding=12, shadow=ft.BoxShadow(blur_radius=8, color="#22000000"))
                if self.events else ft.Container(content=caption("No mapped events nearby yet.", 13), bgcolor=T.p.bg,
                                                 border_radius=12, padding=12))
            return
        extra = distance_label(ev.get("distance_km"))
        tags = [badge("Happening now")] if is_happening_now(ev) else []
        self.card.content = ft.Container(
            content=ft.Column([
                ft.Row(tags, spacing=6) if tags else ft.Container(height=0),
                text(ev["title"], 16, W.W_700, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS),
                caption(when_short(ev["starts_at"]), 13),
                caption(ev["location_name"] + (f" · {extra}" if extra else ""), 13),
                primary_button("View Event", lambda: self.app.go(f"/event/{ev['id']}"), height=44)], spacing=6),
            bgcolor=T.p.bg, border_radius=16, padding=16, shadow=ft.BoxShadow(blur_radius=12, color="#33000000"))

    def _select(self, ev: dict | None) -> None:
        self.selected = ev
        self._render_map()
        self._render_card()
        self.update()

    async def recenter(self) -> None:
        result = await self.app.get_location()
        self.loc_status = result.status
        if result.coords:
            self.me = self.center = result.coords
        self._render(result)
        self.update()
        if result.status != "ok":
            self.app.toast("Location unavailable", error=True)
