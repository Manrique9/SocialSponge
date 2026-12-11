"""Payment flow: checkout (event + ticket details) -> confirmation -> view ticket, plus 'My tickets'."""
import io

import flet as ft
from components.ui import sticker
import segno

import config
from api import ApiError
from components.ui import (W, caption, card, divider, empty_state, event_card, gap, h1, icon_btn, outline_button,
                           primary_button, set_busy, text, top_bar)
from screens.base import Screen
from theme import SCREEN_PAD, T
from util import fmt_date, money, parse_dt, when_long


def qr_image(code: str, size: float = 220) -> ft.Control:
    buf = io.BytesIO()
    segno.make(code, error="m").save(buf, kind="png", scale=8, border=2, dark="#1C1C1C", light="#FFFFFF")
    return ft.Container(ft.Image(src=buf.getvalue(), width=size, height=size, fit=ft.BoxFit.CONTAIN),
                        bgcolor="#FFFFFF", padding=8, border_radius=12)


def _line(label: str, value: str, bold: bool = False) -> ft.Control:
    w = W.W_700 if bold else W.W_400
    return ft.Row([text(label, 14, w, expand=True), text(value, 14, w)])


class CheckoutScreen(Screen):
    route = "/event/checkout"

    def __init__(self, app, event_id: int, **params):
        super().__init__(app, event_id=event_id, **params)
        self.event_id = event_id
        self.ev: dict = {}
        self.qty = 1
        self.summary = ft.Column(spacing=8)
        self.qty_label = text("1", 18, W.W_700)
        self.btn = primary_button("Pay", lambda: self.run(self.pay), expand=True)

    async def load(self) -> None:
        self.ev = await self.app.api.get(f"/events/{self.event_id}")
        if self.ev["status"] != "active":
            self.body.controls = [empty_state(ft.Icons.CONFIRMATION_NUMBER_OUTLINED, "Tickets unavailable", "This event isn't selling tickets.")]
            return
        self.set_header(top_bar("Checkout", on_back=self.app.pop))
        ev = self.ev
        self.body.controls = [ft.Container(padding=ft.Padding.symmetric(horizontal=SCREEN_PAD, vertical=8), content=ft.Column([
            event_card(ev), gap(8), h1("Tickets"),
            card(ft.Row([ft.Column([text("Quantity", 14, W.W_600), caption(f"{money(ev['price_cents'])} each")],
                                   spacing=2, expand=True),
                         icon_btn(ft.Icons.REMOVE_CIRCLE_OUTLINE, lambda _=None: self._step(-1)), self.qty_label,
                         icon_btn(ft.Icons.ADD_CIRCLE_OUTLINE, lambda _=None: self._step(1))],
                        vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=4)),
            gap(4), h1("Summary"), card(self.summary),
            caption("Payments are processed in demo mode: no real money is charged.", 12), gap(24)], spacing=10))]
        self._refresh()

    def _totals(self) -> tuple[int, int, int]:
        unit = self.ev["price_cents"]
        fee = config.SERVICE_FEE_CENTS if unit > 0 else 0
        return unit * self.qty, fee, unit * self.qty + fee

    def _refresh(self) -> None:
        sub, fee, total = self._totals()
        self.qty_label.value = str(self.qty)
        rows = [_line(f"{self.qty} × ticket", money(sub))]
        if fee:
            rows.append(_line("Service fee", money(fee)))
        rows += [divider(), _line("Total", money(total), True)]
        self.summary.controls = rows
        label = "Get free ticket" if total == 0 else f"Pay {money(total)}"
        self.btn.data = (label, self.btn.data[1])
        set_busy(self.btn, False)
        self.set_footer(ft.Container(padding=ft.Padding.symmetric(horizontal=SCREEN_PAD, vertical=12),
                                     content=ft.Row([self.btn]), bgcolor=T.p.bg,
                                     border=ft.Border.only(top=ft.BorderSide(1, T.p.border))))

    def _step(self, d: int) -> None:
        self.qty = max(1, min(10, self.qty + d))
        self._refresh()
        self.update()

    async def pay(self) -> None:
        set_busy(self.btn, True)
        self.update()
        try:
            order = await self.app.api.post(f"/events/{self.event_id}/orders", {"quantity": self.qty})
        except ApiError as e:
            self.app.toast(e.message, error=True)
            set_busy(self.btn, False)
            self.update()
            return
        self.app.replace_top(ConfirmationScreen, order=order)


class ConfirmationScreen(Screen):
    route = "/order/confirmed"

    def __init__(self, app, order: dict, **params):
        super().__init__(app, order=order, **params)
        self.order = order

    async def load(self) -> None:
        o = self.order
        ev = o["event"]
        self.set_header(top_bar())
        self.body.controls = [ft.Container(padding=ft.Padding.symmetric(horizontal=SCREEN_PAD, vertical=8), content=ft.Column([
            gap(16),
            ft.Row([sticker(ft.Icons.CHECK, 96, tilt=-0.06)], alignment=ft.MainAxisAlignment.CENTER),
            gap(8), h1("You're in!", text_align=ft.TextAlign.CENTER),
            caption("A confirmation is on its way and your ticket is saved to your account.", 14,
                    text_align=ft.TextAlign.CENTER), gap(8),
            card(ft.Column([text(ev["title"], 15, W.W_700), caption(when_long(ev["starts_at"], ev["ends_at"]), 13),
                            caption(ev["location_name"], 13), divider(),
                            _line("Order", o["order_number"]),
                            _line(f"{o['quantity']} ticket{'s' if o['quantity'] != 1 else ''}", money(o["total_cents"]),
                                  True)], spacing=8))],
            horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=8))]
        self.set_footer(ft.Container(
            padding=ft.Padding.symmetric(horizontal=SCREEN_PAD, vertical=12), bgcolor=T.p.bg,
            content=ft.Column([primary_button("View ticket", lambda: self.app.replace_top(TicketScreen, order=o)),
                               outline_button("Back to home", lambda: self.app.go_tab("/home"))], spacing=8)))


class TicketScreen(Screen):
    route = "/ticket"

    def __init__(self, app, order: dict | None = None, order_id: int | None = None, **params):
        super().__init__(app, order=order, order_id=order_id, **params)
        self.order = order
        self.order_id = order_id

    async def load(self) -> None:
        if self.order is None:
            self.order = await self.app.api.get(f"/orders/{self.order_id}")
        o = self.order
        ev = o["event"]
        self.set_header(top_bar("Your ticket", on_back=self.app.pop))
        self.body.controls = [ft.Container(padding=ft.Padding.symmetric(horizontal=SCREEN_PAD, vertical=16), content=card(
            ft.Column([text(ev["title"], 18, W.W_700, text_align=ft.TextAlign.CENTER),
                       caption(when_long(ev["starts_at"], ev["ends_at"]), 13, text_align=ft.TextAlign.CENTER),
                       caption(ev["location_name"], 13, text_align=ft.TextAlign.CENTER), gap(8),
                       ft.Container(qr_image(o["ticket_code"]), alignment=ft.Alignment.CENTER), gap(4),
                       text(o["order_number"], 16, W.W_700, text_align=ft.TextAlign.CENTER),
                       caption(f"{o['quantity']} × admit one · purchased {fmt_date(parse_dt(o['created_at']))}", 12,
                               text_align=ft.TextAlign.CENTER),
                       caption("Show this code at the door.", 12, text_align=ft.TextAlign.CENTER)],
                      horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=4), padding=24))]
        self.set_footer(ft.Container(
            padding=ft.Padding.symmetric(horizontal=SCREEN_PAD, vertical=12), bgcolor=T.p.bg,
            content=ft.Row([outline_button("View event", lambda: self.app.go(f"/event/{ev['id']}"), expand=True)])))


class MyTicketsScreen(Screen):
    route = "/tickets"

    async def load(self) -> None:
        orders = await self.app.api.get("/me/orders")
        self.set_header(top_bar("My Tickets", on_back=self.app.pop))
        if not orders:
            self.body.controls = [empty_state(ft.Icons.CONFIRMATION_NUMBER_OUTLINED, "No tickets", "Grab one from an event page and it shows up here.")]
            return
        rows = [event_card(o["event"], lambda _=None, o=o: self.app.push(TicketScreen, order=o),
                           badge_text=f"{o['quantity']} ticket{'s' if o['quantity'] != 1 else ''}") for o in orders]
        self.body.controls = [ft.Container(padding=ft.Padding.symmetric(horizontal=SCREEN_PAD, vertical=8),
                                           content=ft.Column(rows, spacing=10))]
