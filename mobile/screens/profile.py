"""Profile: your own (tab), other people's, edit profile, and saved events."""
import flet as ft

from api import ApiError
from components.ui import (W, apply_errors, avatar, badge, caption, card, divider, empty_state, event_card, field, gap,
                           h2, icon_btn, labeled, outline_button, primary_button, screen_title, section_header,
                           secondary_button, set_busy, settings_row, static_chip, text, top_bar, chip_wrap)
from screens.base import Screen
from screens.messages import ChatScreen
from theme import SCREEN_PAD, T


def _stat(value: int, label: str, on_click=None) -> ft.Control:
    col = ft.Column([text(str(value), 18, W.W_700), caption(label, 12)], spacing=0,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER)
    return ft.Container(col, expand=True, on_click=on_click, ink=bool(on_click), border_radius=12,
                        padding=ft.Padding.symmetric(vertical=6))


def _profile_header(p: dict, app=None) -> list[ft.Control]:
    def open_list(kind: str):
        return (lambda _=None: app.go(f"/user/{p['id']}/{kind}")) if app else None

    status = {"admin": "Admin"}.get(p["role"])
    return [
        ft.Row([avatar(p["display_name"], 88, p.get("avatar_url"))], alignment=ft.MainAxisAlignment.CENTER), gap(10),
        text(p["display_name"], 20, W.W_700, text_align=ft.TextAlign.CENTER),
        caption(f"@{p['username']}", 13, text_align=ft.TextAlign.CENTER),
        caption(p["headline"], 13, text_align=ft.TextAlign.CENTER) if p.get("headline") else gap(0),
        ft.Row([badge(status)], alignment=ft.MainAxisAlignment.CENTER) if status else gap(0),
        gap(8),
        ft.Row([_stat(p["events_count"], "Events"), _stat(p["followers_count"], "Followers", open_list("followers")),
                _stat(p["following_count"], "Following", open_list("following"))]),
        gap(8),
        text(p["bio"], 14, text_align=ft.TextAlign.CENTER) if p.get("bio") else gap(0),
    ]


def _interest_chips(p: dict) -> list[ft.Control]:
    if not p["interests"]:
        return []
    return [gap(12), h2("Interests"), gap(6),
            chip_wrap([static_chip(i["name"]) for i in p["interests"]])]


class ProfileScreen(Screen):
    route = "/profile"
    tab = "/profile"
    reload_on_return = True

    async def load(self) -> None:
        await self.app.refresh_account()
        p = self.app.user
        mine = await self.app.api.get("/me/events", role="hosting")
        self.set_header(screen_title("Profile", icon_btn(ft.Icons.SETTINGS_OUTLINED, lambda _=None: self.app.go("/settings"),
                                                         tooltip="Settings")))
        rows: list[ft.Control] = _profile_header(p, self.app) + _interest_chips(p)
        rows += [gap(16), outline_button("Edit profile", lambda: self.app.go("/profile/edit"), height=44), gap(12),
                 settings_row(ft.Icons.BOOKMARK_BORDER, "Saved events", on_click=lambda: self.app.go("/saved")),
                 settings_row(ft.Icons.CONFIRMATION_NUMBER_OUTLINED, "My tickets", on_click=lambda: self.app.go("/tickets"))]
        if self.app.is_admin:
            rows += [settings_row(ft.Icons.ADMIN_PANEL_SETTINGS_OUTLINED, "Admin tools",
                                  on_click=lambda: self.app.go("/admin/events"))]
        rows += [gap(12), section_header("My events"), gap(6)]
        if mine:
            rows += [event_card(e, lambda _=None, e=e: self.app.go(f"/event/{e['id']}")) for e in mine[:10]]
        else:
            rows.append(empty_state(ft.Icons.EVENT_AVAILABLE_OUTLINED, "Nothing hosted yet", "Post something and it lands here.",
                                    secondary_button("Create an event", lambda: self.app.go("/event/new"), height=40)))
        rows.append(gap(24))
        self.body.controls = [ft.Container(padding=ft.Padding.symmetric(horizontal=SCREEN_PAD), content=ft.Column(
            rows, spacing=8,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH))]


class UserScreen(Screen):
    """Someone else's profile: follow / message."""
    route = "/user"

    def __init__(self, app, user_id: int, **params):
        super().__init__(app, user_id=user_id, **params)
        self.user_id = user_id
        self.p: dict = {}
        self.follow_btn = None

    async def load(self) -> None:
        if self.app.user and self.user_id == self.app.user["id"]:
            self.app.go_tab("/profile")
            return
        self.p = await self.app.api.get(f"/users/{self.user_id}")
        self._render()

    def _render(self) -> None:
        p = self.p
        self.set_header(top_bar(p["display_name"], on_back=self.app.pop))
        if p.get("is_following"):
            self.follow_btn = secondary_button("Following", lambda: self.run(self.toggle_follow), expand=True, height=44)
        else:
            self.follow_btn = primary_button("Follow", lambda: self.run(self.toggle_follow), expand=True, height=44)
        msg = outline_button("Message", lambda: self.app.push(ChatScreen, kind="direct", target_id=p["id"],
                                                              title=p["display_name"]), expand=True, height=44)
        rows = _profile_header(p, self.app) + [gap(8), ft.Row([self.follow_btn, msg], spacing=12)] + _interest_chips(p) + [gap(24)]
        self.body.controls = [ft.Container(padding=ft.Padding.symmetric(horizontal=SCREEN_PAD), content=ft.Column(
            rows, spacing=6, horizontal_alignment=ft.CrossAxisAlignment.STRETCH))]

    async def toggle_follow(self) -> None:
        set_busy(self.follow_btn, True)
        self.update()
        try:
            if self.p["is_following"]:
                await self.app.api.delete(f"/users/{self.user_id}/follow")
            else:
                await self.app.api.post(f"/users/{self.user_id}/follow")
            self.p = await self.app.api.get(f"/users/{self.user_id}")
        except ApiError as e:
            self.app.toast(e.message, error=True)
        self._render()
        self.update()


class EditProfileScreen(Screen):
    route = "/profile/edit"

    def __init__(self, app, **params):
        super().__init__(app, **params)
        u = app.user or {}
        self.name = field("Your name", value=u.get("display_name", ""), max_length=80)
        self.username = field("username", value=u.get("username", ""), max_length=40)
        self.bio = field("Tell people about yourself", value=u.get("bio", ""), multiline=True, min_lines=3, max_length=500)
        self.avatar_url = field("https://… (optional)", value=u.get("avatar_url") or "")
        self.btn = primary_button("Save changes", lambda: self.run(self.save), expand=True)

    async def load(self) -> None:
        self.set_header(top_bar("Edit Profile", on_back=self.app.pop))
        self.body.controls = [ft.Container(padding=ft.Padding.symmetric(horizontal=SCREEN_PAD, vertical=8), content=ft.Column([
            labeled("Name", self.name), labeled("Username", self.username), labeled("Bio", self.bio),
            labeled("Photo link", self.avatar_url)], spacing=14))]
        self.set_footer(ft.Container(padding=ft.Padding.symmetric(horizontal=SCREEN_PAD, vertical=12),
                                     content=ft.Row([self.btn]), bgcolor=T.p.bg,
                                     border=ft.Border.only(top=ft.BorderSide(1, T.p.border))))

    async def save(self) -> None:
        fields = {"display_name": self.name, "username": self.username, "bio": self.bio, "avatar_url": self.avatar_url}
        for f in fields.values():
            f.error = None
        if not (self.name.value or "").strip():
            self.name.error = "Name can't be empty"
            self.update()
            return
        set_busy(self.btn, True)
        self.update()
        try:
            await self.app.api.patch("/me", {"display_name": self.name.value.strip(),
                                              "username": self.username.value.strip(), "bio": self.bio.value.strip(),
                                              "avatar_url": (self.avatar_url.value or "").strip() or None})
            await self.app.refresh_account()
        except ApiError as e:
            if not apply_errors(fields, e.fields):
                self.app.toast(e.message, error=True)
            set_busy(self.btn, False)
            self.update()
            return
        self.app.toast("Profile updated")
        self.app.pop()


class SavedScreen(Screen):
    route = "/saved"
    reload_on_return = True

    async def load(self) -> None:
        events = await self.app.api.get("/me/saved")
        self.set_header(top_bar("Saved Events", on_back=self.app.pop))
        if not events:
            self.body.controls = [empty_state(ft.Icons.BOOKMARK_BORDER, "No bookmarks", "Hit the bookmark on any event and it waits here.")]
            return
        self.body.controls = [ft.Container(padding=ft.Padding.symmetric(horizontal=SCREEN_PAD, vertical=8), content=ft.Column(
            [event_card(e, lambda _=None, e=e: self.app.go(f"/event/{e['id']}")) for e in events], spacing=10))]


class FollowListScreen(Screen):
    """Tap Followers / Following on a profile to see the people, and tap a person to open their profile."""
    route = "/user/connections"

    def __init__(self, app, user_id: int, kind: str, **params):
        super().__init__(app, user_id=user_id, kind=kind, **params)
        self.user_id, self.kind = user_id, kind

    async def load(self) -> None:
        people = await self.app.api.get(f"/users/{self.user_id}/{self.kind}")
        title = "Followers" if self.kind == "followers" else "Following"
        self.set_header(top_bar(f"{title} ({len(people)})", on_back=self.app.pop))
        if not people:
            hint = "No followers yet." if self.kind == "followers" else "Not following anyone yet."
            self.body.controls = [empty_state(ft.Icons.GROUPS_OUTLINED, hint)]
            return
        rows = [ft.Container(
            content=ft.Row([avatar(u["display_name"], 44, u.get("avatar_url")),
                            ft.Column([text(u["display_name"], 14, W.W_600), caption(f"@{u['username']}")],
                                      spacing=2, expand=True),
                            ft.Icon(ft.Icons.CHEVRON_RIGHT, size=20, color=T.p.muted)], spacing=12),
            padding=ft.Padding.symmetric(vertical=8), ink=True,
            on_click=lambda _=None, u=u: self.app.go(f"/user/{u['id']}")) for u in people]
        self.body.controls = [ft.Container(padding=ft.Padding.symmetric(horizontal=SCREEN_PAD, vertical=8),
                                           content=ft.Column(rows, spacing=0))]
