"""Dashboard: greeting + notifications bell, search, category chips, this week, recommended for you."""
import asyncio
from datetime import datetime, timedelta

import flet as ft
from components.ui import display

from api import ApiError
from components.dialogs import sheet
from components.ui import (W, avatar, caption, chip, chip_scroller, divider, empty_state, event_card, event_tile, gap,
                           h2, link_button, loading, pad_x, search_pill, section_header, text)
from screens.base import Screen
from theme import SCREEN_PAD, T
from util import relative_time, to_utc_iso


class DashboardScreen(Screen):
    route = "/home"
    tab = "/home"
    reload_on_return = True

    def __init__(self, app, **params):
        super().__init__(app, **params)
        self.category_id: int | None = None
        self.categories: list[dict] = []
        self.week: list[dict] = []
        self.week_title = "This Week"
        self.recs: list[dict] = []
        self.unread = 0
        self.week_box = ft.Column(spacing=10)

    async def load(self) -> None:
        self.categories, self.recs, notes = await asyncio.gather(
            self.app.api.get("/categories"), self.app.api.get("/events/recommended", limit=10),
            self.app.api.get("/notifications", limit=1))
        self.unread = notes["unread_count"]
        await self._load_week()
        self._render()

    async def _load_week(self) -> None:
        now = datetime.now().astimezone()
        cat = [self.category_id] if self.category_id else None
        self.week = await self.app.api.get("/events", date_from=to_utc_iso(now), date_to=to_utc_iso(now + timedelta(days=7)),
                                           category_id=cat, limit=20)
        self.week_title = "This Week"
        if not self.week:  # quiet week: fall back to whatever is coming up
            self.week = await self.app.api.get("/events", category_id=cat, limit=5)
            self.week_title = "Upcoming"

    # ----- rendering
    def _bell(self) -> ft.Control:
        icon = ft.IconButton(icon=ft.Icons.NOTIFICATIONS_NONE, icon_color=T.p.text, icon_size=24,
                             on_click=lambda _=None: self.run(self.open_notifications))
        dot = ft.Container(width=9, height=9, border_radius=5, bgcolor=T.p.primary, right=10, top=10,
                           visible=self.unread > 0)
        return ft.Stack([icon, dot], width=48, height=48)

    def _render(self) -> None:
        name = (self.app.user or {}).get("display_name", "there").split(" ")[0]
        self.set_header(ft.Container(
            padding=ft.Padding.only(left=24, right=16, top=8),
            content=ft.Row([display(f"Hey {name}", 18, expand=True), self._bell(),
                            ft.Container(avatar((self.app.user or {}).get("display_name", "?"), 32,
                                               (self.app.user or {}).get("avatar_url")),
                                         on_click=lambda _=None: self.app.go_tab("/profile"))],
                           vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=4)))
        chips = [chip("All", self.category_id is None, lambda _=None: self._pick_cat(None))]
        chips += [chip(c["name"], self.category_id == c["id"], lambda _=None, c=c: self._pick_cat(c["id"]))
                  for c in self.categories]
        self._render_week()
        recs = (ft.Row([event_tile(e, lambda _=None, e=e: self.app.go(f"/event/{e['id']}")) for e in self.recs],
                       scroll=ft.ScrollMode.AUTO, spacing=12) if self.recs else
                empty_state(ft.Icons.FAVORITE_BORDER, "Nothing picked for you yet", "Add a few interests and we'll stop guessing.",
                            link_button("Edit interests", lambda: self.app.go("/settings/interests"))))
        self.body.controls = [
            gap(8), pad_x(search_pill(on_click=lambda: self.app.go("/search"))), gap(16),
            ft.Container(chip_scroller(chips), padding=ft.Padding.symmetric(horizontal=SCREEN_PAD)), gap(20),
            pad_x(self.week_box), gap(24),
            pad_x(section_header("Recommended for You")), gap(10),
            ft.Container(recs, padding=ft.Padding.symmetric(horizontal=SCREEN_PAD)), gap(8),
            pad_x(ft.Row([link_button("Browse all categories", lambda: self.app.go("/categories"))])), gap(24)]

    def _render_week(self) -> None:
        rows: list[ft.Control] = [section_header(self.week_title, "See all", lambda: self.app.go("/search"))]
        if self.week:
            rows += [event_card(e, lambda _=None, e=e: self.app.go(f"/event/{e['id']}")) for e in self.week]
        else:
            rows.append(empty_state(ft.Icons.CALENDAR_MONTH_OUTLINED, "Quiet week", "Nobody's posted anything yet. Be the first.",
                                    link_button("Create an event", lambda: self.app.go("/event/new"))))
        self.week_box.controls = rows

    def _pick_cat(self, cat_id: int | None) -> None:
        self.category_id = cat_id
        self.run(self._reload_week)

    async def _reload_week(self) -> None:
        self.week_box.controls = [loading(120)]
        self.update()
        try:
            await self._load_week()
        except ApiError as e:
            self.app.toast(e.message, error=True)
        self._render()
        self.update()

    # ----- notifications
    async def open_notifications(self) -> None:
        body = ft.Column([loading(120)], tight=True, scroll=ft.ScrollMode.AUTO, height=420)
        sheet(self.app, ft.Column([text("Notifications", 18, W.W_700), gap(8), body], tight=True))
        try:
            data = await self.app.api.get("/notifications", limit=30)
        except ApiError as e:
            body.controls = [caption(e.message)]
            self.update()
            return
        body.controls = ([self._note_row(n) for n in data["items"]] if data["items"]
                         else [empty_state(ft.Icons.NOTIFICATIONS_NONE, "Nothing new", "Anything that happens will show up here.")])
        self.update()
        if data["unread_count"]:
            try:
                await self.app.api.post("/notifications/read-all")
                self.unread = 0
                self._render()
                self.update()
            except ApiError:
                pass

    def _note_row(self, n: dict) -> ft.Control:
        actor = n.get("actor")
        message = f"{actor['display_name']} {n['text']}" if actor and n["kind"] in ("interest", "new_event") else n["text"]

        def tap(_=None, n=n):
            if n.get("event_id"):
                self.app.page.pop_dialog()
                self.app.go(f"/event/{n['event_id']}")

        return ft.Container(content=ft.Column([ft.Row([
            avatar(actor["display_name"] if actor else "!", 36, actor.get("avatar_url") if actor else None),
            text(message, 13, W.W_600 if not n["read"] else W.W_400, expand=True),
            caption(relative_time(n["created_at"]), 11)], spacing=12), divider()], spacing=8),
            padding=ft.Padding.symmetric(vertical=4), on_click=tap)
