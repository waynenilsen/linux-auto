# SPDX-License-Identifier: MIT
"""Bundled glanceable SVGs so rail/media icons render without a full icon theme."""

from __future__ import annotations

from pathlib import Path

ICON_DIR = Path(__file__).resolve().parent / "icons"

RAIL_ICONS = {
    "home": "home",
    "maps": "maps",
    "phone": "phone",
    "messages": "messages",
    "media": "media",
    "launcher": "apps",
}


def icon_path(name: str) -> Path:
    return ICON_DIR / f"{name}.svg"


def load_image(Gtk, name: str, px: int = 28):
    png = ICON_DIR / f"{name}.png"
    if png.is_file() and hasattr(Gtk, "Picture"):
        pic = Gtk.Picture.new_for_filename(str(png))
        pic.set_size_request(px, px)
        pic.set_can_shrink(False)
        if hasattr(pic, "set_content_fit"):
            pic.set_content_fit(Gtk.ContentFit.CONTAIN)
        pic.set_halign(Gtk.Align.CENTER)
        pic.set_valign(Gtk.Align.CENTER)
        return pic
    img = Gtk.Image()
    if png.is_file():
        from gi.repository import GdkPixbuf  # type: ignore

        pix = GdkPixbuf.Pixbuf.new_from_file_at_size(str(png), px, px)
        img.set_from_pixbuf(pix)
    else:
        img.set_from_icon_name(name)
        img.set_pixel_size(px)
    img.set_size_request(px, px)
    img.set_halign(Gtk.Align.CENTER)
    img.set_valign(Gtk.Align.CENTER)
    return img
