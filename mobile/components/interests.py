"""Interest picker used by Onboarding and Settings -> Edit interests."""
import flet as ft

from components.ui import caption, chip_wrap, field, gap, chip, text, W
from theme import T


class InterestPicker:
    """Chips for preset hobbies + a 'Don't see yours?' box that adds custom ones."""

    def __init__(self, interests: list[dict], selected_ids: set[int], customs: list[str], on_change=None):
        self.interests = interests
        self.selected = set(selected_ids)
        self.customs = list(customs)
        self.on_change = on_change
        self.box = field("Type a hobby...", on_submit=self._add, max_length=40)
        self.chips = ft.Row(wrap=True, spacing=8, run_spacing=8)
        self.control = ft.Column([self.chips, gap(20), caption("Don't see yours?", 13, W.W_500),
                                  ft.Row([ft.Container(self.box, expand=True),
                                          ft.IconButton(icon=ft.Icons.ADD, icon_color=T.p.on_primary,
                                                        bgcolor=T.p.primary, on_click=self._add)], spacing=8)],
                                 spacing=8)
        self._render()

    @property
    def has_selection(self) -> bool:
        return bool(self.selected or self.customs)

    def _render(self) -> None:
        self.chips.controls = (
            [chip(i["name"], i["id"] in self.selected,
                  lambda _=None, i=i: self._toggle_id(i["id"])) for i in self.interests]
            + [chip(c, True, lambda _=None, c=c: self._remove_custom(c)) for c in self.customs])

    def _changed(self) -> None:
        self._render()
        if self.on_change:
            self.on_change()
        try:
            self.control.update()
        except RuntimeError:  # not mounted yet (e.g. in tests)
            pass

    def _toggle_id(self, iid: int) -> None:
        self.selected.symmetric_difference_update({iid})
        self._changed()

    def _remove_custom(self, name: str) -> None:
        self.customs.remove(name)
        self._changed()

    def _add(self, _=None) -> None:
        name = (self.box.value or "").strip()
        known = {i["name"].lower() for i in self.interests} | {c.lower() for c in self.customs}
        if len(name) >= 2 and name.lower() not in known:
            self.customs.append(name)
        self.box.value = ""
        self._changed()
