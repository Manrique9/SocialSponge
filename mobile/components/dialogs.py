"""Modals, bottom sheets and toasts. `app` is the App instance (needs .page)."""
import asyncio

import flet as ft

from components.ui import (W, caption, danger_button, field, gap, h2, labeled, outline_button, primary_button,
                           text)
from theme import T


def toast(app, message: str, *, error: bool = False) -> None:
    app.page.show_dialog(ft.SnackBar(content=ft.Text(message, color="#FFFFFF"),
                                     bgcolor=T.p.danger if error else "#1C1C1C",
                                     behavior=ft.SnackBarBehavior.FLOATING, duration=3000))


def close(app) -> None:
    app.page.pop_dialog()


async def confirm(app, title: str, body: str, confirm_label: str = "Confirm", cancel_label: str = "Cancel",
                  *, danger: bool = False) -> bool:
    """Centered modal matching the Figma 'Cancel this event?' confirmation (stacked full-width buttons)."""
    fut: asyncio.Future = asyncio.get_running_loop().create_future()

    def done(result: bool):
        if not fut.done():
            fut.set_result(result)
            close(app)

    make = danger_button if danger else primary_button
    dlg = ft.AlertDialog(
        modal=True, bgcolor=T.p.bg, shape=ft.RoundedRectangleBorder(radius=20),
        content=ft.Container(width=290, content=ft.Column([
            text(title, 18, W.W_700), caption(body, 13), gap(8),
            make(confirm_label, lambda: done(True), height=48),
            outline_button(cancel_label, lambda: done(False), height=48)], tight=True, spacing=8)),
        on_dismiss=lambda: done(False))
    app.page.show_dialog(dlg)
    return await fut


async def prompt(app, title: str, fields: list[tuple[str, str, str]], confirm_label: str = "Save",
                 body: str = "") -> dict | None:
    """Small form dialog. fields = [(key, label, initial_value)] -> {key: value} or None if cancelled."""
    fut: asyncio.Future = asyncio.get_running_loop().create_future()
    inputs = {k: field(label, value=v, password=k in ('current', 'new', 'password')) for k, label, v in fields}

    def done(ok: bool):
        if not fut.done():
            fut.set_result({k: f.value.strip() for k, f in inputs.items()} if ok else None)
            close(app)

    items: list[ft.Control] = [text(title, 18, W.W_700)]
    if body:
        items.append(caption(body, 13))
    items += [gap(4)] + [labeled(label, inputs[k]) for k, label, _ in fields]
    items += [gap(8), primary_button(confirm_label, lambda: done(True), height=48),
              outline_button("Cancel", lambda: done(False), height=48)]
    app.page.show_dialog(ft.AlertDialog(
        modal=True, bgcolor=T.p.bg, shape=ft.RoundedRectangleBorder(radius=20),
        content=ft.Container(width=290, content=ft.Column(items, tight=True, spacing=8)),
        on_dismiss=lambda: done(False)))
    return await fut


async def choose(app, title: str, options: list[tuple[str, str]], current: str | None = None) -> str | None:
    """Pick one of several options from a bottom sheet -> key, or None if dismissed."""
    fut: asyncio.Future = asyncio.get_running_loop().create_future()

    def pick(key: str | None):
        if not fut.done():
            fut.set_result(key)
            close(app)

    rows = [ft.ListTile(title=ft.Text(label, color=T.p.text), on_click=lambda _=None, k=key: pick(k),
                        trailing=ft.Icon(ft.Icons.CHECK, color=T.p.primary) if key == current else None)
            for key, label in options]
    app.page.show_dialog(ft.BottomSheet(
        content=ft.Container(padding=ft.Padding.only(left=8, right=8, top=8, bottom=24),
                             content=ft.Column([ft.Container(h2(title), padding=16)] + rows, tight=True,
                                               scroll=ft.ScrollMode.AUTO)),
        bgcolor=T.p.bg, show_drag_handle=True, on_dismiss=lambda: pick(None)))
    return await fut


def sheet(app, content: ft.Control) -> None:
    app.page.show_dialog(ft.BottomSheet(
        content=ft.Container(content=content, padding=ft.Padding.only(left=32, right=32, top=8, bottom=32)),
        bgcolor=T.p.bg, show_drag_handle=True, use_safe_area=True))
