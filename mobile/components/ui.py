"""Shared component library: text, buttons, inputs, chips, cards, rows, states.
Sizes and colours come from the Figma file via theme.py."""
from collections.abc import Callable

import flet as ft

from theme import DISPLAY_FONT, RADIUS_CARD, RADIUS_PILL, SCREEN_PAD, T
from util import distance_label, initials, when_short

W = ft.FontWeight
Handler = Callable[..., object] | None


# ------------------------------------------------------------------ icons
_ICONS = {
    "watercolor": ft.Icons.PALETTE, "camera": ft.Icons.PHOTO_CAMERA_OUTLINED, "soccer": ft.Icons.SPORTS_SOCCER,
    "smash": ft.Icons.SPORTS_ESPORTS, "catan": ft.Icons.SPORTS_ESPORTS,
    "academic": ft.Icons.SCHOOL, "social": ft.Icons.CELEBRATION, "sports": ft.Icons.SPORTS_BASKETBALL,
    "entertainment": ft.Icons.THEATER_COMEDY, "clubs": ft.Icons.GROUPS_OUTLINED, "art & design": ft.Icons.PALETTE,
    "art": ft.Icons.PALETTE, "music": ft.Icons.MUSIC_NOTE, "gaming": ft.Icons.SPORTS_ESPORTS,
    "outdoors": ft.Icons.TERRAIN, "tech": ft.Icons.COMPUTER, "wellness": ft.Icons.SELF_IMPROVEMENT,
    "food": ft.Icons.RESTAURANT, "books": ft.Icons.MENU_BOOK, "cooking": ft.Icons.RESTAURANT,
    "photo": ft.Icons.PHOTO_CAMERA_OUTLINED, "theater": ft.Icons.THEATER_COMEDY, "chess": ft.Icons.EXTENSION,
}


def icon_for(name: str) -> str:
    """Icon for a category / interest / club name (data keeps its emoji; the UI shows icons)."""
    n = (name or "").lower()
    for key, icon in _ICONS.items():
        if key in n:
            return icon
    return ft.Icons.TAG


def sticker(icon, size: float = 48, *, bg: str | None = None, fg: str | None = None, tilt: float = -0.05) -> ft.Container:
    """Icon on a square tile, tilted a few degrees like a stuck-on label."""
    return ft.Container(content=ft.Icon(icon, size=size * 0.5, color=fg or T.p.primary), width=size, height=size,
                        bgcolor=bg or T.p.primary_tint, border_radius=RADIUS_CARD + 2, alignment=ft.Alignment.CENTER,
                        rotate=ft.Rotate(angle=tilt))


# ------------------------------------------------------------------ text & spacing
def text(value: str, size: float = 14, weight=W.W_400, color: str | None = None, **kw) -> ft.Text:
    return ft.Text(value, size=size, weight=weight, color=color or T.p.text, **kw)


def display(value: str, size: float = 22, color: str | None = None, **kw) -> ft.Text:
    """Heading style: heavy weight. Set DISPLAY_FONT in theme.py (and register it in main.py) for a custom face."""
    return ft.Text(value, size=size, font_family=DISPLAY_FONT, weight=W.W_800, color=color or T.p.text, **kw)


def h1(value: str, **kw) -> ft.Text:  # screen titles
    return display(value, 24, **kw)


def h2(value: str, **kw) -> ft.Text:  # section headers
    return display(value, 15, **kw)


def caption(value: str, size: float = 12, weight=W.W_400, **kw) -> ft.Text:
    return text(value, size, weight, T.p.text_2, **kw)


def gap(h: float = 16, w: float | None = None) -> ft.Container:
    return ft.Container(height=h, width=w)


def pad_x(content: ft.Control, v: float = 0) -> ft.Container:
    return ft.Container(content=content, padding=ft.Padding.symmetric(horizontal=SCREEN_PAD, vertical=v))


def divider(indent: float = 0) -> ft.Container:
    return ft.Container(height=1, bgcolor=T.p.border, margin=ft.Margin.only(left=indent))


# ------------------------------------------------------------------ buttons
def _btn(label: str, on_click: Handler, bg: str | None, fg: str, *, side: ft.BorderSide | None = None,
         height: float = 56, icon=None, disabled: bool = False, expand: bool = False) -> ft.Button:
    b = ft.Button(
        content=ft.Text(label, size=15, weight=W.W_600, color=fg), icon=icon, icon_color=fg, on_click=on_click,
        height=height, disabled=disabled, expand=expand,
        style=ft.ButtonStyle(bgcolor=bg, shape=ft.RoundedRectangleBorder(radius=12), side=side, elevation=0))
    b.data = (label, fg)
    return b


def primary_button(label: str, on_click: Handler = None, **kw) -> ft.Button:
    return _btn(label, on_click, T.p.primary, T.p.on_primary, **kw)


def secondary_button(label: str, on_click: Handler = None, **kw) -> ft.Button:
    return _btn(label, on_click, T.p.surface, T.p.text, **kw)


def outline_button(label: str, on_click: Handler = None, **kw) -> ft.Button:
    return _btn(label, on_click, None, T.p.text, side=ft.BorderSide(1, T.p.border), **kw)


def danger_button(label: str, on_click: Handler = None, **kw) -> ft.Button:
    return _btn(label, on_click, T.p.danger, "#FFFFFF", **kw)


def danger_outline_button(label: str, on_click: Handler = None, **kw) -> ft.Button:
    return _btn(label, on_click, None, T.p.danger, side=ft.BorderSide(1, T.p.danger), **kw)


def link_button(label: str, on_click: Handler = None, color: str | None = None, size: float = 13) -> ft.TextButton:
    return ft.TextButton(content=ft.Text(label, size=size, weight=W.W_600, color=color or T.p.primary),
                         on_click=on_click)


def set_busy(btn: ft.Button, busy: bool, label: str | None = None) -> None:
    """Disable a button and show a spinner while a request is in flight."""
    original, fg = btn.data
    btn.disabled = busy
    btn.content = (ft.ProgressRing(width=18, height=18, stroke_width=2, color=fg) if busy
                   else ft.Text(label or original, size=15, weight=W.W_600, color=fg))
    if label and not busy:
        btn.data = (label, fg)


def icon_btn(icon, on_click: Handler = None, *, color: str | None = None, size: float = 24,
             tooltip: str | None = None) -> ft.IconButton:
    return ft.IconButton(icon=icon, icon_color=color or T.p.text, icon_size=size, on_click=on_click, tooltip=tooltip)


# ------------------------------------------------------------------ inputs
def field(hint: str = "", *, value: str = "", password: bool = False, keyboard=None, multiline: bool = False,
          min_lines: int | None = None, on_change: Handler = None, on_submit: Handler = None, prefix_icon=None,
          autofocus: bool = False, read_only: bool = False, max_length: int | None = None, **kw) -> ft.TextField:
    return ft.TextField(
        value=value, hint_text=hint, password=password, can_reveal_password=password, keyboard_type=keyboard,
        multiline=multiline, min_lines=min_lines if multiline else None, max_lines=6 if multiline else 1,
        on_change=on_change, on_submit=on_submit, prefix_icon=prefix_icon, autofocus=autofocus,
        read_only=read_only, max_length=max_length, filled=True, fill_color=T.p.surface,
        border_radius=RADIUS_CARD, border_width=0, focused_border_width=1.5, focused_border_color=T.p.primary,
        color=T.p.text, text_size=14, hint_style=ft.TextStyle(color=T.p.muted, size=14),
        content_padding=ft.Padding.symmetric(horizontal=16, vertical=14), cursor_color=T.p.primary, **kw)


def labeled(label: str, control: ft.Control) -> ft.Column:
    return ft.Column([caption(label, 13, W.W_500), control], spacing=6, tight=True,
                     horizontal_alignment=ft.CrossAxisAlignment.STRETCH)


def clear_errors(*fields: ft.TextField) -> None:
    for f in fields:
        f.error = None


def apply_errors(fields: dict[str, ft.Control], errors: dict[str, str]) -> bool:
    """Show API field errors on matching inputs. Returns True if any matched."""
    hit = False
    for name, msg in errors.items():
        if name in fields:
            fields[name].error = msg
            hit = True
    return hit


def dropdown(options: list[tuple[str, str]], value: str | None, on_select: Handler = None,
             hint: str = "") -> ft.Dropdown:
    return ft.Dropdown(
        options=[ft.DropdownOption(key=k, text=t) for k, t in options], value=value, hint_text=hint,
        on_select=on_select, filled=True, fill_color=T.p.surface, border_radius=RADIUS_CARD, border_width=0,
        text_size=14, content_padding=ft.Padding.symmetric(horizontal=16, vertical=14), expand=True)


def picker_field(value_text: str, placeholder: str, on_click: Handler, *, icon=None,
                 error: str | None = None) -> ft.Column:
    """Looks like an input but opens a picker when tapped (date, time)."""
    row = ft.Container(
        content=ft.Row([ft.Icon(icon, size=18, color=T.p.text_2) if icon else gap(0),
                        text(value_text or placeholder, 14, color=T.p.text if value_text else T.p.muted,
                             expand=True, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)], spacing=8),
        bgcolor=T.p.surface, border_radius=RADIUS_CARD, padding=ft.Padding.symmetric(horizontal=16, vertical=15),
        on_click=on_click, ink=True)
    return ft.Column([row] + ([text(error, 12, color=T.p.danger)] if error else []), spacing=4, tight=True,
                     horizontal_alignment=ft.CrossAxisAlignment.STRETCH)


def search_pill(placeholder: str = "Search events...", on_click: Handler = None, on_change: Handler = None,
                on_submit: Handler = None, autofocus: bool = False, value: str = "") -> ft.Control:
    if on_click:  # read-only look-alike used on the Dashboard
        return ft.Container(
            content=ft.Row([ft.Icon(ft.Icons.SEARCH, size=20, color=T.p.muted),
                            text(placeholder, 13, color=T.p.muted)], spacing=10),
            bgcolor=T.p.surface, border_radius=22, height=44, padding=ft.Padding.symmetric(horizontal=16),
            on_click=on_click, ink=True)
    return ft.TextField(
        value=value, hint_text=placeholder, on_change=on_change, on_submit=on_submit, autofocus=autofocus,
        prefix_icon=ft.Icons.SEARCH, filled=True, fill_color=T.p.surface, border_radius=22, border_width=0,
        height=44, text_size=13, color=T.p.text, content_padding=ft.Padding.symmetric(horizontal=8),
        hint_style=ft.TextStyle(color=T.p.muted, size=13), cursor_color=T.p.primary)


# ------------------------------------------------------------------ chips, avatars, badges
def chip(label: str, selected: bool = False, on_click: Handler = None, *, height: float = 34) -> ft.Container:
    return ft.Container(
        content=text(label, 12, W.W_500, T.p.on_primary if selected else T.p.text),
        height=height, padding=ft.Padding.symmetric(horizontal=16), alignment=ft.Alignment.CENTER,
        bgcolor=T.p.primary if selected else T.p.bg,
        border=ft.Border.all(1, T.p.primary if selected else T.p.border),
        border_radius=RADIUS_PILL, on_click=on_click, ink=True)


def static_chip(label: str) -> ft.Container:
    return ft.Container(content=text(label, 12, W.W_500, T.p.primary), bgcolor=T.p.primary_tint,
                        padding=ft.Padding.symmetric(horizontal=14, vertical=9), border_radius=RADIUS_PILL)


def chip_wrap(chips: list[ft.Control], spacing: float = 8) -> ft.Row:
    return ft.Row(chips, wrap=True, spacing=spacing, run_spacing=spacing)


def chip_scroller(chips: list[ft.Control]) -> ft.Row:
    return ft.Row(chips, scroll=ft.ScrollMode.AUTO, spacing=8)


def avatar(name: str, size: float = 40, url: str | None = None, bg: str | None = None) -> ft.Container:
    return ft.Container(
        width=size, height=size, border_radius=size / 2, bgcolor=bg or T.p.surface, alignment=ft.Alignment.CENTER,
        image=ft.DecorationImage(src=url, fit=ft.BoxFit.COVER) if url else None,
        content=None if url else text(initials(name), size * 0.34, W.W_600),
        border=ft.Border.all(1, T.p.border))


def badge(label: str, bg: str | None = None, fg: str | None = None) -> ft.Container:
    return ft.Container(content=text(label, 11, W.W_600, fg or T.p.primary), bgcolor=bg or T.p.primary_tint,
                        padding=ft.Padding.symmetric(horizontal=8, vertical=3), border_radius=3)


def banner(message: str, *, tone: str = "info", action: ft.Control | None = None) -> ft.Container:
    bg, fg = {"info": (T.p.primary_tint, T.p.primary), "warn": ("#FFF4E5", "#B26A00"),
              "error": (T.p.surface, T.p.danger)}[tone]
    return ft.Container(content=ft.Row([text(message, 13, W.W_500, fg, expand=True)] + ([action] if action else []),
                                       vertical_alignment=ft.CrossAxisAlignment.CENTER),
                        bgcolor=bg, border_radius=RADIUS_CARD, padding=ft.Padding.symmetric(horizontal=14, vertical=10))


# ------------------------------------------------------------------ cards
def card(content: ft.Control, *, padding: float = 16, on_click: Handler = None,
         bgcolor: str | None = None) -> ft.Container:
    return ft.Container(content=content, bgcolor=bgcolor or T.p.surface, border_radius=RADIUS_CARD,
                        padding=padding, on_click=on_click, ink=bool(on_click))


def event_card(ev: dict, on_click: Handler = None, *, badge_text: str | None = None, show_distance: bool = False,
               trailing: ft.Control | None = None) -> ft.Container:
    """List row used on Dashboard, Search, Profile, Saved, Calendar: green accent bar + three lines."""
    place = ev["location_name"]
    if show_distance and ev.get("distance_km") is not None:
        place += f" · {distance_label(ev['distance_km']).replace(' away', '')}"
    lines = ft.Column([text(ev["title"], 14, W.W_600, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                       caption(when_short(ev["starts_at"])),
                       caption(place, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS)],
                      spacing=4, expand=True, alignment=ft.MainAxisAlignment.CENTER)
    if trailing is not None:
        right = trailing
    elif badge_text:
        right = text(badge_text.upper(), 10, W.W_700, T.p.primary)
    elif ev.get("status") in ("pending", "cancelled", "flagged"):
        right = badge(ev["status"].title(), T.p.border, T.p.text_2)
    else:
        right = ft.Icon(ft.Icons.CHEVRON_RIGHT, size=20, color=T.p.muted)
    bar = T.p.primary
    return ft.Container(
        content=ft.Row([ft.Container(width=5, bgcolor=bar), lines,
                        ft.Container(content=right, padding=ft.Padding.only(right=14))],
                       spacing=16, vertical_alignment=ft.CrossAxisAlignment.STRETCH),
        height=80, bgcolor=T.p.surface, border_radius=RADIUS_CARD, on_click=on_click, ink=True,
        clip_behavior=ft.ClipBehavior.ANTI_ALIAS)


def event_tile(ev: dict, on_click: Handler = None, width: float = 163) -> ft.Container:
    """Compact card for 'Recommended for You'."""
    hero = ft.Container(
        height=80, bgcolor=T.p.primary_tint, alignment=ft.Alignment.CENTER,
        image=ft.DecorationImage(src=ev["cover_url"], fit=ft.BoxFit.COVER) if ev.get("cover_url") else None,
        content=None if ev.get("cover_url") else ft.Icon(icon_for(ev["category"]["name"]), size=32, color=T.p.primary))
    body = ft.Container(padding=12, content=ft.Column([
        text(ev["title"], 13, W.W_600, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
        caption(when_short(ev["starts_at"]).split(" • ")[0], 11)], spacing=4))
    return ft.Container(content=ft.Column([hero, body], spacing=0), width=width, bgcolor=T.p.surface,
                        border_radius=RADIUS_CARD, on_click=on_click, ink=True,
                        clip_behavior=ft.ClipBehavior.ANTI_ALIAS)


def section_header(title: str, action: str | None = None, on_action: Handler = None) -> ft.Row:
    return ft.Row([h2(title)] + ([link_button(action, on_action)] if action else []),
                  alignment=ft.MainAxisAlignment.SPACE_BETWEEN, vertical_alignment=ft.CrossAxisAlignment.CENTER)


def info_row(icon, value: str, on_click: Handler = None) -> ft.Container:
    return ft.Container(content=ft.Row([ft.Icon(icon, size=18, color=T.p.text_2), text(value, 13, expand=True)],
                                       spacing=10),
                        padding=ft.Padding.symmetric(vertical=5), on_click=on_click)


def settings_row(icon, label: str, *, on_click: Handler = None, trailing: ft.Control | None = None,
                 danger: bool = False) -> ft.Container:
    color = T.p.danger if danger else T.p.text
    chevron = trailing or (ft.Icon(ft.Icons.CHEVRON_RIGHT, size=20, color=T.p.muted) if on_click else gap(0))
    return ft.Container(
        content=ft.Row([
            ft.Container(content=ft.Icon(icon, size=20, color=T.p.danger if danger else T.p.primary),
                         width=36, height=36, bgcolor=T.p.surface if danger else T.p.primary_tint,
                         border_radius=5, alignment=ft.Alignment.CENTER),
            text(label, 14, W.W_500, color, expand=True), chevron],
            spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        padding=ft.Padding.symmetric(vertical=10), on_click=on_click, ink=bool(on_click))


def switch(value: bool, on_change: Handler = None) -> ft.Switch:
    return ft.Switch(value=value, on_change=on_change, active_color="#FFFFFF", active_track_color=T.p.primary,
                     inactive_track_color=T.p.border)


# ------------------------------------------------------------------ states
def loading(height: float | None = 160) -> ft.Container:
    return ft.Container(content=ft.ProgressRing(width=28, height=28, stroke_width=3, color=T.p.primary),
                        alignment=ft.Alignment.CENTER, height=height)


def empty_state(icon, title: str, subtitle: str = "", action: ft.Control | None = None) -> ft.Container:
    col: list[ft.Control] = [sticker(icon, 64), gap(8), text(title, 15, W.W_600, text_align=ft.TextAlign.CENTER)]
    if subtitle:
        col.append(caption(subtitle, 13, text_align=ft.TextAlign.CENTER))
    if action:
        col += [gap(8), action]
    return ft.Container(content=ft.Column(col, horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=4),
                        alignment=ft.Alignment.CENTER, padding=32)


def error_state(message: str, on_retry: Handler = None) -> ft.Container:
    return empty_state(ft.Icons.ERROR_OUTLINE, "Something went wrong", message, link_button("Try again", on_retry) if on_retry else None)


# ------------------------------------------------------------------ headers / bars
def top_bar(title: str | None = None, *, on_back: Handler = None, actions: list[ft.Control] | None = None,
            left: ft.Control | None = None) -> ft.Container:
    lead = icon_btn(ft.Icons.ARROW_BACK, on_back) if on_back else (left or gap(0, 48))
    mid = display(title or "", 16, text_align=ft.TextAlign.CENTER, expand=True)
    return ft.Container(content=ft.Row([lead, mid, ft.Row(actions or [gap(0, 48)], spacing=0)],
                                       vertical_alignment=ft.CrossAxisAlignment.CENTER),
                        padding=ft.Padding.symmetric(horizontal=8, vertical=4))


def screen_title(title: str, trailing: ft.Control | None = None) -> ft.Container:
    return ft.Container(content=ft.Row([h1(title, expand=True)] + ([trailing] if trailing else []),
                                       vertical_alignment=ft.CrossAxisAlignment.CENTER),
                        padding=ft.Padding.only(left=24, right=16, top=16, bottom=8))


def bottom_action_bar(*controls: ft.Control) -> ft.Container:
    return ft.Container(content=ft.Row(list(controls), spacing=12),
                        padding=ft.Padding.symmetric(horizontal=SCREEN_PAD, vertical=12), bgcolor=T.p.bg,
                        border=ft.Border.only(top=ft.BorderSide(1, T.p.border)))
