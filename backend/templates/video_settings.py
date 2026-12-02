"""The video's look, finalised from the run's template.json — the one place clips get colours, fonts, text sizes,
background and safe area from.

A template names one variant per element of template_kit/elements.json (plus `overrides`: custom values merged into
a variant). This module resolves it from that JSON alone (no Manim, no kit code), checks it, and writes the rules the
scene-builder follows (scene_code.py puts `brief()` into every scene task). The delivery format is ours, not the template's:
drafts 1280×720 at 30 fps, final 2560×1440 at 120 fps — the template's `frame` only sizes previews.
"""

from __future__ import annotations

import colorsys
import copy
import json
import random
import re
from pathlib import Path

KIT_DIRECTORY = Path(__file__).resolve().parent / "template_kit"
TEMPLATES_DIRECTORY = KIT_DIRECTORY / "templates"
GALLERY_DIRECTORY = KIT_DIRECTORY / "gallery"
DEFAULT_TEMPLATE = "obsidian"

VISUAL = (
    "theme_mode", "frame", "background_type", "background_color", "grid_type", "grid_color", "grid_opacity",
    "primary_palette", "secondary_palette", "accent_color", "text_font", "math_font", "typography", "border_style",
    "border_color", "margin",
)  # fmt: skip
SOUND = ("voice", "speaking_speed", "narration_tone", "subtitles", "subtitle_style", "caption_position",
         "word_highlighting")  # fmt: skip
ELEMENTS = VISUAL + SOUND
TEXT_STYLES = ("title", "heading", "body", "label", "caption")
ROLES = ("text", "focus", "given", "derived", "warning", "secondary", "accent", "outline", "dim", "surface")
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
BRAND = {"height": 0.3, "gap": 0.2, "opacity": 0.85}  # the Faraday mark, top right of every frame (Manim units)
FRAME_HALF_HEIGHT = 4.0  # Manim's 16:9 frame is 14.22 × 8 units


def content_top(inset: float) -> float:
    """The highest y content may reach: below the Faraday mark's band at the top of the frame."""
    return round(FRAME_HALF_HEIGHT - inset - BRAND["height"] - BRAND["gap"], 2)


# ── layout: the one source of where things go (docs/history/layout-standards-plan-2026-12-02.md) ──────────────
# Measured with Manim 0.20.1 and the kit's fonts: a line of text is 0.0126 units tall per point (0.0135 with leading);
# an average character is 0.0060-0.0070 units wide per point (0.0078 keeps the widest fonts inside the limit).
LINE_PER_POINT, CHAR_PER_POINT = 0.0135, 0.0078
# The size tokens the plans already use (rule D8): gaps are Manim's named buffers.
SPACE = {"gap": {"tiny": 0.1, "small": 0.25, "medium": 0.5, "large": 1.0}, "arrow_buff": 0.25,
         "stroke": {"hairline": 1, "thin": 2, "normal": 4, "thick": 6},
         "dot": {"tiny": 0.04, "small": 0.06, "medium": 0.08, "large": 0.12}}  # fmt: skip
Z = {"backdrop": -100, "content": 0, "emphasis": 100, "caption": 200, "border": 400, "subtitles": 500}
READING = {"words_per_second": 3.0, "formula_symbol_seconds": 0.15, "diagram_part_seconds": 0.4, "floor": 0.8}
SIDE_FRACTION = 0.35  # of the main area's width, when a side panel is used
# Each clip uses one pattern: which zones it may fill, and how much may be on screen at once.
PATTERNS = {
    "TITLE_CARD": {"zones": ["TITLE", "MAIN"], "text_blocks": 2, "diagrams": 0},
    "BRIDGE": {"zones": ["MAIN"], "text_blocks": 2, "diagrams": 1},
    "FOCUS": {"zones": ["MAIN", "CAPTION"], "text_blocks": 1, "diagrams": 1},
    "EXPLAIN": {"zones": ["MAIN_NARROW", "SIDE", "CAPTION"], "text_blocks": 2, "diagrams": 1},
    "COMPARE": {"zones": ["LEFT", "RIGHT", "CAPTION"], "text_blocks": 2, "diagrams": 2},
    "FLOW": {"zones": ["MAIN", "CAPTION"], "text_blocks": 1, "diagrams": 1, "nodes_per_row": 4, "rows": 2},
    "GRAPH": {"zones": ["MAIN_NARROW", "SIDE", "CAPTION"], "text_blocks": 2, "diagrams": 1, "curves": 2},
    "DERIVATION": {"zones": ["MAIN", "SIDE"], "text_blocks": 1, "diagrams": 1, "lines": 4},
    "SUMMARY": {"zones": ["MAIN"], "text_blocks": 3, "diagrams": 0},
}


ZONE_USE = {
    "TITLE": "the scene's one title, held through the scene; nothing else",
    "MAIN": "the main diagram, graph, flow or picture",
    "MAIN_NARROW": "the main visual when SIDE is used beside it",
    "SIDE": "formulas, a derivation, or short notes beside MAIN_NARROW",
    "LEFT": "the left side of a comparison",
    "RIGHT": "the right side of a comparison, at the same scale as LEFT",
    "CAPTION": "one short line about what is on screen, above the subtitles; never the narration word for word",
    "FULL": "a single picture that needs the whole safe area (no title on screen)",
}
PATTERN_USE = {
    "TITLE_CARD": "a scene's opening line or a section heading",
    "BRIDGE": "the first clip of every scene after s01: what was just explored -> what comes now (self.bridge)",
    "FOCUS": "one idea, one picture",
    "EXPLAIN": "a picture with its formula or notes beside it",
    "COMPARE": "two things side by side (before/after, A vs B, two orders)",
    "FLOW": "a process: steps in reading order joined by arrows (self.flow)",
    "GRAPH": "axes with a curve or bars, notes in SIDE (self.axes)",
    "DERIVATION": "a formula built step by step, lines aligned on '=' (self.derivation)",
    "SUMMARY": "the end card: at most three takeaways, then fade to empty",
}


def inset_of(look: dict) -> float:
    """Room content keeps from the edges: the template's margin preset, and always clear of a drawn border."""
    return round(max(look["margin"]["inset"], look["border_style"].get("inset", 0) + 0.1), 2)


def subtitle_band(look: dict, frame_height: float) -> tuple[float, float] | None:
    """(y_low, y_high) of burned-in subtitles at their tallest (every line the style allows, its box and padding),
    plus a clearance; None when subtitles are off. The same edge offset look_renderer.subtitle uses."""
    if not look["subtitles"].get("burn_in", False):
        return None
    style, position = look["subtitle_style"], look["caption_position"]
    height = style["max_lines"] * style["font_size"] * LINE_PER_POINT + (1.4 * style["padding"] if style.get("box") else 0)
    edge = max(position["edge_offset"], look["border_style"].get("inset", 0) + 0.05)
    half, clearance = frame_height / 2, SPACE["gap"]["small"]
    if position["anchor"] == "top":
        return round(half - edge - height - clearance, 2), half
    return -half, round(-half + edge + height + clearance, 2)


def layout(look: dict) -> dict:
    """Where everything goes, in Manim units, for this template: the safe area (inside the margin, below the Faraday
    mark, clear of the subtitles), named zones as boxes [x0, y0, x1, y1], text sizes and how many characters fit, the
    spacing ladder, z layers, the minimum reading time and the clip patterns. The planner, the scene code (through the
    harness), the probe and the critics all read this, so a rule is stated once."""
    height = 2 * FRAME_HALF_HEIGHT
    width = round(height * 16 / 9, 2)
    inset = inset_of(look)
    x0, x1 = round(-width / 2 + inset, 2), round(width / 2 - inset, 2)
    y0, y1 = round(-height / 2 + inset, 2), content_top(inset)
    band = subtitle_band(look, height)
    if band and band[0] < 0:
        y0 = max(y0, band[1])
    elif band:
        y1 = min(y1, band[0])
    sizes, gap = look["typography"]["sizes"], SPACE["gap"]["small"]
    title_h = round(sizes["title"] * LINE_PER_POINT + gap, 2)
    caption_h = round(sizes["caption"] * LINE_PER_POINT + gap, 2)
    main = [x0, round(y0 + caption_h + gap, 2), x1, round(y1 - title_h - gap, 2)]
    side_x = round(x1 - (x1 - x0) * SIDE_FRACTION, 2)
    middle = round((x0 + x1) / 2, 2)
    zones = {
        "FULL": [x0, y0, x1, y1],
        "TITLE": [x0, round(y1 - title_h, 2), x1, y1],
        "MAIN": main,
        "MAIN_NARROW": [x0, main[1], round(side_x - gap, 2), main[3]],
        "SIDE": [side_x, main[1], x1, main[3]],
        "LEFT": [x0, main[1], round(middle - gap / 2, 2), main[3]],
        "RIGHT": [round(middle + gap / 2, 2), main[1], x1, main[3]],
        "CAPTION": [x0, y0, x1, round(y0 + caption_h, 2)],
    }
    chars = {
        zone: {style: int((box[2] - box[0]) / (sizes[style] * CHAR_PER_POINT)) for style in ("heading", "body", "label")}
        for zone, box in zones.items()
    }
    return {
        "frame": {"width": width, "height": height, "aspect": "16:9"},
        "inset": inset,
        "safe": {"x_min": x0, "x_max": x1, "y_min": y0, "y_max": y1},
        "brand_band_y": content_top(inset),
        "subtitle_band": list(band) if band else None,
        "zones": zones,
        "type": {"sizes": sizes, "line_spacing": look["typography"].get("line_spacing", 1),
                 "min_size": min(sizes["label"], sizes["caption"]), "max_chars": chars},  # fmt: skip
        "space": SPACE,
        "z": Z,
        "reading": READING,
        "patterns": PATTERNS,
    }


def min_hold(kind: str, amount: int) -> float:
    """The least time an element stays readable on screen: text by its words, a formula by its symbols, a diagram by
    its parts. The planner sets the actual hold to suit the visual, never below this."""
    per = {"text": 1 / READING["words_per_second"], "formula": READING["formula_symbol_seconds"],
           "diagram": READING["diagram_part_seconds"]}[kind]  # fmt: skip
    return round(max(READING["floor"], amount * per), 2)


# The elements a user may set to their own value, and what the value is: it becomes an override of the variant.
CUSTOM = {
    "background_color": "A colour or a gradient",  # one color, or "base,shade": the gradient's top and bottom
    "accent_color": "A colour, like #3B82F6",
    "text_font": "A font name installed on this computer",
    "voice": "An Amazon Polly voice and engine, like Danielle:generative",
}
POLLY_ENGINES = ("standard", "neural", "long-form", "generative")
POLLY_VOICE = re.compile(r"^[A-Z][A-Za-z]{1,30}$")
LEGACY_CUSTOM = ("voice", "speaking_speed")  # custom audio before 0.36: still read from saved runs, never offered

# What the optional last stage may reshuffle, by group. Never typography or the frame: text sizes keep every clip's
# layout, so a reshuffled video needs a re-render, not a rebuild.
RESHUFFLE_GROUPS = {
    "colours": ("primary_palette", "secondary_palette", "accent_color"),
    "fonts": ("text_font", "math_font"),
    "background": ("background_type", "background_color"),
    "grid": ("grid_type", "grid_color", "grid_opacity"),
    "border": ("border_style", "border_color"),
}


def library() -> dict[str, dict]:
    """element → {group, description, variants: {id: variant}} (template_kit/elements.json)."""
    elements = json.loads((KIT_DIRECTORY / "elements.json").read_text())["elements"]
    return {
        name: {**{k: v for k, v in spec.items() if k != "variants"}, "variants": {v["id"]: v for v in spec["variants"]}}
        for name, spec in elements.items()
    }


def chosen(template: dict, lib: dict, name: str) -> str:
    """The variant a template picked, else the element's default (a template saved before the element existed)."""
    return template["elements"].get(name) or lib[name]["default"]


def starter(name: str) -> dict:
    return json.loads((TEMPLATES_DIRECTORY / f"{name}.json").read_text())


def starter_names() -> list[str]:
    return sorted(path.stem for path in TEMPLATES_DIRECTORY.glob("*.json"))


def custom_override(element: str, value: str, mode: str) -> dict:
    """The override a custom value becomes (merged into the chosen variant)."""
    if element == "background_color":
        base, _, shade = value.partition(",")
        return {mode: {"base": base.strip(), "shade": (shade or base).strip(), "glow": base.strip()}}
    if element == "accent_color":
        return {mode: {"accent": value}}
    if element == "text_font":
        return {"family": value}
    if element == "voice":  # "Danielle:generative" (any Polly voice and engine); before 0.37 a voice id alone
        voice_id, _, engine = value.partition(":")
        return {"polly": {"voice_id": voice_id, **({"engine": engine} if engine else {})}, "label": voice_id}
    return {"rate": float(value)}  # speaking_speed


def custom_value(element: str, override: dict, mode: str) -> str:
    """The value a user typed, read back from its override (the reverse of custom_override)."""
    if element == "background_color":
        base, shade = override[mode]["base"], override[mode]["shade"]
        return base if base == shade else f"{base},{shade}"
    if element == "accent_color":
        return override[mode]["accent"]
    if element == "text_font":
        return override["family"]
    if element == "voice":
        polly = override["polly"]
        return f"{polly['voice_id']}:{polly['engine']}" if polly.get("engine") else polly["voice_id"]
    return str(override["rate"])


def merge(base: dict, extra: dict) -> dict:
    merged = copy.deepcopy(base)
    for key, value in extra.items():
        merged[key] = (
            merge(merged[key], value) if isinstance(value, dict) and isinstance(merged.get(key), dict) else value
        )
    return merged


def problems(template: dict) -> list[str]:
    """What makes a template unusable: unknown or missing elements and variants, bad custom values, unreadable text."""
    lib, chosen = library(), template.get("elements", {})
    errors = [f"unknown element {name}" for name in chosen if name not in lib]
    errors += [f"{name}: not set" for name in ELEMENTS if name not in chosen and "default" not in lib[name]]
    errors += [
        f"{name}: {chosen[name]} is not one of {', '.join(lib[name]['variants'])}"
        for name in ELEMENTS
        if name in chosen and chosen[name] not in lib[name]["variants"]
    ]
    for name, override in template.get("overrides", {}).items():
        if name not in CUSTOM and name not in LEGACY_CUSTOM:
            errors.append(f"{name}: no custom value allowed (custom: {', '.join(CUSTOM)})")
        elif name in ("background_color", "accent_color") and not all(
            HEX.match(colour) for part in override.values() for colour in part.values()
        ):
            errors.append(f"{name}: a custom colour is #RRGGBB")
        elif name == "voice" and not (
            POLLY_VOICE.match(str(override.get("polly", {}).get("voice_id", "")))
            and override.get("polly", {}).get("engine", "neural") in POLLY_ENGINES
        ):
            errors.append(f"voice: a custom voice is an Amazon Polly voice and engine ({', '.join(POLLY_ENGINES)})")
        elif name == "speaking_speed" and not 0.8 <= override.get("rate", 0) <= 1.2:
            errors.append("speaking_speed: a custom rate is 0.8–1.2")
    if errors:
        return errors
    look = resolve(template)
    errors = [
        f"{role} {look['roles'][role]} has {ratio:.2f}:1 contrast on the background (needs 4.5:1)"
        for role in ("text",)
        if (ratio := min(contrast(look["roles"][role], colour) for colour in backgrounds(look))) < 4.5
    ]
    return errors


# Each mode's colours are computed, not eyeballed. Dark mode: deep backgrounds (lightness ≤ 0.16), colours at least
# 3:1 on them. Light mode: pastel backgrounds (the template's hue at lightness 0.93) and each colour the lightest, softest
# tone of its hue that still reads on them (3:1 for shapes, 4.5:1 for secondary text, 7:1 for text). A neutral
# background (no hue: Accessible Lecture's white) stays as the kit made it, colours and all, since its high contrast is
# the point; the user's own colours are never changed.
GRAPHIC_ROLES = ("focus", "given", "derived", "warning", "accent", "outline")
NEUTRAL = 0.06  # saturation below which a colour has no hue to tint with


def hls(colour: str) -> tuple[float, float, float]:
    return colorsys.rgb_to_hls(*(int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)))


def from_hls(hue: float, lightness: float, saturation: float) -> str:
    red, green, blue = colorsys.hls_to_rgb(hue, min(max(lightness, 0.0), 1.0), saturation)
    return "#{:02X}{:02X}{:02X}".format(*(round(channel * 255) for channel in (red, green, blue)))


def readable(colour: str, ground: str, ratio: float, lightest: bool, max_saturation: float = 1.0) -> str:
    """The colour's hue at the lightest (or, on a dark ground, the softest) lightness that keeps `ratio` on the ground;
    the colour itself when no lightness of its hue does."""
    hue, _, saturation = hls(colour)
    saturation = saturation if saturation < NEUTRAL else min(saturation, max_saturation)
    steps = [step / 100 for step in range(95, 4, -1)]  # from light to dark
    for candidate in steps if lightest else reversed(steps):
        tone = from_hls(hue, candidate, saturation)
        if contrast(tone, ground) >= ratio:
            return tone
    return colour


def mode_tones(background: dict, roles: dict, mode: str) -> tuple[dict, dict]:
    """The kit's background and roles, toned for the mode (see above)."""
    hue, lightness, saturation = hls(background["base"])
    if mode == "light" and saturation >= NEUTRAL:
        tint = min(max(saturation, 0.45), 0.7)
        background = {**background, "base": from_hls(hue, 0.93, tint), "shade": from_hls(hue, 0.87, tint),
                      "glow": from_hls(hue, 0.97, tint)}  # fmt: skip
    elif mode == "dark" and lightness > 0.16:
        shade_hue, _, shade_saturation = hls(background["shade"])
        background = {
            **background,
            "base": from_hls(hue, 0.14, saturation),
            "shade": from_hls(shade_hue, 0.09, shade_saturation),
        }
    ground, light = background["base"], mode == "light"
    pastel = light and saturation >= NEUTRAL  # a tinted light ground; a neutral one keeps the kit's colours
    toned = dict(roles)
    for role in GRAPHIC_ROLES:  # pastel: always the pastel-most readable tone; otherwise the kit's own, fixed if dim
        if role in toned and (pastel or contrast(toned[role], ground) < 3.0):
            toned[role] = readable(toned[role], ground, 3.0, lightest=light, max_saturation=0.6 if light else 1.0)
    for role, ratio in (("secondary", 4.5), ("text", 7.0)):
        if role in toned and contrast(toned[role], ground) < ratio:
            toned[role] = readable(toned[role], ground, ratio, lightest=light)
    return background, toned


def resolve(template: dict) -> dict:
    """Every element's full settings for the chosen variant (overrides merged), plus the mode's colours: the kit's
    toned for the mode (mode_tones), then the user's own background and accent exactly as given."""
    lib, overrides = library(), template.get("overrides", {})
    variants = {name: lib[name]["variants"][chosen(template, lib, name)] for name in ELEMENTS}
    look = {name: merge(variant, overrides.get(name, {})) for name, variant in variants.items()}
    mode = look["theme_mode"]["id"]
    roles = {
        **variants["primary_palette"][mode],
        **variants["secondary_palette"][mode],
        **variants["accent_color"][mode],
    }
    background, roles = mode_tones(variants["background_color"][mode], roles, mode)
    background = {**background, **overrides.get("background_color", {}).get(mode, {})}
    roles = {**roles, **overrides.get("accent_color", {}).get(mode, {})}
    return {**look, "name": template.get("name", ""), "mode": mode, "background": background, "roles": roles}


def luminance(colour: str) -> float:
    channels = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(first: str, second: str) -> float:
    high, low = sorted((luminance(first), luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def backgrounds(look: dict) -> list[str]:
    fill, background = look["background_type"].get("fill", "solid"), look["background"]
    return {"solid": [background["base"]], "linear": [background["base"], background["shade"]]}.get(
        fill, [background["shade"], background["glow"]]
    )


def background_colour(look: dict) -> str:
    """The single colour behind every clip (the scene harness sets it; grids, gradients and borders come later)."""
    return (
        look["background"]["base"]
        if look["background_type"].get("fill", "solid") == "solid"
        else look["background"]["shade"]
    )


def brief(template: dict) -> str:
    """The template's rules for the scene-builder (its task) and the scene-planner."""
    look = resolve(template)
    sizes, plan = look["typography"]["sizes"], layout(look)
    safe, zones = plan["safe"], plan["zones"]
    return "\n".join(
        [
            (
                f"TEMPLATE {look['name']} ({look['mode']} mode). It owns colours, fonts, text sizes and the "
                "background; you own layout, motion and emphasis."
            ),
            "COLOUR ROLES (pass the hex string as color=; SYMBOL COLORS name these roles): "
            + ", ".join(f"{role} {look['roles'][role]}" for role in ROLES if role in look["roles"]),
            f"TEXT: font=\"{look['text_font']['family']}\" for every Text/MarkupText; font_size by style: "
            + ", ".join(f"{style} {sizes[style]}" for style in TEXT_STYLES)
            + f"; MathTex/Tex font_size {sizes['math']}; line_spacing {look['typography'].get('line_spacing', 1)}.",
            (
                f"SAFE AREA: x {safe['x_min']} to {safe['x_max']}, y {safe['y_min']} to {safe['y_max']} (margin "
                f"{plan['inset']}; the top stays below the Faraday mark"
                + (", the bottom above the burned-in subtitles" if plan["subtitle_band"] else "")
                + "). Nothing may leave it."
            ),
            "ZONES [x0, y0, x1, y1]: " + "; ".join(f"{name} {box}" for name, box in zones.items())
            + ". Use them by name (references/layout-standards.md); never compute positions from the frame.",
            "Never set the background or invent colours or sizes outside these.",
        ]
    )


def settings(template: dict) -> dict:
    """The resolved look in one small dict (what changes a clip's key when the template changes)."""
    look = resolve(template)
    return {
        "background": background_colour(look),
        "roles": look["roles"],
        "font": look["text_font"]["family"],
        "sizes": look["typography"]["sizes"],
        "math_preamble": look["math_font"].get("preamble", ""),
        "inset": inset_of(look),
    }


def subtitle_text(style: dict, background: dict, roles: dict) -> str:
    """The subtitle style's own text colour when it reads (4.5:1) on what is behind it (its box, or the background),
    else the look's text colour: a white caption never ends up on a pale box."""
    behind = style["box"]["color"] if style.get("box") and style["box"].get("opacity", 1) >= 0.6 else background["base"]
    wanted = style["text_color"]
    return wanted if wanted != "auto" and contrast(wanted, behind) >= 4.5 else roles["text"]


def drawing(template: dict) -> dict:
    """Everything look_renderer.py draws (backdrop, grid, border, text, maths, subtitles), as plain JSON."""
    look = resolve(template)
    mode, background, roles = look["mode"], look["background"], look["roles"]
    grid_colour = look["grid_color"]
    border_role = look["border_color"]["role"]
    style = dict(look["subtitle_style"])
    if style.get("box"):  # the box follows the mode: a deep shade in dark mode, a pale pastel in light mode
        style["box"] = {
            **style["box"],
            "color": background["shade"] if mode == "dark" else background.get("glow", "#FFFFFF"),
        }
    return {
        "mode": mode,
        "background": {**background, **{k: look["background_type"][k] for k in ("fill", "grid", "texture")}},
        "grid": {
            **look["grid_type"],
            "color": (
                ("#FFFFFF" if mode == "dark" else "#000000")
                if grid_colour["source"] == "auto"
                else roles[grid_colour["role"]]
            ),
            "opacity": look["grid_opacity"]["opacity"],
        },
        "border": {
            **look["border_style"],
            "color": background["shade"] if border_role == "__shade__" else roles[border_role],
        },
        "roles": roles,
        "font": look["text_font"]["family"],
        "title_weight": look["text_font"].get("title_weight", "BOLD"),
        "body_weight": look["text_font"].get("body_weight", "NORMAL"),
        "sizes": look["typography"]["sizes"],
        "line_spacing": look["typography"].get("line_spacing", 1),
        "math_preamble": look["math_font"].get("preamble", ""),
        "inset": inset_of(look),
        "layout": layout(look),
        "brand": {**BRAND, "color": roles["text"]},
        "subtitles": {
            "on": look["subtitles"].get("burn_in", False),
            "style": style,
            "position": look["caption_position"],
            "highlight": look["word_highlighting"],
            "text_color": subtitle_text(style, background, roles),
            "highlight_color": roles[style.get("highlight_role", "focus")],
        },
    }


if __name__ == "__main__":  # self-check: every starter template resolves, in both modes
    for starter_name in starter_names():
        for theme in ("dark", "light"):
            candidate = starter(starter_name)
            candidate["elements"]["theme_mode"] = theme
            assert not problems(candidate), (starter_name, theme, problems(candidate))
    print("ok:", ", ".join(starter_names()))


def reshuffle(template: dict, seed: int, groups: list[str]) -> dict:
    """The template with each element of the chosen groups set to another variant, picked by the seed alone: the same
    template, seed and groups always give the same result. A custom value of a reshuffled element is dropped; a pick
    that would make the text unreadable is skipped, and an element with no usable alternative keeps its variant."""
    unknown = [group for group in groups if group not in RESHUFFLE_GROUPS]
    if unknown:
        raise ValueError(f"no group {', '.join(unknown)}: choose from {', '.join(RESHUFFLE_GROUPS)}")
    lib, chooser, result = library(), random.Random(seed), copy.deepcopy(template)
    for group, elements in RESHUFFLE_GROUPS.items():  # a fixed order, whatever order the groups came in
        if group not in groups:
            continue
        for element in elements:
            options = sorted(variant for variant in lib[element]["variants"] if variant != result["elements"][element])
            chooser.shuffle(options)
            for option in options:
                trial = {
                    **result,
                    "elements": {**result["elements"], element: option},
                    "overrides": {k: v for k, v in result.get("overrides", {}).items() if k != element},
                }
                if not problems(trial):
                    result = trial
                    break
    return result
