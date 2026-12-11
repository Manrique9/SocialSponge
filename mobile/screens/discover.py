"""Search, filters (category / date / distance) and the categories grid."""
import asyncio
from datetime import date, timedelta

import flet as ft
from components.ui import icon_for

from api import ApiError
from components.pickers import pick_date
from components.ui import (W, apply_errors, caption, card, chip, chip_wrap, empty_state, event_card, gap, h1,
                           icon_btn, labeled, link_button, loading, pad_x, picker_field, primary_button, search_pill,
                           text, top_bar)
from screens.base import Screen
from theme import SCREEN_PAD, T
from util import fmt_date, local_day_start_utc

KM_PER_MILE = 1.609344
DISTANCES = [("Anywhere", None), ("1 mi", 1.0), ("5 mi", 5.0), ("10 mi", 10.0), ("25 mi", 25.0)]


def blank_filters() -> dict:
    return {"category_ids": [], "date_from": None, "date_to": None, "radius_mi": None}


def filters_active(f: dict) -> bool:
    return bool(f["category_ids"] or f["date_from"] or f["date_to"] or f["radius_mi"])


class SearchScreen(Screen):
    route = "/search"

    def __init__(self, app, query: str = "", category_ids: list[int] | None = None, **params):
        super().__init__(app, query=query, category_ids=category_ids, **params)
        self.filters = blank_filters()
        self.filters["category_ids"] = list(category_ids or [])
        self.q = query
        self.recent: list[str] = []
        self.results: list[dict] = []
        self._version = 0
        self.results_box = ft.Column(spacing=10)
        self.input = search_pill("Search events...", on_change=self._on_change, on_submit=self._on_submit,
                                 autofocus=not category_ids, value=query)

    async def load(self) -> None:
        self.recent = await self.app.pref_get_json("recent_searches", [])
        self._render_header()
        self.body.controls = [ft.Container(padding=ft.Padding.symmetric(horizontal=SCREEN_PAD), content=ft.Column(
            [self.results_box], spacing=0)), gap(24)]
        await self.run_search(save=False)

    def _render_header(self) -> None:
        dot = ft.Container(width=8, height=8, border_radius=4, bgcolor=T.p.primary, right=10, top=10,
                           visible=filters_active(self.filters))
        tune = ft.Stack([icon_btn(ft.Icons.TUNE, self._open_filters), dot], width=48, height=48)
        self.set_header(ft.Container(padding=ft.Padding.only(left=8, right=24, top=4, bottom=4), content=ft.Row(
            [icon_btn(ft.Icons.ARROW_BACK, self.app.pop), ft.Container(self.input, expand=True), tune], spacing=0)))

    def _open_filters(self, _=None) -> None:
        self.app.push(FilterScreen, initial=self.filters, on_apply=self._apply_filters)

    def _apply_filters(self, filters: dict) -> None:
        self.filters = filters
        self._render_header()
        self.run(self.run_search)

    # ----- searching
    async def _on_change(self, e) -> None:
        self.q = e.control.value or ""
        self._version += 1
        v = self._version
        await asyncio.sleep(0.35)  # debounce typing
        if v == self._version and self.active:
            await self.run_search(save=False)

    async def _on_submit(self, e) -> None:
        self.q = e.control.value or ""
        await self.run_search(save=True)

    def _params(self) -> dict:
        f = self.filters
        p: dict = {"q": self.q.strip() or None, "category_id": f["category_ids"] or None, "limit": 50}
        if f["date_from"]:
            p["date_from"] = local_day_start_utc(f["date_from"])
        if f["date_to"]:
            p["date_to"] = local_day_start_utc(f["date_to"] + timedelta(days=1))  # inclusive end day
        return p

    async def run_search(self, save: bool = False) -> None:
        params = self._params()
        radius_mi = self.filters["radius_mi"]
        if radius_mi:
            loc = await self.app.get_location()
            if loc.coords:
                params.update(lat=loc.coords[0], lng=loc.coords[1], radius_km=radius_mi * KM_PER_MILE, sort="distance")
            else:
                self.app.toast("Turn on location to filter by distance", error=True)
        self.results_box.controls = [loading(160)]
        self.update()
        try:
            self.results = await self.app.api.get("/events", **params)
        except ApiError as e:
            self.results_box.controls = [caption(e.message)]
            self.update()
            return
        if save and self.q.strip():
            q = self.q.strip()
            self.recent = [q] + [r for r in self.recent if r.lower() != q.lower()]
            self.recent = self.recent[:6]
            await self.app.pref_set_json("recent_searches", self.recent)
        self._render_results()
        self.update()

    def _render_results(self) -> None:
        rows: list[ft.Control] = []
        if not self.q.strip() and self.recent:
            rows += [caption("Recent searches", 13, W.W_500),
                     chip_wrap([chip(r, False, lambda _=None, r=r: self._use_recent(r)) for r in self.recent]), gap(8)]
        n = len(self.results)
        title = (f"{n} result{'s' if n != 1 else ''}" if (self.q.strip() or filters_active(self.filters))
                 else "Upcoming events")
        rows.append(text(title, 16, W.W_600))
        if self.results:
            rows += [event_card(e, lambda _=None, e=e: self.app.go(f"/event/{e['id']}"),
                                show_distance=self.filters["radius_mi"] is not None) for e in self.results]
        else:
            rows.append(empty_state(ft.Icons.SEARCH_OFF, "Nothing matches", "Try fewer filters, or search for something else."))
        self.results_box.controls = rows

    def _use_recent(self, q: str) -> None:
        self.q = q
        self.input.value = q
        self.run(self.run_search, True)


class FilterScreen(Screen):
    route = "/filters"

    def __init__(self, app, initial: dict | None = None, on_apply=None, **params):
        super().__init__(app, initial=initial, on_apply=on_apply, **params)
        self.f = {**blank_filters(), **(initial or {})}
        self.f["category_ids"] = list(self.f["category_ids"])
        self.on_apply = on_apply
        self.categories: list[dict] = []
        self.error: str | None = None

    async def load(self) -> None:
        self.categories = await self.app.api.get("/categories")
        self._render()

    def _render(self) -> None:
        self.set_header(top_bar("Filter Events", left=icon_btn(ft.Icons.CLOSE, self.app.pop),
                                actions=[link_button("Reset", self._reset, T.p.text_2, 14)]))
        cats = [chip(c["name"], c["id"] in self.f["category_ids"],
                     lambda _=None, c=c: self._toggle_cat(c["id"])) for c in self.categories]
        dist = [chip(label, self.f["radius_mi"] == mi, lambda _=None, mi=mi: self._set_radius(mi))
                for label, mi in DISTANCES]
        df, dt = self.f["date_from"], self.f["date_to"]
        self.body.controls = [ft.Container(padding=ft.Padding.symmetric(horizontal=SCREEN_PAD, vertical=8), content=ft.Column([
            text("Category", 16, W.W_600), chip_wrap(cats), gap(12),
            text("Date", 16, W.W_600),
            ft.Row([ft.Container(labeled("From", picker_field(fmt_date(df) if df else "", "Any date", self._pick_from,
                                                              icon=ft.Icons.CALENDAR_TODAY)), expand=True),
                    ft.Container(labeled("To", picker_field(fmt_date(dt) if dt else "", "Any date", self._pick_to,
                                                            icon=ft.Icons.CALENDAR_TODAY, error=self.error)), expand=True)],
                   spacing=12, vertical_alignment=ft.CrossAxisAlignment.START),
            gap(12), text("Distance", 16, W.W_600), caption("Measured from your current location", 12),
            chip_wrap(dist), gap(24)], spacing=8))]
        self.set_footer(ft.Container(padding=ft.Padding.symmetric(horizontal=SCREEN_PAD, vertical=12),
                                     content=ft.Row([primary_button("Apply filters", self._apply, expand=True)])))

    def _toggle_cat(self, cid: int) -> None:
        ids = self.f["category_ids"]
        ids.remove(cid) if cid in ids else ids.append(cid)
        self._render()
        self.update()

    def _set_radius(self, mi) -> None:
        self.f["radius_mi"] = mi
        self._render()
        self.update()

    def _pick_from(self, _=None) -> None:
        pick_date(self.app, self.f["date_from"], self._set_from, first=date.today() - timedelta(days=30))

    def _pick_to(self, _=None) -> None:
        pick_date(self.app, self.f["date_to"], self._set_to, first=date.today() - timedelta(days=30))

    def _set_from(self, d) -> None:
        self.f["date_from"] = d
        self._render()
        self.update()

    def _set_to(self, d) -> None:
        self.f["date_to"] = d
        self._render()
        self.update()

    def _reset(self) -> None:
        self.f = blank_filters()
        self.error = None
        self._render()
        self.update()

    def _apply(self) -> None:
        df, dt = self.f["date_from"], self.f["date_to"]
        if df and dt and dt < df:
            self.error = "End date must be after the start"
            self._render()
            self.update()
            return
        if self.on_apply:
            self.on_apply(self.f)
        self.app.pop()


class CategoriesScreen(Screen):
    """Grid of categories with live event counts; tapping one opens search pre-filtered."""
    route = "/categories"

    async def load(self) -> None:
        cats = await self.app.api.get("/categories")
        self.set_header(top_bar("Categories", on_back=self.app.pop))
        tiles = [ft.Container(
            content=ft.Column([ft.Row([ft.Icon(icon_for(c["name"]), size=18, color=T.p.primary), text(c["name"], 12, W.W_700, expand=True)], spacing=6),
                               caption(f"{c['event_count']} event{'' if c['event_count'] == 1 else 's'}", 12)],
                              spacing=6, alignment=ft.MainAxisAlignment.CENTER),
            bgcolor=T.p.surface, border_radius=6, padding=16, width=159, height=94, ink=True,
            on_click=lambda _=None, c=c: self.app.push(SearchScreen, category_ids=[c["id"]])) for c in cats]
        self.body.controls = [ft.Container(padding=ft.Padding.symmetric(horizontal=SCREEN_PAD, vertical=12),
                                           content=ft.Row(tiles, wrap=True, spacing=12, run_spacing=12))]
