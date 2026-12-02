"""Draws a template's look in Manim from `video_settings.drawing()`: the backdrop (fill, texture, grid), the border,
text and maths in the template's font and sizes, the Faraday mark (top right) and a still subtitle line. One drawing for both uses, so a preview
never shows something a video does not get:
  - the scene harness puts the backdrop and border behind every clip of a video (z-index -100 / 400);
  - generate_preview.py renders previews of every option, and of the user's own values.
"""

from __future__ import annotations

import math
import random
import shutil
import tempfile
from pathlib import Path
from typing import ClassVar

import manim as M
import numpy as np

FONT_DIRECTORY = Path.home() / ".cache" / "text-2-shorts" / "fonts"  # fetched by `generate_preview.py fonts`
LOGO = Path(__file__).with_name("faraday-logo.svg")  # mark + wordmark as vector paths (copied with this file)
BACKDROP_Z, BORDER_Z, SUBTITLE_Z = -100, 400, 500


def register_fonts() -> None:
    """Make the templates' fonts visible to Pango in this process only (nothing is installed system-wide)."""
    import manimpango

    for font_file in sorted(FONT_DIRECTORY.glob("*.[ot]tf")):
        manimpango.register_font(str(font_file))


def colour(hex_colour: str) -> M.ManimColor:
    return M.ManimColor(hex_colour)


# ── backdrop: fill, texture, grid ─────────────────────────────────────────────────────────────────────────────
def backdrop(look: dict) -> list[M.Mobject]:
    width, height = M.config.frame_width, M.config.frame_height
    background, parts = look["background"], []
    if background["fill"] == "linear":
        gradient = M.Rectangle(width=width + 0.2, height=height + 0.2).set_stroke(width=0)
        gradient.set_fill(color=[colour(background["base"]), colour(background["shade"])], opacity=1)
        gradient.set_sheen_direction(M.DOWN)  # base at the top, shade at the bottom
        parts.append(gradient)
    elif background["fill"] == "radial":
        glow, rings = M.VGroup(), 14
        for ring in range(rings):
            radius = math.hypot(width, height) / 2 * (1 - ring / rings) * 0.9
            glow.add(
                M.Ellipse(width=2 * radius * 1.15, height=2 * radius * 0.8)
                .set_stroke(width=0)
                .set_fill(colour(background["glow"]), opacity=0.09)
            )
        parts.append(glow)
    if background["texture"]:
        parts.append(texture(look, width, height))
    if background["grid"]:
        parts.append(grid(look, width, height))
    if (mark := brand(look)) is not None:
        parts.append(mark)
    for index, part in enumerate(parts):
        part.set_z_index(BACKDROP_Z + index)
    return parts


def brand(look: dict) -> M.SVGMobject | None:
    """The Faraday mark and wordmark in the top-right corner, as vectors, in the template's text colour."""
    spec = look.get("brand")
    if not spec or not LOGO.exists():
        return None
    # Manim writes a cleaned copy beside the SVG it reads, and the template folder is read-only in the render jail
    copy = Path(tempfile.mkdtemp()) / LOGO.name
    shutil.copyfile(LOGO, copy)
    mark = M.SVGMobject(str(copy), height=spec["height"])
    mark.set_fill(colour(spec["color"]), opacity=spec["opacity"]).set_stroke(width=0)
    inset = look["inset"]
    return mark.move_to(
        [M.config.frame_width / 2 - inset - mark.width / 2, M.config.frame_height / 2 - inset - mark.height / 2, 0]
    )


def background_colour(look: dict) -> str:
    """The camera colour under the backdrop: the base, or the shade under a gradient or glow."""
    return look["background"]["base"] if look["background"]["fill"] == "solid" else look["background"]["shade"]


def texture(look: dict, width: float, height: float) -> M.VGroup:
    dark = look["mode"] == "dark"  # chalk dust on dark, paper grain on light
    rng = random.Random(11 if dark else 5)
    dust = colour("#ffffff" if dark else "#5a4a30")
    count, radii, opacity = (700, (0.004, 0.018), 0.07) if dark else (900, (0.003, 0.010), 0.05)
    return M.VGroup(
        *[
            M.Dot(
                [rng.uniform(-width / 2, width / 2), rng.uniform(-height / 2, height / 2), 0],
                radius=rng.uniform(*radii),
                color=dust,
                fill_opacity=opacity * rng.uniform(0.3, 1.0),
            )
            for _ in range(count)
        ]
    )


def grid(look: dict, width: float, height: float) -> M.Mobject:
    spec = look["grid"]
    line_colour, opacity = colour(spec["color"]), spec["opacity"]
    half_width, half_height, stroke = width / 2, height / 2, spec.get("stroke_width", 1.0)
    diagonal = math.hypot(width, height)

    def lines(step, stroke_width, line_opacity, vertical=True):
        group = M.VGroup()
        if vertical:
            for i in range(-int(half_width // step) - 1, int(half_width // step) + 2):
                group.add(M.Line([i * step, -half_height, 0], [i * step, half_height, 0]))
        for j in range(-int(half_height // step) - 1, int(half_height // step) + 2):
            group.add(M.Line([-half_width, j * step, 0], [half_width, j * step, 0]))
        return group.set_stroke(line_colour, stroke_width, line_opacity)

    kind = spec["kind"]
    if kind == "square":
        return lines(spec["spacing"], stroke, opacity)
    if kind == "graph_paper":
        return M.VGroup(
            lines(spec["minor"], spec["minor_stroke"], opacity * spec["minor_opacity_ratio"]),
            lines(spec["major"], spec["major_stroke"], opacity),
        )
    if kind == "ruled":
        margin = M.Line(
            [-half_width + spec["margin_line_x"], -half_height, 0],
            [-half_width + spec["margin_line_x"], half_height, 0],
        )
        margin.set_stroke(colour(look["roles"]["accent"]), stroke * 1.5, min(1.0, opacity * 1.6))
        return M.VGroup(lines(spec["spacing"], stroke, opacity, vertical=False), margin)
    if kind == "dots":
        step = spec["spacing"]
        return M.VGroup(
            *[
                M.Dot(
                    [i * step, j * step, 0],
                    radius=spec["dot_radius"],
                    color=line_colour,
                    fill_opacity=min(1, opacity * 2),
                )
                for i in range(-int(half_width // step), int(half_width // step) + 1)
                for j in range(-int(half_height // step), int(half_height // step) + 1)
            ]
        )
    if kind == "number_plane":
        x, y = math.ceil(half_width), math.ceil(half_height)
        plane = M.NumberPlane(
            x_range=[-x, x, spec["spacing"]],
            y_range=[-y, y, spec["spacing"]],
            x_length=2 * x,
            y_length=2 * y,
            faded_line_ratio=spec.get("faded_line_ratio", 1),
        )
        plane.background_lines.set_stroke(line_colour, stroke, opacity)
        plane.faded_lines.set_stroke(line_colour, stroke * 0.5, opacity * 0.5)
        M.VGroup(plane.x_axis, plane.y_axis).set_stroke(
            line_colour, spec["axis_stroke"], min(1, opacity * spec["axis_opacity_ratio"])
        )
        return plane
    if kind == "isometric":
        group, step = M.VGroup(), spec["spacing"]
        for angle in (0, 60, 120):
            radians = math.radians(angle)
            direction = np.array([math.cos(radians), math.sin(radians), 0])
            normal = np.array([-math.sin(radians), math.cos(radians), 0])
            for k in range(-int(diagonal / 2 / step) - 1, int(diagonal / 2 / step) + 2):
                offset = normal * k * step
                group.add(M.Line(offset - direction * diagonal / 2, offset + direction * diagonal / 2))
        return group.set_stroke(line_colour, stroke, opacity)
    if kind == "polar":
        group, ring_spacing = M.VGroup(), spec["ring_spacing"]
        for k in range(1, int(diagonal / 2 / ring_spacing) + 2):
            group.add(M.Circle(radius=k * ring_spacing))
        for k in range(spec["spokes"]):
            angle = 2 * math.pi * k / spec["spokes"]
            group.add(M.Line(M.ORIGIN, [diagonal / 2 * math.cos(angle), diagonal / 2 * math.sin(angle), 0]))
        return group.set_stroke(line_colour, stroke, opacity)
    raise ValueError(f"unknown grid kind {kind}")


# ── border ────────────────────────────────────────────────────────────────────────────────────────────────────
def border(look: dict) -> M.Mobject | None:
    spec = look["border"]
    if spec["kind"] == "none":
        return None
    width, height = M.config.frame_width, M.config.frame_height
    line_colour = colour(spec["color"])

    def frame_rectangle(margin, radius=0.0):
        size = {"width": width - 2 * margin, "height": height - 2 * margin}
        shape = M.RoundedRectangle(corner_radius=radius, **size) if radius else M.Rectangle(**size)
        return shape.set_stroke(line_colour, spec.get("width", 2)).set_fill(opacity=0)

    kind = spec["kind"]
    if kind == "rect":
        drawn = frame_rectangle(spec["margin"], spec.get("corner_radius", 0))
    elif kind == "double":
        drawn = M.VGroup(frame_rectangle(spec["margin"]), frame_rectangle(spec["margin"] + spec["gap"]))
    elif kind == "dashed":
        drawn = M.DashedVMobject(frame_rectangle(spec["margin"]), num_dashes=spec["dashes"]).set_stroke(
            line_colour, spec["width"]
        )
    elif kind == "corners":
        margin, length = spec["margin"], spec["length"]
        drawn = M.VGroup()
        for sx in (-1, 1):
            for sy in (-1, 1):
                corner = np.array([sx * (width / 2 - margin), sy * (height / 2 - margin), 0])
                drawn.add(M.Line(corner, corner - [sx * length, 0, 0]), M.Line(corner, corner - [0, sy * length, 0]))
        drawn.set_stroke(line_colour, spec["width"])
    elif kind == "bars":
        drawn = M.VGroup(
            *[
                M.Rectangle(width=width + 0.2, height=spec["height"])
                .set_stroke(width=0)
                .set_fill(line_colour, spec["opacity"])
                .move_to([0, sy * (height / 2 - spec["height"] / 2), 0])
                for sy in (-1, 1)
            ]
        )
    else:
        raise ValueError(f"unknown border kind {kind}")
    return drawn.set_z_index(BORDER_Z)


# ── text and maths in the template's font and sizes ──────────────────────────────────────────────────────────
# Pango hints glyph positions to whole pixels at the size it typesets, so small Text gets uneven letter spacing
# ("Sq uare"). Typesetting TYPESET times larger and scaling down keeps the spacing even at every output size.
TYPESET = 4


def typeset(words: str, font_size: float, **options) -> M.Text:
    return M.Text(words, font_size=font_size * TYPESET, **options).scale(1 / TYPESET)


def text(look: dict, words: str, style: str = "body", role: str = "text") -> M.Text:
    weight = look["title_weight"] if style in ("title", "heading") else look["body_weight"]
    return typeset(
        words,
        look["sizes"][style],
        font=look["font"],
        color=colour(look["roles"][role]),
        weight=weight,
        line_spacing=look["line_spacing"],
    )


def maths(look: dict, *tex: str, role: str = "text") -> M.MathTex:
    template = M.TexTemplate()
    template.add_to_preamble(look["math_preamble"])
    return M.MathTex(*tex, font_size=look["sizes"]["math"], color=colour(look["roles"][role]), tex_template=template)


def safe_area(look: dict) -> tuple[float, float, float, float]:
    """x_min, x_max, y_min, y_max where content may go (inside the inset, above burned-in subtitles). Since the
    layout standard, the template's own `layout.safe` (video_settings.layout) decides; looks without it compute it."""
    if "layout" in look:
        safe = look["layout"]["safe"]
        return safe["x_min"], safe["x_max"], safe["y_min"], safe["y_max"]
    half_width, half_height, inset = M.config.frame_width / 2, M.config.frame_height / 2, look["inset"]
    bottom = -half_height + inset
    subtitles = look["subtitles"]
    if subtitles["on"] and subtitles["position"]["anchor"] == "bottom":
        bottom = max(bottom, -half_height + subtitles["position"]["reserve"] * 2 * half_height)
    top = half_height - inset
    if "brand" in look:  # below the Faraday mark's band
        top -= look["brand"]["height"] + look["brand"]["gap"]
    if subtitles["on"] and subtitles["position"]["anchor"] == "top":
        top = min(top, half_height - subtitles["position"]["reserve"] * 2 * half_height)
    return -half_width + inset, half_width - inset, bottom, top


# ── a still subtitle line (burned-in subtitles are drawn by previews only, for now) ───────────────────────────
def subtitle(look: dict, words: list[str], current: int) -> M.VGroup:
    spec = look["subtitles"]
    style, position, highlight = spec["style"], spec["position"], spec["highlight"]["mode"]
    shown = [word.upper() for word in words] if style["uppercase"] else list(words)
    lines, line = [], []
    for index, word in enumerate(shown):  # fill lines up to max_chars_per_line, at most max_lines
        if line and len(" ".join(shown[i] for i in line + [index])) > style["max_chars_per_line"]:
            lines.append(line)
            line = []
        line.append(index)
    lines = (lines + [line])[-style["max_lines"] :]
    base, accent = colour(spec["text_color"]), colour(spec["highlight_color"])
    pieces, rows = {}, M.VGroup()
    for row in lines:  # one Text per line keeps a single baseline; its glyphs are split back into words
        line_text = typeset(
            " ".join(shown[i] for i in row),
            style["font_size"],
            font=look["font"],
            weight=style["weight"],
            color=base,
        )
        glyphs, start = line_text.submobjects, 0
        letters = [len(shown[i]) for i in row]
        gap = 1 if len(glyphs) == sum(letters) + len(row) - 1 else 0  # Manim counts spaces as (empty) glyphs
        if len(glyphs) == sum(letters) + gap * (len(row) - 1):
            for i, count in zip(row, letters):
                pieces[i] = M.VGroup(*glyphs[start : start + count])
                start += count + gap
            rows.add(line_text)
        else:  # ligatures changed the glyph count: lay the words out one by one
            words_row = M.VGroup(
                *[
                    typeset(shown[i], style["font_size"], font=look["font"], weight=style["weight"], color=base)
                    for i in row
                ]
            )
            pieces.update(zip(row, words_row))
            rows.add(words_row.arrange(M.RIGHT, buff=style["font_size"] / 48 * 0.2, aligned_edge=M.DOWN))
    rows.arrange(M.DOWN, buff=style["font_size"] / 48 * 0.25)
    for index, piece in pieces.items():
        state = "current" if index == current else ("past" if index < current else "future")
        if highlight == "karaoke" and state != "future" or highlight == "current_color" and state == "current":
            piece.set_color(accent)
        elif highlight == "reveal" and state == "future":
            piece.set_opacity(0)
        elif highlight == "dim_past" and state == "past":
            piece.set_opacity(spec["highlight"].get("dim_opacity", 0.45))
    if style.get("outline"):
        outline = style["outline"]["color"]
        if outline == "auto":
            outline = "#000000" if luminance(spec["text_color"]) > 0.4 else "#FFFFFF"
        rows.set_stroke(colour(outline), style["outline"]["width"], background=True)
    width, height = M.config.frame_width, M.config.frame_height
    if rows.width > position["width_fraction"] * width:
        rows.scale_to_fit_width(position["width_fraction"] * width)
    group = M.VGroup()
    if style.get("box"):
        padding = style["padding"]
        box = M.RoundedRectangle(
            width=rows.width + 2 * padding, height=rows.height + 1.4 * padding, corner_radius=style["corner_radius"]
        ).move_to(rows)
        group.add(box.set_stroke(width=0).set_fill(colour(style["box"]["color"]), style["box"]["opacity"]))
    if current in pieces and highlight in ("underline", "box"):
        target = pieces[current]
        if highlight == "underline":
            thickness = style["font_size"] / 48 * 0.06
            marker = M.Rectangle(width=target.width, height=thickness).next_to(target, M.DOWN, buff=thickness * 1.5)
            marker.set_stroke(width=0).set_fill(accent, 1)
        else:
            marker = M.Rectangle(width=target.width + 0.12, height=target.height + 0.12).move_to(target)
            marker.set_stroke(width=0).set_fill(accent, spec["highlight"].get("box_opacity", 0.35))
        group.add(marker)
    group.add(rows)
    edge = max(position["edge_offset"], look["border"].get("inset", 0) + 0.05)
    x = {"center": 0, "left": -width / 2 + 0.4 + group.width / 2, "right": width / 2 - 0.4 - group.width / 2}[
        position["x_align"]
    ]
    y = (
        (-height / 2 + edge + group.height / 2)
        if position["anchor"] == "bottom"
        else (height / 2 - edge - group.height / 2)
    )
    return group.move_to([x, y, 0]).set_z_index(SUBTITLE_Z)


# ── layout helpers: scene code places things by zone (the scene harness exposes these as self.zone, self.place …) ──
# Zones, sizes and spacing come from look["layout"] (video_settings.layout), so a helper never hard-codes a position.
def zone(look: dict, name: str) -> list[float]:
    """The zone's box [x0, y0, x1, y1] in Manim units."""
    zones = look["layout"]["zones"]
    if name not in zones:
        raise KeyError(f"unknown zone {name!r}; zones: {', '.join(zones)}")
    return zones[name]


def fit(mobject: M.Mobject, box: list[float], buff: float = 0.0) -> M.Mobject:
    """Shrink the mobject (never grow it) to fit the box, then nudge it fully inside."""
    x0, y0, x1, y1 = box
    width, height = x1 - x0 - 2 * buff, y1 - y0 - 2 * buff
    if mobject.width > width:
        mobject.scale_to_fit_width(width)
    if mobject.height > height:
        mobject.scale_to_fit_height(height)
    dx = max(0, x0 + buff - mobject.get_left()[0]) - max(0, mobject.get_right()[0] - (x1 - buff))
    dy = max(0, y0 + buff - mobject.get_bottom()[1]) - max(0, mobject.get_top()[1] - (y1 - buff))
    return mobject.shift([dx, dy, 0])


ALIGN = {"center": (0, 0), "top": (0, 1), "bottom": (0, -1), "left": (-1, 0), "right": (1, 0)}


def place(look: dict, mobject: M.Mobject, name: str, align: str = "center") -> M.Mobject:
    """Fit the mobject into the zone, then put it at the zone's centre or against one of its edges."""
    box = zone(look, name)
    fit(mobject, box)
    ax, ay = ALIGN[align]
    x = (box[0] + box[2]) / 2 + ax * ((box[2] - box[0]) - mobject.width) / 2
    y = (box[1] + box[3]) / 2 + ay * ((box[3] - box[1]) - mobject.height) / 2
    return mobject.move_to([x, y, 0])


def title(look: dict, words: str) -> M.Text:
    """The scene's one title, in the TITLE zone (below the Faraday mark)."""
    return place(look, text(look, words, "title"), "TITLE")


def caption(look: dict, words: str, role: str = "secondary") -> M.Text:
    """A one-line caption in the CAPTION zone (above burned-in subtitles)."""
    return place(look, text(look, words, "caption", role), "CAPTION")


def label(look: dict, target: M.Mobject, words: str, side=M.DOWN, role: str = "text") -> M.Text:
    """A label next to target, in the label size, at the normal gap."""
    return text(look, words, "label", role).next_to(target, side, buff=look["layout"]["space"]["gap"]["small"])


def node(look: dict, words: str, role: str = "outline") -> M.VGroup:
    """A rounded box around a label: one step of a flow."""
    space, words_mob = look["layout"]["space"], text(look, words, "label")
    box = M.RoundedRectangle(
        width=words_mob.width + 2 * space["gap"]["small"], height=words_mob.height + 2 * space["gap"]["small"], corner_radius=0.12
    ).set_stroke(colour(look["roles"][role]), space["stroke"]["thin"])
    return M.VGroup(box.move_to(words_mob), words_mob)


def flow(look: dict, steps: list[str], name: str = "MAIN", direction: str = "right", role: str = "outline") -> M.VGroup:
    """Steps as nodes in reading order, equal gaps, joined by arrows; wraps to a second row (FLOW pattern limits).
    The result has .nodes and .arrows for animating them one by one."""
    pattern, space = look["layout"]["patterns"]["FLOW"], look["layout"]["space"]
    per_row = pattern["nodes_per_row"]
    if len(steps) > per_row * pattern["rows"]:
        raise ValueError(f"a flow holds at most {per_row * pattern['rows']} steps; split it across clips")
    nodes = [node(look, step, role) for step in steps]
    if direction == "down":
        group = M.VGroup(*nodes).arrange(M.DOWN, buff=space["gap"]["medium"])
    else:
        rows = [M.VGroup(*nodes[i : i + per_row]).arrange(M.RIGHT, buff=space["gap"]["medium"]) for i in range(0, len(nodes), per_row)]
        group = M.VGroup(*rows).arrange(M.DOWN, buff=space["gap"]["medium"], aligned_edge=M.LEFT)
    place(look, group, name)
    same_row = lambda first, second: direction == "right" and abs(first.get_y() - second.get_y()) < 1e-3
    arrows = M.VGroup(*[
        M.Arrow(first.get_right() if same_row(first, second) else first.get_bottom(),
                second.get_left() if same_row(first, second) else second.get_top(),
                buff=space["gap"]["tiny"], stroke_width=space["stroke"]["thin"], color=colour(look["roles"][role]))
        for first, second in zip(nodes, nodes[1:])
    ])  # fmt: skip
    result = M.VGroup(group, arrows)
    result.nodes, result.arrows = nodes, list(arrows)
    return result


def axes(look: dict, name: str = "MAIN_NARROW", x_range=(0, 10, 1), y_range=(0, 1, 0.5), x_label: str = "",
         y_label: str = "", numbers: bool = False) -> tuple[M.Axes, M.VGroup]:  # fmt: skip
    """Axes sized to the zone, in the outline colour, with labels in the label size. Returns (axes, labels)."""
    box, space = zone(look, name), look["layout"]["space"]
    label_room = look["sizes"]["label"] * 0.0135 + space["gap"]["small"]
    axes_mob = M.Axes(
        x_range=list(x_range), y_range=list(y_range),
        x_length=box[2] - box[0] - 2 * label_room, y_length=box[3] - box[1] - 2 * label_room, tips=False,
        axis_config={"color": colour(look["roles"]["outline"]), "stroke_width": space["stroke"]["thin"],
                     "include_numbers": numbers, "font_size": look["sizes"]["label"]},
    ).move_to([(box[0] + box[2]) / 2, (box[1] + box[3]) / 2, 0])  # fmt: skip
    labels = M.VGroup()
    if x_label:
        labels.add(label(look, axes_mob.x_axis, x_label, M.DOWN))
    if y_label:
        labels.add(label(look, axes_mob.y_axis, y_label, M.LEFT).rotate(M.PI / 2))
    fit(M.VGroup(axes_mob, labels), box)
    return axes_mob, labels


def derivation(look: dict, lines: list[str], name: str = "SIDE") -> M.VGroup:
    """Up to the DERIVATION pattern's number of lines, one under the other, aligned on their first '='."""
    most = look["layout"]["patterns"]["DERIVATION"]["lines"]
    if len(lines) > most:
        raise ValueError(f"at most {most} lines of a derivation on screen; fade or move older lines first")
    rows = [maths(look, *(line.split("=", 1)[0], "=", line.split("=", 1)[1]) if "=" in line else (line,)) for line in lines]
    group = M.VGroup(*rows).arrange(M.DOWN, buff=look["layout"]["space"]["gap"]["small"], aligned_edge=M.LEFT)
    anchors = [row[1].get_x() for row in rows if len(row) == 3]
    for row in rows:  # every '=' under the first one
        if len(row) == 3 and anchors:
            row.shift([anchors[0] - row[1].get_x(), 0, 0])
    return place(look, group, name)


def bridge(look: dict, covered: str, upcoming: str) -> M.VGroup:
    """The card that opens a scene: what was just explored → what comes now (BRIDGE pattern)."""
    space = look["layout"]["space"]
    done = node(look, covered, "dim")
    now = node(look, upcoming, "focus")
    row = M.VGroup(done, now).arrange(M.RIGHT, buff=2 * space["gap"]["medium"])
    arrow = M.Arrow(done.get_right(), now.get_left(), buff=space["gap"]["tiny"], color=colour(look["roles"]["secondary"]))
    return place(look, M.VGroup(row, arrow), "MAIN")


def luminance(hex_colour: str) -> float:
    channels = [int(hex_colour.lstrip("#")[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


# ── the preview: every part of the look in one frame ─────────────────────────────────────────────────────────
CAPTION = "The area under x squared, from zero to a, is a cubed over three."


def swatch(look: dict, floor: float | None = None) -> list[M.Mobject]:
    """One frame of a lesson, as a video shows it, in three columns under a title: a parabola with its strips, area,
    labelled axes and a callout; a zoom on one strip (Δx by f(x)) and how the sum closes in on the area as the strips
    thin; the integral worked in numbered steps with the result boxed. Every colour, font and size is the look's.
    `floor`: the lowest y content may reach (above the subtitle line when it is shown)."""
    x_min, x_max, y_min, y_max = safe_area(look)
    y_min = y_min if floor is None else max(y_min, floor)
    roles = look["roles"]
    tint = lambda role: colour(roles[role])
    small = lambda tex, role="secondary", size=0.62: maths(look, tex, role=role).scale(size)

    title = text(look, "The Area Under a Parabola", "title")
    subtitle_line = text(look, "Cut it into strips, add them up, let the strips get thin.", "label", "secondary")
    heading = M.VGroup(title, subtitle_line).arrange(M.DOWN, aligned_edge=M.LEFT, buff=0.12)
    heading.move_to([x_min + heading.width / 2, y_max - heading.height / 2, 0])
    top = heading.get_bottom()[1] - 0.35

    # column 1: the graph
    axes = M.Axes(x_range=[0, 3.2, 1], y_range=[0, 10, 2], x_length=5.8, y_length=4.2, tips=True,
                  axis_config={"color": tint("outline"), "stroke_width": 2, "tip_length": 0.18})  # fmt: skip
    ticks = M.VGroup(
        *[small(str(n)).next_to(axes.c2p(n, 0), M.DOWN, buff=0.12) for n in (1, 2)],
        *[small(str(n)).next_to(axes.c2p(0, n), M.LEFT, buff=0.12) for n in (2, 4, 6, 8)],
        small("x").next_to(axes.x_axis.get_end(), M.DOWN, buff=0.12),
        small("y").next_to(axes.y_axis.get_end(), M.LEFT, buff=0.12),
    )
    curve = axes.plot(lambda x: x**2, x_range=[0, 3.1], color=tint("focus"), stroke_width=5)
    strips = axes.get_riemann_rectangles(curve, x_range=[0, 2.5], dx=0.25, input_sample_type="right",
                                         color=tint("given"), fill_opacity=0.25, stroke_width=1,
                                         stroke_color=tint("given"))  # fmt: skip
    chosen = strips[7]  # the strip the zoom shows
    chosen.set_fill(tint("accent"), opacity=0.55).set_stroke(tint("accent"), 2)
    point = M.Dot(axes.c2p(2.5, 6.25), radius=0.08, color=tint("focus"))
    guide = M.DashedLine(axes.c2p(2.5, 0), axes.c2p(2.5, 6.25), color=tint("secondary"), stroke_width=2)
    a_mark = small("a", "focus", 0.7).next_to(axes.c2p(2.5, 0), M.DOWN, buff=0.12)  # a is an x-value: on the axis
    f_label = small("f(x) = x^2", "focus", 0.8).next_to(axes.c2p(3.1, 9.6), M.LEFT, buff=0.25)
    callout = text(look, "area so far", "label", "accent").move_to(axes.c2p(0.85, 6.4))
    pointer = M.Arrow(callout.get_bottom(), axes.c2p(1.5, 1.0), buff=0.1, color=tint("accent"), stroke_width=3,
                      max_tip_length_to_length_ratio=0.12)  # fmt: skip
    graph = M.VGroup(axes, ticks, strips, curve, guide, point, a_mark, f_label, callout, pointer)

    # column 2: one strip up close, and the sums closing in
    strip = M.Rectangle(width=1.1, height=2.0).set_stroke(tint("accent"), 3).set_fill(tint("accent"), 0.3)
    left, bottom = strip.get_corner(M.DL)[:2]  # the zoom maps x 1.75..2 across the strip, y 0..f(2) = 4 up it
    top_edge = M.ParametricFunction(
        lambda x: [left + (x - 1.75) / 0.25 * strip.width, bottom + x**2 / 4 * strip.height, 0], t_range=[1.75, 2.0]
    ).set_stroke(tint("focus"), 4)  # x² itself: enters at f(1.75)/f(2) ≈ 77 %, meets the top-right corner
    width_brace = M.Brace(strip, M.DOWN, buff=0.08, color=tint("secondary"))
    height_brace = M.Brace(strip, M.LEFT, buff=0.08, color=tint("secondary"))
    zoom = M.VGroup(
        strip, top_edge, width_brace, height_brace,
        small(r"\Delta x").next_to(width_brace, M.DOWN, buff=0.08),
        small("f(x)").next_to(height_brace, M.LEFT, buff=0.08),
    )  # fmt: skip
    product = small(r"\text{strip} \approx f(x)\,\Delta x", "text", 0.7).next_to(zoom, M.DOWN, buff=0.25)
    rows = [("n", r"\text{sum}"), ("5", "6.88"), ("10", "6.02"), (r"\infty", "5.21")]
    table = M.VGroup(
        *[
            small(cell, "derived" if r == 3 else ("secondary" if r == 0 else "text"), 0.66)
            for r, row in enumerate(rows)
            for cell in row
        ]
    ).arrange_in_grid(rows=len(rows), cols=2, buff=(0.7, 0.16), col_alignments="rr")
    rule = M.Line(table[0].get_left() + [-0.1, -0.2, 0], table[1].get_right() + [0.1, -0.2, 0])
    rule.set_stroke(tint("outline"), 1.5)
    caption = text(look, "a = 2.5, right ends", "caption", "secondary").next_to(table, M.DOWN, buff=0.18)
    inset = M.VGroup(M.VGroup(zoom, product), M.VGroup(table, rule, caption)).arrange(M.DOWN, buff=0.45)
    frame = M.SurroundingRectangle(inset, buff=0.25, corner_radius=0.1, color=tint("outline"), stroke_width=1.5)
    frame.set_fill(tint("surface"), 0.04)
    middle = M.VGroup(frame, inset)

    # column 3: the working, step by step
    steps = M.VGroup()
    for number, tex, role in ((1, r"\int_0^a x^2\,dx", "given"), (2, r"= \left[\frac{x^3}{3}\right]_0^a", "text"),
                              (3, r"= \frac{a^3}{3}", "derived")):  # fmt: skip
        badge = M.VGroup(M.Circle(radius=0.2).set_stroke(tint("secondary"), 2), small(str(number), "secondary", 0.6))
        steps.add(M.VGroup(badge, maths(look, tex, role=role)).arrange(M.RIGHT, buff=0.3))
    steps.arrange(M.DOWN, aligned_edge=M.LEFT, buff=0.35)
    result = M.SurroundingRectangle(steps[2][1], buff=0.14, color=tint("derived"), stroke_width=3, corner_radius=0.08)
    check = small(r"a = 2.5:\;\; \frac{a^3}{3} \approx 5.21", "secondary", 0.72)
    note = text(look, "Thinner strips, closer fit.", "body", "text")
    working = M.VGroup(M.VGroup(steps, result), check, note).arrange(M.DOWN, aligned_edge=M.LEFT, buff=0.35)

    room_height, room_width, gap = top - y_min, x_max - x_min, 0.45
    shares = (0.44, 0.24, 0.32)
    for group, share in zip((graph, middle, working), shares):
        width = share * room_width - gap
        if group.width > width or group.height > room_height:  # at the video's sizes unless it cannot fit
            group.scale(min(width / group.width, room_height / group.height))
    centre = (top + y_min) / 2
    left = x_min
    for group, share in zip((graph, middle, working), shares):
        group.move_to([left + group.width / 2, centre, 0])
        left += share * room_width
    link = M.DashedLine(chosen.get_top(), middle.get_left() + [0, middle.height * 0.22, 0], stroke_width=1.5)
    link.set_stroke(tint("accent"), opacity=0.7)  # from the strip to its zoom
    return [heading, graph, middle, working, link]


class LookScene(M.Scene):
    """One frame of a look: backdrop, border, the swatch and, when on, a subtitle line (the 7th word spoken)."""

    look: ClassVar[dict] = {}

    def construct(self):
        self.camera.background_color = colour(background_colour(self.look))
        self.add(*backdrop(self.look))
        if (frame := border(self.look)) is not None:
            self.add(frame)
        line = subtitle(self.look, CAPTION.split(), 6) if self.look["subtitles"]["on"] else None
        bottom_anchored = line is not None and self.look["subtitles"]["position"]["anchor"] == "bottom"
        self.add(*swatch(self.look, line.get_top()[1] + 0.2 if bottom_anchored else None))
        if line is not None:
            self.add(line)
