"""Bottom tab bar from the Figma file: Home · Near You · Calendar · [+] · Clubs · Messages · Profile."""
import flet as ft

from theme import T

TABS = [("/home", ft.Icons.HOME_OUTLINED, ft.Icons.HOME),
        ("/near", ft.Icons.LOCATION_ON_OUTLINED, ft.Icons.LOCATION_ON),
        ("/calendar", ft.Icons.CALENDAR_MONTH_OUTLINED, ft.Icons.CALENDAR_MONTH),
        None,  # centre slot is taken by the create button
        ("/clubs", ft.Icons.PEOPLE_OUTLINE, ft.Icons.PEOPLE),
        ("/messages", ft.Icons.CHAT_BUBBLE_OUTLINE, ft.Icons.CHAT_BUBBLE),
        ("/profile", ft.Icons.PERSON_OUTLINE, ft.Icons.PERSON)]


def tab_bar(app, active: str, unread: bool = False) -> dict:
    """Returns View kwargs: bottom_appbar plus a centre-docked create button."""
    items: list[ft.Control] = []
    for tab in TABS:
        if tab is None:
            items.append(ft.Container(width=60))
            continue
        route, outline, filled = tab
        on = route == active
        icon = ft.Icon(filled if on else outline, size=29, color=T.p.primary if on else T.p.text)
        dot = ft.Container(width=6, height=6, border_radius=3, bgcolor=T.p.primary if on else None)
        items.append(ft.Container(
            content=ft.Column([icon, dot], spacing=2, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
            on_click=lambda _=None, r=route: app.go_tab(r), padding=ft.Padding.symmetric(horizontal=2, vertical=4)))
    bar = ft.BottomAppBar(content=ft.Row(items, alignment=ft.MainAxisAlignment.SPACE_AROUND), bgcolor=T.p.bg,
                          height=84, notch_margin=8, elevation=12, padding=0)
    fab = ft.FloatingActionButton(content=ft.Icon(ft.Icons.ADD, size=36, color=T.p.on_primary), bgcolor=T.p.primary,
                                  width=64, height=64, shape=ft.CircleBorder(), on_click=lambda: app.go("/event/new"))
    return {"bottom_appbar": bar, "floating_action_button": fab,
            "floating_action_button_location": ft.FloatingActionButtonLocation.CENTER_DOCKED}
