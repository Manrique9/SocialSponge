"""Admin tools: moderate submitted events, manage users, manage event categories."""
import asyncio

import flet as ft

from api import ApiError
from components.dialogs import choose, confirm, prompt
from components.ui import (W, avatar, badge, caption, card, chip, chip_scroller, empty_state, event_card, gap, icon_btn,
                           outline_button, primary_button, search_pill, secondary_button, text, top_bar)
from screens.base import Screen
from screens.event_form import EventFormScreen
from theme import SCREEN_PAD, T
from util import when_short

SECTIONS = [("/admin/events", "Events"), ("/admin/users", "Users"), ("/admin/categories", "Categories")]


class AdminScreen(Screen):
    """Shared chrome: back button and a section switcher."""
    section = "/admin/events"
    title = "Admin"

    def _chrome(self) -> None:
        self.set_header(ft.Column([
            top_bar(self.title, on_back=self.app.pop),
            ft.Container(chip_scroller([chip(label, route == self.section, lambda _=None, r=route: self._switch(r))
                                        for route, label in SECTIONS]),
                         padding=ft.Padding.symmetric(horizontal=SCREEN_PAD, vertical=6))], spacing=0))

    def _switch(self, route: str) -> None:
        if route != self.section:
            cls, params = self.app.resolve(route)
            self.app.replace_top(cls, **params)

    def _wrap(self, controls: list[ft.Control]) -> ft.Control:
        return ft.Container(padding=ft.Padding.symmetric(horizontal=SCREEN_PAD, vertical=8),
                            content=ft.Column(controls, spacing=10))


class AdminEventsScreen(AdminScreen):
    route = "/admin/events"
    section = "/admin/events"
    title = "Review Events"
    STATUSES = [("pending", "Pending"), ("active", "Active"), ("flagged", "Flagged"), ("cancelled", "Cancelled"),
                ("removed", "Removed")]

    def __init__(self, app, **params):
        super().__init__(app, **params)
        self.status = "active"
        self.events: list[dict] = []
        self.list = ft.Column(spacing=10)

    async def load(self) -> None:
        await self._fetch()
        self._render()

    async def _fetch(self) -> None:
        self.events = await self.app.api.get("/admin/events", status=self.status, limit=100)

    def _render(self) -> None:
        self._chrome()
        filters = chip_scroller([chip(label, key == self.status, lambda _=None, k=key: self._set_status(k))
                                 for key, label in self.STATUSES])
        self._fill()
        self.body.controls = [ft.Container(padding=ft.Padding.symmetric(horizontal=SCREEN_PAD, vertical=8), content=filters),
                              self._wrap([self.list])]

    def _fill(self) -> None:
        if not self.events:
            self.list.controls = [empty_state(ft.Icons.CHECK, "Nothing here", f"No {self.status} events.")]
            return
        self.list.controls = [self._item(e) for e in self.events]

    def _item(self, e: dict) -> ft.Control:
        actions: list[ft.Control] = []
        if e["status"] in ("pending", "flagged", "removed", "cancelled"):
            actions.append(primary_button("Approve", lambda _=None, e=e: self.run(self.approve, e), height=36, expand=True))
        actions.append(secondary_button("Edit", lambda _=None, e=e: self.app.push(EventFormScreen, event_id=e["id"], admin=True),
                                height=36, expand=True))
        if e["status"] == "active":
            actions.append(outline_button("Flag", lambda _=None, e=e: self.run(self.flag, e), height=36, expand=True))
        if e["status"] != "removed":
            actions.append(outline_button("Remove", lambda _=None, e=e: self.run(self.remove, e), height=36, expand=True))
        return card(ft.Column([
            ft.Row([text(e["title"], 14, W.W_700, expand=True, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                    badge(e["status"].title())]),
            caption(f"{when_short(e['starts_at'])} · {e['location_name']}"),
            caption(f"Host: {e['host']['display_name']} (@{e['host']['username']})"),
            ft.Row(actions, spacing=8)], spacing=6))

    def _set_status(self, key: str) -> None:
        self.status = key
        self.run(self._reload)

    async def _reload(self) -> None:
        try:
            await self._fetch()
        except ApiError as e:
            self.app.toast(e.message, error=True)
        self._render()
        self.update()

    async def _act(self, call, ok_message: str) -> None:
        try:
            await call
        except ApiError as e:
            self.app.toast(e.message, error=True)
            return
        self.app.toast(ok_message)
        await self._reload()

    async def approve(self, e: dict) -> None:
        await self._act(self.app.api.post(f"/admin/events/{e['id']}/approve"), "Event approved")

    async def flag(self, e: dict) -> None:
        await self._act(self.app.api.post(f"/admin/events/{e['id']}/flag"), "Event flagged")

    async def remove(self, e: dict) -> None:
        if await confirm(self.app, "Remove this event?", "It will be hidden from everyone and attendees will be notified.",
                         "Remove event", "Keep", danger=True):
            await self._act(self.app.api.delete(f"/admin/events/{e['id']}"), "Event removed")


class AdminUsersScreen(AdminScreen):
    route = "/admin/users"
    section = "/admin/users"
    title = "Manage Users"

    def __init__(self, app, **params):
        super().__init__(app, **params)
        self.q = ""
        self._version = 0
        self.users: list[dict] = []
        self.list = ft.Column(spacing=8)
        self.input = search_pill("Search email or username...", on_change=self._on_change)

    async def load(self) -> None:
        await self._fetch()
        self._chrome()
        self._fill()
        self.body.controls = [self._wrap([self.input, self.list])]

    async def _fetch(self) -> None:
        self.users = await self.app.api.get("/admin/users", q=self.q.strip() or None, limit=100)

    def _fill(self) -> None:
        self.list.controls = ([self._item(u) for u in self.users] if self.users
                              else [empty_state(ft.Icons.PERSON_SEARCH, "No users found")])

    def _item(self, u: dict) -> ft.Control:
        me = self.app.user and u["id"] == self.app.user["id"]
        tags = [badge(u["role"].title())] if u["role"] != "user" else []
        if not u["is_active"]:
            tags.append(badge("Disabled", T.p.border, T.p.danger))
        actions: list[ft.Control] = []
        if not me:
            actions.append(icon_btn(ft.Icons.PERSON_ADD_ALT if not u["is_active"] else ft.Icons.BLOCK,
                                    lambda _=None, u=u: self.run(self.toggle, u),
                                    tooltip="Enable" if not u["is_active"] else "Disable"))
            actions.append(icon_btn(ft.Icons.DELETE_OUTLINE, lambda _=None, u=u: self.run(self.delete, u),
                                    color=T.p.danger, tooltip="Delete"))
        return card(ft.Row([
            avatar(u["display_name"], 40),
            ft.Column([ft.Row([text(u["display_name"], 14, W.W_600, max_lines=1)] + tags, spacing=6, wrap=True),
                       caption(f"{u['email']} · @{u['username']}", 12, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)],
                      spacing=2, expand=True), *actions], spacing=8), padding=12)

    async def _on_change(self, e) -> None:
        self.q = e.control.value or ""
        self._version += 1
        v = self._version
        await asyncio.sleep(0.35)
        if v != self._version or not self.active:
            return
        await self._reload()

    async def _reload(self) -> None:
        try:
            await self._fetch()
        except ApiError as e:
            self.app.toast(e.message, error=True)
        self._fill()
        self.update()

    async def toggle(self, u: dict) -> None:
        action = "enable" if not u["is_active"] else "disable"
        if action == "disable" and not await confirm(
                self.app, "Disable this account?", f"{u['display_name']} won't be able to log in until you re-enable it.",
                "Disable", "Cancel", danger=True):
            return
        try:
            await self.app.api.post(f"/admin/users/{u['id']}/{action}")
        except ApiError as e:
            self.app.toast(e.message, error=True)
            return
        self.app.toast(f"Account {action}d")
        await self._reload()

    async def delete(self, u: dict) -> None:
        if not await confirm(self.app, "Delete this account?", f"{u['display_name']} and their data will be removed for good.",
                             "Delete", "Cancel", danger=True):
            return
        try:
            await self.app.api.delete(f"/admin/users/{u['id']}")
        except ApiError as e:
            self.app.toast(e.message, error=True)
            return
        self.app.toast("Account deleted")
        await self._reload()


class AdminCategoriesScreen(AdminScreen):
    route = "/admin/categories"
    section = "/admin/categories"
    title = "Event Categories"

    def __init__(self, app, **params):
        super().__init__(app, **params)
        self.cats: list[dict] = []

    async def load(self) -> None:
        self.cats = await self.app.api.get("/admin/categories")
        self._render()

    def _render(self) -> None:
        self._chrome()
        rows = [primary_button("+ Add category", lambda: self.run(self.add), height=44)]
        rows += [self._item(c) for c in self.cats]
        self.body.controls = [self._wrap(rows)]

    def _item(self, c: dict) -> ft.Control:
        return card(ft.Row([
            text(c["emoji"], 22),
            ft.Column([text(c["name"], 14, W.W_600), caption(f"{c['event_count']} event{'s' if c['event_count'] != 1 else ''}")],
                      spacing=2, expand=True),
            icon_btn(ft.Icons.EDIT_OUTLINED, lambda _=None, c=c: self.run(self.edit, c), tooltip="Edit"),
            icon_btn(ft.Icons.DELETE_OUTLINE, lambda _=None, c=c: self.run(self.remove, c), color=T.p.danger,
                     tooltip="Delete")], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER), padding=12)

    async def _save(self, call, ok: str) -> None:
        try:
            await call
        except ApiError as e:
            self.app.toast(e.fields.get("name", e.message), error=True)
            return
        self.app.toast(ok)
        self.cats = await self.app.api.get("/admin/categories")
        self._render()
        self.update()

    async def add(self) -> None:
        data = await prompt(self.app, "New category", [("name", "Name", ""), ("emoji", "Emoji", "✨")], "Add")
        if data and data["name"]:
            await self._save(self.app.api.post("/admin/categories", {"name": data["name"], "emoji": data["emoji"] or "✨",
                                                                     "sort_order": len(self.cats) + 1}), "Category added")

    async def edit(self, c: dict) -> None:
        data = await prompt(self.app, "Edit category", [("name", "Name", c["name"]), ("emoji", "Emoji", c["emoji"])])
        if data and data["name"]:
            await self._save(self.app.api.patch(f"/admin/categories/{c['id']}", {"name": data["name"],
                                                                                  "emoji": data["emoji"] or c["emoji"]}),
                             "Category updated")

    async def remove(self, c: dict) -> None:
        reassign = None
        if c["event_count"]:
            others = [(str(o["id"]), f"{o['emoji']} {o['name']}") for o in self.cats if o["id"] != c["id"]]
            reassign = await choose(self.app, f"Move {c['event_count']} event(s) to…", others)
            if not reassign:
                return
        elif not await confirm(self.app, "Delete category?", f"“{c['name']}” will be removed.", "Delete", "Cancel", danger=True):
            return
        params = {"reassign_to": int(reassign)} if reassign else {}
        await self._save(self.app.api.delete(f"/admin/categories/{c['id']}", **params), "Category deleted")
