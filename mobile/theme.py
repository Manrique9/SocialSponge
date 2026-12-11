"""Design tokens lifted from the Figma file. One place to change the look."""
from dataclasses import dataclass

import flet as ft


@dataclass(frozen=True)
class Palette:
    bg: str
    surface: str       # cards, inputs (Figma #F2F2F2)
    text: str          # Figma #1C1C1C
    text_2: str        # secondary, Figma #666666
    muted: str         # placeholders / chevrons, Figma #9E9E9E
    border: str        # Figma #DEDEDE
    primary: str       # Figma #1B9651
    primary_tint: str  # Figma #E5F5EB
    on_primary: str
    danger: str
    accent: str = "#E8A317"  # gold: used sparingly (highlights, stickers)
    brick: str = "#B5482F"   # third colour for event accent bars


# White background, light grey cards, green accent. deep green + gold, no pure white / pure black.
LIGHT = Palette(bg="#FFFFFF", surface="#F2F2F2", text="#1C1C1C", text_2="#666666", muted="#9E9E9E",
                border="#DEDEDE", primary="#1F8F55", primary_tint="#E5F5EB", on_primary="#FFFFFF",
                danger="#B3261E", accent="#E8A317", brick="#B5482F")
DARK = Palette(bg="#111510", surface="#1B211A", text="#EFEBDD", text_2="#A9AD9E", muted="#767A6C",
               border="#2E352C", primary="#4FBF82", primary_tint="#1D3022", on_primary="#0B1A10",
               danger="#F2A59E", accent="#F2B93B", brick="#D9755B")


class _Theme:
    """Module-level singleton: components read `T.p.<token>` when they are built."""

    def __init__(self):
        self.p: Palette = LIGHT
        self.mode: str = "system"  # light | dark | system

    def apply(self, page: ft.Page, mode: str) -> None:
        self.mode = mode
        if mode == "system":
            dark = page.platform_brightness == ft.Brightness.DARK
        else:
            dark = mode == "dark"
        self.p = DARK if dark else LIGHT
        page.theme_mode = ft.ThemeMode.DARK if dark else ft.ThemeMode.LIGHT
        page.bgcolor = self.p.bg


T = _Theme()

RADIUS_CARD = 8    # squarer than the usual 12-16: reads more like a printed flyer
RADIUS_PILL = 17
DISPLAY_FONT = None  # e.g. "Archivo Black" once registered in main.py (page.fonts); None = default font
SCREEN_PAD = 32  # horizontal padding used on every Figma screen
