"""Shared avatar colors used by board members and the frontend API."""

import random


AVATAR_BACKGROUND_COLORS = (
    "#FCA5A5", "#86EFAC", "#6EE7B7", "#047857", "#5EEAD4",
    "#0F766E", "#67E8F9", "#0E7490", "#7DD3FC", "#0369A1",
    "#93C5FD", "#1D4ED8", "#A5B4FC", "#4338CA", "#C4B5FD",
    "#7E22CE", "#D8B4FE", "#A21CAF", "#F0ABFC", "#BE185D",
)


def avatar_text_color(background_color):
    """Choose black or white text for strong contrast against a hex color."""
    color = background_color.lstrip("#")
    channels = [int(color[index:index + 2], 16) / 255 for index in (0, 2, 4)]
    linear = [
        channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4
        for channel in channels
    ]
    luminance = 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]
    return "#000000" if luminance > 0.179 else "#FFFFFF"


AVATAR_PALETTE = tuple(
    {
        "avatar_color": background,
        "avatar_text_color": avatar_text_color(background),
    }
    for background in AVATAR_BACKGROUND_COLORS
)

AVATAR_COLOR_CHOICES = tuple(
    (background, background) for background in AVATAR_BACKGROUND_COLORS
)


def random_avatar_color():
    return random.choice(AVATAR_BACKGROUND_COLORS)
