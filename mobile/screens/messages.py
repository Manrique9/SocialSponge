"""Messages tab (conversation list + new chat via user search) and the chat thread (direct and club)."""
import asyncio

import flet as ft
from components.ui import sticker

from api import ApiError
from components.ui import (W, avatar, caption, divider, empty_state, field, gap, icon_btn, search_pill, text,
                           top_bar, screen_title)
from screens.base import Screen
from theme import SCREEN_PAD, T
from util import relative_time


class MessagesScreen(Screen):
    route = "/messages"
    tab = "/messages"
    reload_on_return = True

    async def load(self) -> None:
        convos = await self.app.api.get("/messages/conversations")
        self.set_header(screen_title("Messages", icon_btn(ft.Icons.EDIT_OUTLINED, lambda _=None: self.app.push(NewChatScreen),
                                                          tooltip="New message")))
        if not convos:
            self.body.controls = [empty_state(ft.Icons.FORUM_OUTLINED, "No messages", "Open someone's profile and hit Message, or tap the pencil.")]
            return
        self.body.controls = [ft.Container(padding=ft.Padding.symmetric(horizontal=SCREEN_PAD),
                                           content=ft.Column([self._row(c) for c in convos], spacing=0))]

    def _row(self, c: dict) -> ft.Control:
        route = f"/chat/{c['kind']}/{c['id']}"
        lead = (avatar(c["title"], 48, c.get("avatar_url")) if c["kind"] == "direct" else
                sticker(ft.Icons.GROUPS_OUTLINED, 48, tilt=0.04))
        return ft.Container(
            content=ft.Row([lead, ft.Column([
                text(c["title"], 14, W.W_700 if c["unread"] else W.W_600),
                caption(c["last_message"], 13, W.W_600 if c["unread"] else W.W_400, max_lines=1,
                        overflow=ft.TextOverflow.ELLIPSIS)], spacing=2, expand=True),
                ft.Column([caption(relative_time(c["last_at"]), 11),
                           ft.Container(width=9, height=9, border_radius=5,
                                        bgcolor=T.p.primary if c["unread"] else None)],
                          horizontal_alignment=ft.CrossAxisAlignment.END, spacing=6)], spacing=12),
            padding=ft.Padding.symmetric(vertical=10), ink=True, on_click=lambda _=None, r=route: self.app.go(r))


class NewChatScreen(Screen):
    """Find someone by name / username and open a conversation."""
    route = "/messages/new"

    def __init__(self, app, **params):
        super().__init__(app, **params)
        self.results = ft.Column(spacing=0)
        self._version = 0
        self.input = search_pill("Search people...", on_change=self._on_change, autofocus=True)

    async def load(self) -> None:
        self.set_header(ft.Container(padding=ft.Padding.only(left=8, right=24, top=4, bottom=4), content=ft.Row(
            [icon_btn(ft.Icons.ARROW_BACK, self.app.pop), ft.Container(self.input, expand=True)], spacing=0)))
        self.results.controls = [empty_state(ft.Icons.PERSON_SEARCH, "Find people", "Search by name or @username.")]
        self.body.controls = [ft.Container(padding=ft.Padding.symmetric(horizontal=SCREEN_PAD), content=self.results)]

    async def _on_change(self, e) -> None:
        q = (e.control.value or "").strip()
        self._version += 1
        v = self._version
        await asyncio.sleep(0.3)
        if v != self._version or not self.active:
            return
        if len(q) < 2:
            self.results.controls = [empty_state(ft.Icons.PERSON_SEARCH, "Find people", "Search by name or @username.")]
            self.update()
            return
        try:
            people = await self.app.api.get("/users/search", q=q)
        except ApiError as err:
            self.results.controls = [caption(err.message)]
            self.update()
            return
        self.results.controls = ([self._row(u) for u in people] if people else
                                 [empty_state(ft.Icons.SEARCH_OFF, "No one found", "Try a different spelling.")])
        self.update()

    def _row(self, u: dict) -> ft.Control:
        return ft.Container(
            content=ft.Row([avatar(u["display_name"], 44, u.get("avatar_url")),
                            ft.Column([text(u["display_name"], 14, W.W_600), caption(f"@{u['username']}")],
                                      spacing=2, expand=True)], spacing=12),
            padding=ft.Padding.symmetric(vertical=8), ink=True,
            on_click=lambda _=None, u=u: self.app.replace_top(ChatScreen, kind="direct", target_id=u["id"],
                                                              title=u["display_name"]))


class ChatScreen(Screen):
    route = "/chat"
    POLL_SECONDS = 4

    def __init__(self, app, kind: str, target_id: int, title: str | None = None, **params):
        super().__init__(app, kind=kind, target_id=target_id, title=title, **params)
        self.kind, self.target_id = kind, target_id
        self.title = title
        self.messages: list[dict] = []
        self.list = ft.ListView(expand=True, spacing=6, padding=ft.Padding.symmetric(horizontal=16, vertical=8),
                                auto_scroll=True)
        self.input = field("Message...", on_submit=lambda _=None: self.run(self.send), max_length=2000)
        self._poll_task = None

    @property
    def _path(self) -> str:
        return f"/messages/{self.kind}/{self.target_id}"

    async def load(self) -> None:
        if not self.title:
            self.title = await self._lookup_title()
        self.messages = await self.app.api.get(self._path)
        self.set_header(top_bar(self.title, on_back=self.app.pop))
        self.body.scroll = None
        self.body.controls = [self.list]
        self._draw()
        self.set_footer(ft.Container(
            padding=ft.Padding.only(left=16, right=8, top=8, bottom=8), bgcolor=T.p.bg,
            border=ft.Border.only(top=ft.BorderSide(1, T.p.border)),
            content=ft.Row([ft.Container(self.input, expand=True),
                            ft.IconButton(icon=ft.Icons.SEND, icon_color=T.p.on_primary, bgcolor=T.p.primary,
                                          on_click=lambda _=None: self.run(self.send))], spacing=8)))
        if self._poll_task is None:
            self._poll_task = self.app.page.run_task(self._poll)

    async def _lookup_title(self) -> str:
        if self.kind == "direct":
            return (await self.app.api.get(f"/users/{self.target_id}"))["display_name"]
        clubs = await self.app.api.get("/clubs")
        return next((c["name"] for c in clubs if c["id"] == self.target_id), "Club chat")

    def _draw(self) -> None:
        if not self.messages:
            self.list.controls = [empty_state(ft.Icons.CHAT_BUBBLE_OUTLINE, "Say something", "Nothing here until one of you speaks first.")]
            return
        self.list.controls = [self._bubble(m) for m in self.messages]

    def _bubble(self, m: dict) -> ft.Control:
        mine = m["mine"]
        parts: list[ft.Control] = []
        if not mine and self.kind == "club":
            parts.append(text(m["sender"]["display_name"], 11, W.W_600, T.p.primary))
        parts.append(text(m["body"], 14, color=T.p.on_primary if mine else T.p.text, selectable=True))
        parts.append(text(relative_time(m["created_at"]), 10, color=T.p.on_primary if mine else T.p.text_2))
        return ft.Row([ft.Container(ft.Column(parts, spacing=2, tight=True), bgcolor=T.p.primary if mine else T.p.surface,
                                    border_radius=16, padding=ft.Padding.symmetric(horizontal=14, vertical=8),
                                    width=None, margin=ft.Margin.only(left=48 if mine else 0, right=0 if mine else 48))],
                      alignment=ft.MainAxisAlignment.END if mine else ft.MainAxisAlignment.START)

    async def _poll(self) -> None:
        """Light polling keeps the thread fresh without needing websockets."""
        while self.active:
            await asyncio.sleep(self.POLL_SECONDS)
            if not self.active:
                break
            try:
                latest = await self.app.api.get(self._path)
            except ApiError:
                continue
            if [m["id"] for m in latest] != [m["id"] for m in self.messages]:
                self.messages = latest
                self._draw()
                self.update()

    async def send(self) -> None:
        body = (self.input.value or "").strip()
        if not body:
            return
        payload = {"body": body, ("recipient_id" if self.kind == "direct" else "club_id"): self.target_id}
        self.input.value = ""
        self.update()
        try:
            msg = await self.app.api.post("/messages", payload)
        except ApiError as e:
            self.input.value = body
            self.app.toast(e.message, error=True)
            self.update()
            return
        self.messages.append(msg)
        self._draw()
        self.update()
