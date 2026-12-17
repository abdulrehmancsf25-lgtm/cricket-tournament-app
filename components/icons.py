"""Inline SVG icon set, rendered as base64 data-URI images.

Dash 4 no longer ships SVG html components, so every icon is a small
hand-drawn SVG string encoded into a data URI. Icons are images and cannot
inherit CSS colours, therefore the required colour is passed explicitly.
"""

import base64

from dash import html

# Shared palette (kept in sync with assets/style.css)
BLUE = "#1D6FF2"
NAVY = "#10294D"
WHITE = "#FFFFFF"
INK = "#51648A"
MUTED = "#BCCBE4"
INFO = "#20549F"
SUCCESS = "#0E6B3C"
DANGER = "#B42318"

# Stroke-based path data per icon, drawn on a 24x24 grid.
_PATHS = {
    "home": [
        "M3 10.2 12 3l9 7.2",
        "M5 9.3V20a1.5 1.5 0 0 0 1.5 1.5h11A1.5 1.5 0 0 0 19 20V9.3",
        "M9.5 21.5v-6.5h5v6.5",
    ],
    "trophy": [
        "M8 21h8",
        "M12 17v4",
        "M7 4h10v5a5 5 0 0 1-10 0V4Z",
        "M7 6H4v1a3 3 0 0 0 3 3",
        "M17 6h3v1a3 3 0 0 1-3 3",
    ],
    "repeat": [
        "M17 2l4 4-4 4",
        "M3 11v-1a4 4 0 0 1 4-4h14",
        "M7 22l-4-4 4-4",
        "M21 13v1a4 4 0 0 1-4 4H3",
    ],
    "map-pin": [
        "M20.5 10.5c0 6.2-8.5 12-8.5 12s-8.5-5.8-8.5-12a8.5 8.5 0 0 1 17 0Z",
        "M14.5 10.5a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0Z",
    ],
    "flag": [
        "M5 14.5s1-1 3.5-1 4.5 2 7 2 3.5-1 3.5-1V4.5s-1 1-3.5 1-4.5-2-7-2-3.5 1-3.5 1v10Z",
        "M5 22v-7.5",
    ],
    "user": [
        "M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2",
        "M15.5 7a3.5 3.5 0 1 1-7 0 3.5 3.5 0 0 1 7 0Z",
    ],
    "megaphone": [
        "M3 10.5 21 4v13L3 13.5v-3Z",
        "M11.6 16.4a3 3 0 1 1-5.7-1.6",
    ],
    "file-text": [
        "M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8l-6-6Z",
        "M14 2v6h6",
        "M16 13H8",
        "M16 17H8",
    ],
    "calendar": [
        "M4 7a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2Z",
        "M8 3v4",
        "M16 3v4",
        "M4 11h16",
    ],
    "shield": [
        "M12 22s8-3.6 8-10V5.5L12 2 4 5.5V12c0 6.4 8 10 8 10Z",
    ],
    "list": [
        "M8 6h13",
        "M8 12h13",
        "M8 18h13",
        "M3.5 6h.01",
        "M3.5 12h.01",
        "M3.5 18h.01",
    ],
    "clipboard": [
        "M9 4.5h6V6H9V4.5Z",
        "M9 5H7a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2h-2",
        "M9 12.5h6",
        "M9 16.5h6",
    ],
    "medal": [
        "M12 9.5a5.5 5.5 0 1 0 0 11 5.5 5.5 0 0 0 0-11Z",
        "M9.2 8.3 6.5 2h4L12 5.2 13.5 2h4l-2.7 6.3",
        "M12 12.8v2.7l2 1.2",
    ],
    "alert": [
        "M10.3 3.9 1.9 18a2 2 0 0 0 1.7 3h16.8a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z",
        "M12 9v4.5",
        "M12 17.2h.01",
    ],
    "users": [
        "M15.5 21v-2a4 4 0 0 0-4-4h-6a4 4 0 0 0-4 4v2",
        "M12.5 7a3.5 3.5 0 1 1-7 0 3.5 3.5 0 0 1 7 0Z",
        "M21.5 21v-2a4 4 0 0 0-3-3.87",
        "M16 3.6a3.5 3.5 0 0 1 0 6.8",
    ],
    "check": ["M20 6 9 17l-5-5"],
    "edit": [
        "M12 20h9",
        "M16.4 3.6a2.1 2.1 0 0 1 3 3L7.5 18.5 3.5 19.5l1-4L16.4 3.6Z",
    ],
    "refresh": [
        "M21 12a9 9 0 1 1-9-9c2.5 0 4.9 1 6.7 2.7L21 8",
        "M21 3v5h-5",
    ],
    "x": ["M18 6 6 18", "M6 6l12 12"],
    "info": [
        "M21.5 12a9.5 9.5 0 1 1-19 0 9.5 9.5 0 0 1 19 0Z",
        "M12 16.5V11",
        "M12 7.8h.01",
    ],
    "bell": [
        "M18 8.5a6 6 0 0 0-12 0c0 6.5-2.5 8.5-2.5 8.5h17S18 15 18 8.5",
        "M13.7 20.5a2 2 0 0 1-3.4 0",
    ],
    "sparkle": [
        "M12 2l2.4 7.2L22 12l-7.6 2.8L12 22l-2.4-7.2L2 12l7.6-2.8L12 2Z",
    ],
    "zap": [
        "M13 2 3 14h9l-1 8 10-12h-9l1-8Z",
    ],
    "database": [
        "M21 5c0 1.66-4.03 3-9 3S3 6.66 3 5s4.03-3 9-3 9 1.34 9 3Z",
        "M3 5v14c0 1.66 4.03 3 9 3s9-1.34 9-3V5",
        "M3 12c0 1.66 4.03 3 9 3s9-1.34 9-3",
    ],
    "save": [
        "M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2Z",
        "M17 21v-8H7v8",
        "M7 3v5h8",
    ],
    "bar-chart": [
        "M18 20V10",
        "M12 20V4",
        "M6 20v-6",
    ],
    "trending-up": [
        "M22 7 13.5 15.5 8.5 10.5 2 17",
        "M16 7h6v6",
    ],
    "target": [
        "M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20Z",
        "M12 18a6 6 0 1 0 0-12 6 6 0 0 0 0 12Z",
        "M12 14a2 2 0 1 0 0-4 2 2 0 0 0 0 4Z",
    ],
    "pie-chart": [
        "M21.2 15.9A10 10 0 1 1 8.1 2.8",
        "M22 12A10 10 0 0 0 12 2v10Z",
    ],
    "activity": [
        "M22 12h-4l-3 9L9 3l-3 9H2",
    ],
    "layers": [
        "M12 2 2 7l10 5 10-5-10-5Z",
        "M2 17l10 5 10-5",
        "M2 12l10 5 10-5",
    ],
    "sliders": [
        "M4 21v-7", "M4 10V3", "M12 21v-9", "M12 8V3",
        "M20 21v-5", "M20 12V3", "M1 14h6", "M9 8h6", "M17 16h6",
    ],
    "filter": [
        "M22 3H2l8 9.46V19l4 2v-8.54L22 3Z",
    ],
    "download": [
        "M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4",
        "M7 10l5 5 5-5",
        "M12 15V3",
    ],
    "eye": [
        "M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7-10-7-10-7Z",
        "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z",
    ],
    "eye-off": [
        "M9.9 4.2A9.1 9.1 0 0 1 12 4c6.4 0 10 8 10 8a18.5 18.5 0 0 1-2.2 3.2",
        "M6.6 6.6A18.5 18.5 0 0 0 2 12s3.6 8 10 8a9.7 9.7 0 0 0 4.4-1",
        "M2 2l20 20",
    ],
    "log-out": [
        "M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4",
        "M16 17l5-5-5-5",
        "M21 12H9",
    ],
    "lock": [
        "M5 11h14v10H5z",
        "M7 11V7a5 5 0 0 1 10 0v4",
    ],
    "chevron-down": [
        "M6 9l6 6 6-6",
    ],
    "clock": [
        "M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20Z",
        "M12 6v6l4 2",
    ],
    "search": [
        "M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16Z",
        "M21 21l-4.35-4.35",
    ],
    "plus": [
        "M12 5v14",
        "M5 12h14",
    ],
    "minus": [
        "M5 12h14",
    ],
    "play": [
        "M6 4l14 8-14 8V4Z",
    ],
}

# Cricket emblem - stumps, bails and ball (filled, static colours).
# Full version: white line art on the blue gradient app tile. Used as the
# brand mark, favicon and player-badge thumbnail.
_CRICKET_EMBLEM_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
    '<defs><linearGradient id="ctbg" x1="0" y1="0" x2="1" y2="1">'
    '<stop offset="0" stop-color="#123059"/>'
    '<stop offset="1" stop-color="#1D6FF2"/>'
    "</linearGradient></defs>"
    '<rect x="2" y="2" width="60" height="60" rx="16" fill="url(#ctbg)"/>'
    # bails resting on the stumps
    '<rect x="22" y="14" width="8" height="3" rx="1.5" fill="#FFFFFF"/>'
    '<rect x="31.5" y="14" width="8" height="3" rx="1.5" fill="#FFFFFF"/>'
    # the three stumps
    '<rect x="20" y="18.5" width="4" height="31.5" rx="2" fill="#FFFFFF"/>'
    '<rect x="28.5" y="18.5" width="4" height="31.5" rx="2" fill="#FFFFFF"/>'
    '<rect x="37" y="18.5" width="4" height="31.5" rx="2" fill="#FFFFFF"/>'
    # crease line
    '<path d="M12 50h45" stroke="#FFFFFF" stroke-opacity="0.45" '
    'stroke-width="2.5" stroke-linecap="round" fill="none"/>'
    # the ball with seam and stitching
    '<circle cx="48.5" cy="42" r="7.5" fill="#E03A34"/>'
    '<path d="M45.2 37.2c2.7 3 2.7 6.6 0 9.6" stroke="#FFE3DF" '
    'stroke-width="1.3" fill="none" stroke-linecap="round"/>'
    '<path d="M47.4 39.4l1.7.8M47.4 44.8l1.7-.8" stroke="#FFE3DF" '
    'stroke-width="1" fill="none" stroke-linecap="round"/>'
    "</svg>"
)

# Plain version (transparent background) for dark surfaces such as the
# navy player-badge circle on the players page.
_CRICKET_EMBLEM_PLAIN_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
    '<rect x="22" y="14" width="8" height="3" rx="1.5" fill="#FFFFFF"/>'
    '<rect x="31.5" y="14" width="8" height="3" rx="1.5" fill="#FFFFFF"/>'
    '<rect x="20" y="18.5" width="4" height="31.5" rx="2" fill="#FFFFFF"/>'
    '<rect x="28.5" y="18.5" width="4" height="31.5" rx="2" fill="#FFFFFF"/>'
    '<rect x="37" y="18.5" width="4" height="31.5" rx="2" fill="#FFFFFF"/>'
    '<path d="M12 50h45" stroke="#FFFFFF" stroke-opacity="0.5" '
    'stroke-width="2.5" stroke-linecap="round" fill="none"/>'
    '<circle cx="48.5" cy="42" r="7.5" fill="#E03A34"/>'
    '<path d="M45.2 37.2c2.7 3 2.7 6.6 0 9.6" stroke="#FFE3DF" '
    'stroke-width="1.3" fill="none" stroke-linecap="round"/>'
    '<path d="M47.4 39.4l1.7.8M47.4 44.8l1.7-.8" stroke="#FFE3DF" '
    'stroke-width="1" fill="none" stroke-linecap="round"/>'
    "</svg>"
)


def _data_uri(svg):
    """Encode an SVG string into a base64 data URI."""
    return "data:image/svg+xml;base64," + base64.b64encode(
        svg.encode("utf-8")
    ).decode("ascii")


def _stroke_svg(paths, color, stroke_width):
    body = "".join('<path d="{}"/>'.format(d) for d in paths)
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        'fill="none" stroke="{color}" stroke-width="{sw}" '
        'stroke-linecap="round" stroke-linejoin="round">{body}</svg>'
    ).format(color=color, sw=stroke_width, body=body)


def icon(name, size=18, color=BLUE, stroke_width=1.8):
    """Return an icon as an html.Img data-URI image."""
    if name == "cricket":
        return brand_mark(size)
    if name not in _PATHS:
        raise ValueError("Unknown icon: {}".format(name))
    return html.Img(
        src=_data_uri(_stroke_svg(_PATHS[name], color, stroke_width)),
        width=size,
        height=size,
        className="svg-icon",
        style={"width": "{}px".format(size), "height": "{}px".format(size)},
    )


def brand_mark(size=38, plain=False):
    """Cricket emblem brand mark (stumps, bails and ball).

    ``plain=True`` renders the line art without the gradient tile, for
    use on dark surfaces (e.g. the player badge circle).
    """
    svg = _CRICKET_EMBLEM_PLAIN_SVG if plain else _CRICKET_EMBLEM_SVG
    return html.Img(
        src=_data_uri(svg),
        width=size,
        height=size,
        className="svg-icon",
        style={"width": "{}px".format(size), "height": "{}px".format(size)},
    )
