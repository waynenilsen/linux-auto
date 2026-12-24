# SPDX-License-Identifier: MIT
"""Glanceable landscape metrics for 800x480 and 1280x720 car viewports."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CarLayout:
    width: int
    height: int
    rail_width: int
    rail_button: int
    rail_gap: int
    content_pad: int
    card_gap: int
    card_radius: int
    card_min_height: int
    font_pt: int
    title_pt: int
    gdk_dpi_scale: str
    gdk_scale: str
    gtk_font: str

    @property
    def content_width(self) -> int:
        return max(self.width - self.rail_width, 1)

    @property
    def card_width(self) -> int:
        inner = self.content_width - (self.content_pad * 2) - self.card_gap
        return max(inner // 2, 1)

    @property
    def card_height(self) -> int:
        inner = self.height - (self.content_pad * 2) - self.card_gap
        return max(inner // 2, self.card_min_height)


def layout_for(width: int, height: int) -> CarLayout:
    """Pick metrics that keep 64px+ targets at typical HU resolutions."""
    w = width if width > 0 else 1280
    h = height if height > 0 else 720
    compact = h <= 520 or w <= 900
    if compact:
        return CarLayout(
            width=w,
            height=h,
            rail_width=80,
            rail_button=64,
            rail_gap=4,
            content_pad=12,
            card_gap=10,
            card_radius=18,
            card_min_height=148,
            font_pt=16,
            title_pt=22,
            gdk_dpi_scale="1.15",
            gdk_scale="1",
            gtk_font="Sans 16",
        )
    return CarLayout(
        width=w,
        height=h,
        rail_width=96,
        rail_button=72,
        rail_gap=10,
        content_pad=20,
        card_gap=16,
        card_radius=24,
        card_min_height=200,
        font_pt=18,
        title_pt=26,
        gdk_dpi_scale="1.10" if h < 800 else "1.25",
        gdk_scale="1",
        gtk_font="Sans 18",
    )


def car_gtk_environment(width: int, height: int, dpi: int = 160) -> dict[str, str]:
    """Env vars so Adwaita apps on the car output stay finger-sized and dark."""
    layout = layout_for(width, height)
    dpi_scale = layout.gdk_dpi_scale
    if dpi >= 240:
        dpi_scale = "1.25"
    elif dpi >= 200 and height > 520:
        dpi_scale = "1.20"
    return {
        "GDK_BACKEND": "wayland",
        "GDK_SCALE": layout.gdk_scale,
        "GDK_DPI_SCALE": dpi_scale,
        "GTK_THEME": "Adwaita:dark",
        "GTK_FONT_NAME": layout.gtk_font,
        "ADW_DISABLE_PORTAL": "1",
        "ADW_DEBUG_HIGH_CONTRAST": "0",
        "LINUX_AUTO_CAR_WIDTH": str(width),
        "LINUX_AUTO_CAR_HEIGHT": str(height),
        "LINUX_AUTO_CAR_DPI": str(dpi),
    }


PHONE_TOUCH_MIN = 48
CAR_TOUCH_MIN = 64
PHONE_PORTRAIT = (412, 915)
CAR_WVGA = (800, 480)
CAR_720P = (1280, 720)
