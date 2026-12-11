"""SocialSponge mobile entry point.

    pip install -r requirements.txt
    flet run                      # desktop window for quick iteration
    flet run --android / --ios    # on a connected device or simulator
"""
import flet as ft

from app import App
from screens.splash import SplashScreen
from theme import T


async def main(page: ft.Page) -> None:
    # Set up the window first
    page.title = "SocialSponge"
    page.padding = 0
    page.spacing = 0
    page.theme = ft.Theme(color_scheme_seed="#1F8F55", font_family="Roboto")
    if page.platform in (ft.PagePlatform.MACOS, ft.PagePlatform.WINDOWS, ft.PagePlatform.LINUX):
        page.window.width, page.window.height = 390, 844  # phone-sized window for development

    T.apply(page, "system")
    app = App(page)

    def on_view_pop(_):
        app.pop()

    def on_brightness(_):
        app.on_platform_brightness()

    # Hook up navigation and theme events
    page.on_view_pop = on_view_pop
    page.on_platform_brightness_change = on_brightness
    app.push(SplashScreen)


if __name__ == "__main__":
    ft.run(main)
