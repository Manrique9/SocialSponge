"""Settings: account, theme, notifications (wired to OS permission), language, interests, help and legal, logout."""
import flet as ft

import config
from api import ApiError
from components.dialogs import choose, confirm, prompt
from components.interests import InterestPicker
from components.ui import (W, avatar, banner, caption, card, divider, field, gap, h2, labeled, link_button,
                           primary_button, set_busy, settings_row, switch, text, top_bar, danger_outline_button)
from screens.base import Screen
from theme import SCREEN_PAD, T

FAQ = [
    ("How do I find events near me?", "Open the Near You tab and allow location access. Pins show events around you; tap one for details."),
    ("How do I host an event?", "Tap the green + button, fill in the details and submit. New events are reviewed by a moderator before everyone can see them."),
    ("What does 'Interested' do?", "It tells the host you may come, adds the event to your reminders and lets friends see who's going."),
    ("Where are my tickets?", "Profile → My tickets. Show the QR code at the door."),
    ("How do I change my interests?", "Settings → Edit interests. Your Recommended for You list updates right away."),
    ("I forgot my password.", "On the login screen tap 'Forgot password?' and we'll email you a 6-digit code."),
]


def _section(title: str) -> ft.Control:
    return ft.Container(caption(title.upper(), 11, W.W_700), padding=ft.Padding.only(top=16, bottom=2))


class SettingsScreen(Screen):
    route = "/settings"

    def __init__(self, app, **params):
        super().__init__(app, **params)
        self.os_blocked = False

    async def load(self) -> None:
        await self.app.refresh_account()
        self.os_blocked = self.app.settings["push_enabled"] and not await self.app.notifications_allowed()
        self._render()

    def _render(self) -> None:
        s, u = self.app.settings, self.app.user
        self.set_header(top_bar("Settings", on_back=self.app.pop))
        lang = config.LANGUAGES.get(s["language"], s["language"])
        rows: list[ft.Control] = [
            card(ft.Row([avatar(u["display_name"], 52, u.get("avatar_url")),
                         ft.Column([text(u["display_name"], 15, W.W_700), caption(u["email"] or "")], spacing=2, expand=True),
                         ft.Icon(ft.Icons.CHEVRON_RIGHT, size=20, color=T.p.muted)], spacing=12), on_click=lambda _=None: self.app.go("/profile/edit")),
            _section("Appearance"), self._theme_picker(s["theme"]),
            settings_row(ft.Icons.LANGUAGE, "Language", trailing=caption(f"{lang}  ›", 13),
                         on_click=lambda: self.run(self.pick_language)),
            _section("Notifications"),
            settings_row(ft.Icons.NOTIFICATIONS_NONE, "Push notifications",
                         trailing=switch(s["push_enabled"], lambda e: self.run(self.toggle_push, e.control.value))),
        ]
        if self.os_blocked:
            rows.append(banner("Notifications are blocked in your phone's settings.",
                               tone="warn", action=link_button("Open", lambda: self.run(self.app.open_os_settings))))
        rows += [
            settings_row(ft.Icons.ALARM, "Event reminders",
                         trailing=switch(s["reminders_enabled"], lambda e: self.run(self.toggle_reminders, e.control.value))),
            _section("Personalise"),
            settings_row(ft.Icons.FAVORITE_BORDER, "Edit interests", on_click=lambda: self.app.go("/settings/interests")),
            _section("Account"),
            settings_row(ft.Icons.LOCK_OUTLINE, "Change password", on_click=lambda: self.run(self.change_password)),
            _section("Help"),
            settings_row(ft.Icons.HELP_OUTLINE, "FAQ", on_click=lambda: self.app.push(FaqScreen)),
            settings_row(ft.Icons.MAIL_OUTLINE, "Contact us",
                         on_click=lambda: self.run(self.app.open_url, f"mailto:{config.SUPPORT_EMAIL}")),
            settings_row(ft.Icons.DESCRIPTION_OUTLINED, "Terms of Service",
                         on_click=lambda: self.run(self.app.open_url, config.TERMS_URL)),
            settings_row(ft.Icons.PRIVACY_TIP_OUTLINED, "Privacy Policy",
                         on_click=lambda: self.run(self.app.open_url, config.PRIVACY_URL)),
            gap(8), divider(),
            settings_row(ft.Icons.LOGOUT, "Log out", danger=True, on_click=lambda: self.run(self.logout)),
            settings_row(ft.Icons.DELETE_OUTLINE, "Delete account", danger=True,
                         on_click=lambda: self.run(self.delete_account)),
            gap(8), ft.Row([caption(f"SocialSponge v{config.APP_VERSION}", 12)], alignment=ft.MainAxisAlignment.CENTER),
            gap(24)]
        self.body.controls = [ft.Container(padding=ft.Padding.symmetric(horizontal=SCREEN_PAD), content=ft.Column(rows, spacing=4))]

    def _theme_picker(self, current: str) -> ft.Control:
        seg = ft.SegmentedButton(
            selected=[current], allow_multiple_selection=False, allow_empty_selection=False,
            segments=[ft.Segment(value="light", label=ft.Text("Light")), ft.Segment(value="dark", label=ft.Text("Dark")),
                      ft.Segment(value="system", label=ft.Text("System"))],
            on_change=lambda e: self.run(self.set_theme, list(e.control.selected)[0]))
        return ft.Row([seg])

    # ----- actions
    async def set_theme(self, mode: str) -> None:
        try:
            await self.app.set_theme(mode)  # rebuilds every screen with the new palette
        except ApiError as e:
            self.app.toast(e.message, error=True)

    async def pick_language(self) -> None:
        key = await choose(self.app, "Language", list(config.LANGUAGES.items()), self.app.settings["language"])
        if not key or key == self.app.settings["language"]:
            return
        try:
            await self.app.update_settings(language=key)
            self.app.toast("Language saved. Translations are coming soon.")
        except ApiError as e:
            self.app.toast(e.message, error=True)
        self._render()
        self.update()

    async def toggle_push(self, on: bool) -> None:
        """Turning on asks the OS for permission first; if it is refused the switch snaps back."""
        try:
            if on:
                result = await self.app.request_notifications()
                if result != "granted":
                    self.os_blocked = True
                    await self.app.update_settings(push_enabled=False)
                    self._render()
                    self.update()
                    if await confirm(self.app, "Allow notifications?",
                                     "Notifications are off in your phone's settings. Open settings to turn them on.",
                                     "Open settings", "Not now"):
                        await self.app.open_os_settings()
                    return
                self.os_blocked = False
            await self.app.update_settings(push_enabled=on)
        except ApiError as e:
            self.app.toast(e.message, error=True)
        self._render()
        self.update()

    async def toggle_reminders(self, on: bool) -> None:
        try:
            await self.app.update_settings(reminders_enabled=on)
        except ApiError as e:
            self.app.toast(e.message, error=True)
            self._render()
            self.update()

    async def change_password(self) -> None:
        data = await prompt(self.app, "Change password", [("current", "Current password", ""), ("new", "New password (8+ characters)", "")],
                            "Update")
        if not data:
            return
        try:
            await self.app.api.post("/me/change-password", {"current_password": data["current"], "new_password": data["new"]})
            self.app.toast("Password updated")
        except ApiError as e:
            self.app.toast(e.message, error=True)

    async def logout(self) -> None:
        if await confirm(self.app, "Log out?", "You'll need to sign in again.", "Log out", "Stay signed in"):
            await self.app.logout()

    async def delete_account(self) -> None:
        if not await confirm(self.app, "Delete your account?",
                             "This permanently removes your profile and cancels your events. It can't be undone.",
                             "Delete account", "Keep account", danger=True):
            return
        try:
            await self.app.api.delete("/me")
        except ApiError as e:
            self.app.toast(e.message, error=True)
            return
        await self.app.logout()
        self.app.toast("Your account was deleted")


class FaqScreen(Screen):
    route = "/settings/faq"

    async def load(self) -> None:
        self.set_header(top_bar("FAQ", on_back=self.app.pop))
        tiles = [ft.ExpansionTile(title=ft.Text(q, size=14, weight=W.W_600, color=T.p.text),
                                  controls=[ft.Container(caption(a, 13), padding=ft.Padding.only(left=16, right=16, bottom=12))],
                                  shape=ft.RoundedRectangleBorder(radius=0), collapsed_shape=ft.RoundedRectangleBorder(radius=0))
                 for q, a in FAQ]
        self.body.controls = [ft.Container(padding=ft.Padding.symmetric(horizontal=16), content=ft.Column(tiles, spacing=0))]


class EditInterestsScreen(Screen):
    """Change interests after onboarding; recommendations use them immediately."""
    route = "/settings/interests"

    def __init__(self, app, **params):
        super().__init__(app, **params)
        self.picker: InterestPicker | None = None
        self.btn = primary_button("Save interests", lambda: self.run(self.save), expand=True)

    async def load(self) -> None:
        interests = await self.app.api.get("/interests")
        mine = await self.app.api.get("/me/interests")
        self.picker = InterestPicker(interests, {i["id"] for i in mine if not i["is_custom"]},
                                     [i["name"] for i in mine if i["is_custom"]])
        self.set_header(top_bar("Your Interests", on_back=self.app.pop))
        self.body.controls = [ft.Container(padding=ft.Padding.symmetric(horizontal=SCREEN_PAD, vertical=8), content=ft.Column([
            caption("We use these to recommend events you'll love.", 13), gap(8), self.picker.control, gap(24)], spacing=4))]
        self.set_footer(ft.Container(padding=ft.Padding.symmetric(horizontal=SCREEN_PAD, vertical=12), bgcolor=T.p.bg,
                                     content=ft.Row([self.btn]), border=ft.Border.only(top=ft.BorderSide(1, T.p.border))))

    async def save(self) -> None:
        set_busy(self.btn, True)
        self.update()
        try:
            await self.app.api.put("/me/interests", {"interest_ids": sorted(self.picker.selected), "custom": self.picker.customs})
        except ApiError as e:
            self.app.toast(e.message, error=True)
            set_busy(self.btn, False)
            self.update()
            return
        self.app.toast("Interests updated")
        self.app.pop()
