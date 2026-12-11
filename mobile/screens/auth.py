"""Login / Sign up form and the forgot-password flow."""
import re

import flet as ft

from api import ApiError
from components.ui import (W, apply_errors, caption, clear_errors, divider, field, gap, h1, labeled, link_button,
                           primary_button, set_busy, text, icon_btn, top_bar)
from screens.base import Screen
from screens.splash import logo_mark
from theme import SCREEN_PAD, T

EMAIL_RX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
USERNAME_RX = re.compile(r"^[A-Za-z0-9_.]{3,40}$")


class AuthScreen(Screen):
    """Login and Sign Up share one screen (the two tabs from Figma)."""
    route = "/login"

    def __init__(self, app, mode: str = "login", **params):
        super().__init__(app, mode=mode, **params)
        self.mode = mode
        self.identifier = field("Email or username", keyboard=ft.KeyboardType.EMAIL, autofocus=False)
        self.email = field("you@my.unt.edu", keyboard=ft.KeyboardType.EMAIL)
        self.username = field("Pick a username (optional)", max_length=40)
        self.password = field("••••••••", password=True, on_submit=lambda _=None: self.run(self.submit))
        self.referral = field("Friend's name or code")
        self.submit_btn = primary_button("Continue", lambda: self.run(self.submit), expand=True)
        self.form = ft.Column(spacing=14)
        self._build()

    def _tab(self, label: str, mode: str) -> ft.Control:
        on = self.mode == mode
        return ft.Container(
            content=ft.Column([text(label, 15, W.W_700 if on else W.W_500, T.p.text if on else T.p.muted),
                               ft.Container(height=3, width=60, bgcolor=T.p.primary if on else None,
                                            border_radius=2)], spacing=8),
            on_click=lambda _=None: self._switch(mode), expand=True)

    def _switch(self, mode: str) -> None:
        if mode != self.mode:
            self.mode = mode
            clear_errors(self.identifier, self.email, self.username, self.password)
            self._build()
            self.update()

    def _build(self) -> None:
        signup = self.mode == "signup"
        fields: list[ft.Control] = ([labeled("Email", self.email), labeled("Username", self.username)] if signup
                                    else [labeled("Email or username", self.identifier)])
        fields.append(labeled("Password", self.password))
        if signup:
            fields.append(labeled("Who referred you? (optional)", self.referral))
        self.form.controls = fields
        bottom = ft.Row([caption("Already have an account?" if signup else "Don't have an account?", 13),
                         link_button("Log In" if signup else "Sign Up",
                                     lambda: self._switch("login" if signup else "signup"))],
                        alignment=ft.MainAxisAlignment.CENTER, spacing=0)
        social = ft.Row([self._social(t) for t in ("G", "f", "A")], alignment=ft.MainAxisAlignment.CENTER, spacing=20)
        self.body.controls = [ft.Container(padding=ft.Padding.symmetric(horizontal=SCREEN_PAD), content=ft.Column([
            gap(40), ft.Row([logo_mark(44), h1("SocialSponge")], alignment=ft.MainAxisAlignment.CENTER, spacing=12),
            gap(36), ft.Row([self._tab("Log In", "login"), self._tab("Sign Up", "signup")]), gap(6),
            self.form, gap(8), ft.Row([self.submit_btn]),
            ft.Row([link_button("Forgot password?", lambda: self.app.go("/forgot"), T.p.text_2)],
                   alignment=ft.MainAxisAlignment.CENTER) if not signup else gap(0),
            gap(8), ft.Row([ft.Container(divider(), expand=True), caption("or continue with", 12),
                            ft.Container(divider(), expand=True)], spacing=12),
            gap(8), social, gap(24), bottom, gap(24)], spacing=0))]

    def _social(self, label: str) -> ft.Control:
        return ft.Container(
            content=text(label, 16, W.W_700), width=44, height=44, border_radius=22, bgcolor=T.p.surface,
            alignment=ft.Alignment.CENTER, ink=True,
            on_click=lambda _=None: self.app.toast("Social sign-in isn't available yet"))

    async def start(self) -> None:
        self.update()

    # ----- validation + submit
    def _validate(self) -> bool:
        clear_errors(self.identifier, self.email, self.username, self.password)
        ok = True
        if self.mode == "login":
            if not self.identifier.value.strip():
                self.identifier.error, ok = "Enter your email or username", False
            if not self.password.value:
                self.password.error, ok = "Enter your password", False
        else:
            if not EMAIL_RX.match(self.email.value.strip()):
                self.email.error, ok = "Enter a valid email address", False
            u = self.username.value.strip()
            if u and not USERNAME_RX.match(u):
                self.username.error, ok = "3–40 letters, numbers, dots or underscores", False
            if len(self.password.value) < 8:
                self.password.error, ok = "Use at least 8 characters", False
        self.update()
        return ok

    async def submit(self) -> None:
        if not self._validate():
            return
        set_busy(self.submit_btn, True)
        self.update()
        try:
            if self.mode == "login":
                payload = await self.app.api.post("/auth/login", {"identifier": self.identifier.value.strip(),
                                                                  "password": self.password.value}, auth=False)
            else:
                body = {"email": self.email.value.strip(), "password": self.password.value}
                if self.username.value.strip():
                    body["username"] = self.username.value.strip()
                if self.referral.value.strip():
                    body["referral"] = self.referral.value.strip()
                payload = await self.app.api.post("/auth/register", body, auth=False)
            await self.app.sign_in(payload)
        except ApiError as e:
            if not apply_errors({"email": self.email, "username": self.username, "password": self.password},
                                e.fields):
                self.app.toast(e.message, error=True)
        finally:
            set_busy(self.submit_btn, False)
            self.update()


class ForgotPasswordScreen(Screen):
    """Step 1: email -> emailed 6-digit code. Step 2: code + new password."""
    route = "/forgot"

    def __init__(self, app, **params):
        super().__init__(app, **params)
        self.step = 1
        self.email = field("you@my.unt.edu", keyboard=ft.KeyboardType.EMAIL, autofocus=True)
        self.code = field("6-digit code", keyboard=ft.KeyboardType.NUMBER, max_length=6)
        self.password = field("New password (8+ characters)", password=True)
        self.btn = primary_button("Send reset code", lambda: self.run(self.submit), expand=True)
        self._build()

    def _build(self) -> None:
        self.set_header(top_bar("Reset password", on_back=self.app.pop))
        if self.step == 1:
            content = [text("Forgot your password?", 20, W.W_700),
                       caption("Enter the email you signed up with and we'll send you a 6-digit code.", 13),
                       gap(8), labeled("Email", self.email)]
            label = "Send reset code"
        else:
            content = [text("Check your email", 20, W.W_700),
                       caption(f"We sent a code to {self.email.value.strip()}. It expires in 15 minutes.", 13),
                       gap(8), labeled("Code", self.code), labeled("New password", self.password),
                       ft.Row([link_button("Send a new code", lambda: self.run(self.resend), T.p.text_2)])]
            label = "Reset password"
        self.btn.data = (label, self.btn.data[1])
        self.btn.content = ft.Text(label, size=15, weight=W.W_600, color=self.btn.data[1])
        self.body.controls = [ft.Container(padding=ft.Padding.symmetric(horizontal=SCREEN_PAD, vertical=16),
                                           content=ft.Column(content + [gap(8), ft.Row([self.btn])], spacing=12))]

    async def start(self) -> None:
        self.update()

    async def resend(self) -> None:
        try:
            await self.app.api.post("/auth/forgot-password", {"email": self.email.value.strip()}, auth=False)
            self.app.toast("New code sent")
        except ApiError as e:
            self.app.toast(e.message, error=True)

    async def submit(self) -> None:
        clear_errors(self.email, self.code, self.password)
        if self.step == 1:
            if not EMAIL_RX.match(self.email.value.strip()):
                self.email.error = "Enter a valid email address"
                self.update()
                return
        else:
            bad = False
            if len(self.code.value.strip()) != 6:
                self.code.error, bad = "Enter the 6-digit code", True
            if len(self.password.value) < 8:
                self.password.error, bad = "Use at least 8 characters", True
            if bad:
                self.update()
                return
        set_busy(self.btn, True)
        self.update()
        try:
            if self.step == 1:
                await self.app.api.post("/auth/forgot-password", {"email": self.email.value.strip()}, auth=False)
                self.step = 2
                self._build()
            else:
                await self.app.api.post("/auth/reset-password", {
                    "email": self.email.value.strip(), "code": self.code.value.strip(),
                    "new_password": self.password.value}, auth=False)
                self.app.toast("Password updated. Log in with your new password.")
                self.app.pop()
                return
        except ApiError as e:
            if self.step == 2:
                self.code.error = e.message
            else:
                self.app.toast(e.message, error=True)
        finally:
            set_busy(self.btn, False)
            self.update()
