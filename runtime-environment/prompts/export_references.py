"""Write the script_prompts package out as the reference files the run session reads by path.

The prompts are maintained once, in runtime-environment/prompts/script_prompts/ (shared blocks in _shared.py). A run
session reads Markdown references, so this script renders each prompt into
runtime-environment/skills/text-2-shorts-produce/references/ with a short note on how to use it inside a run. A test
fails when the references and the package drift apart.

    uv run python runtime-environment/prompts/export_references.py
"""

import sys
from pathlib import Path

PROMPTS_DIRECTORY = Path(__file__).resolve().parent
REFERENCES_DIRECTORY = PROMPTS_DIRECTORY.parent / "skills" / "text-2-shorts-produce" / "references"
sys.path[:0] = [str(PROMPTS_DIRECTORY), str(PROMPTS_DIRECTORY.parents[1] / "backend")]

import script_prompts
from schemas.outline_models.approaches import APPROACHES
from templates import video_settings

GENERATED = (
    "<!-- GENERATED from runtime-environment/prompts/script_prompts/{module}.py by "
    "runtime-environment/prompts/export_references.py: edit the package (or the approach table), then re-run the export. -->\n"
)
OUTLINE_USE = (
    "**Stage 2 — outline.json ({approach} approach).** Apply the prompt below yourself and write only the JSON "
    "object to `outline.json` (the hook validates it against `VideoOutline` and the approach's stages in `backend/schemas/outline_models/`). "
    "Inputs: `raw_content` = `content.md`; `topic`, `duration_minutes` and `pace` from `brief.json`. The prompt "
    "contains literal JSON braces: never treat it as a format string. The scene_id values become the "
    "`outline_segment` numbers the script narrates in order.\n"
)
TOPIC_USE = (
    "**Stage 1 — topics.md and content.md.** Apply the prompt below yourself with `{user_raw_input}` = the user's "
    "request (`brief.json` → `requirement`, plus anything they said). `brief.json`'s length, audience, objectives "
    "and constraints override the defaults written into the prompt. Write the numbered list to `topics.md` and "
    "confirm it with the user. Then write `content.md`: one `## <topic>` section per topic, in the same order, "
    "with the correct educational content the outline is built from (its `raw_content`).\n"
)
PROMPTS = {
    "topic-list.md": ("req_modifier", "Topic list (request modifier)", TOPIC_USE, "REQ_MODIFIER_SYSTEM"),
}


# The layout standard's rules, numbered so prompts and critics cite them (docs/history/layout-standards-plan-2026-12-02.md).
LAYOUT_RULES = [
    "One title per scene: `self.title(...)` in its first clip (after the bridge), held until the scene fades out. "
    "The TITLE zone holds nothing else.",
    "Every object lives in one named zone from the plan's LAYOUT_PLAN; place it with the helpers (`self.place`, "
    "`self.title`, `self.caption`, `self.flow`, `self.axes`, `self.derivation`, `self.bridge`). Never compute a "
    "position from the frame, never `to_edge`/`to_corner` for content, never a literal coordinate.",
    "Nothing leaves the safe area: not into the Faraday mark's band at the top, not into the burned-in subtitles.",
    "Colours only by role, text sizes only by style (the TEMPLATE brief); never a literal colour or size.",
    "Each clip names one pattern and stays within its budget (text blocks, diagrams). A text block is one "
    "Text/MarkupText group in one zone; a diagram is one group of shapes in MAIN, LEFT or RIGHT.",
    "Every scene after s01 opens with a BRIDGE clip (`self.bridge(covered, upcoming)`) timed to the narration's "
    "bridge, then clears it. Every scene ends faded to an empty frame.",
    "A clip's `transition_out` may be fade or crossfade only when no object carries over to the next clip; "
    "otherwise it is a cut.",
    "Hold each element at least its minimum reading time (below); choose the actual hold to suit the visual.",
    "COMPARE: both sides at the same scale, matching labels. An object recalled in a later scene keeps its look, "
    "colour role, zone and scale.",
    "Labels sit next to what they name (`self.label`), in the label size, at the normal gap; arrows use the "
    "standard buff; no text on top of a shape or another text.",
]
# The harness methods the standard tells scene code to use; a test keeps this list equal to what the gate allows.
LAYOUT_HELPERS = {
    "self.zone(name)": "the zone's box [x0, y0, x1, y1]",
    "self.place(mob, zone, align='center')": "fit mob into the zone (shrinks only), at its centre or an edge "
    "(top, bottom, left, right)",
    "self.fit(mob, zone)": "shrink mob to fit the zone and nudge it inside",
    "self.text(words, style='body', role='text')": "Text in the template font, the style's size and the role's colour",
    "self.math(*tex, role='text')": "MathTex in the template's maths font and size",
    "self.title(words)": "the scene's one title in the TITLE zone",
    "self.caption(words, role='secondary')": "one line in the CAPTION zone",
    "self.label(target, words, side=DOWN)": "a label next to target",
    "self.flow(steps, zone='MAIN', direction='right')": "boxed steps joined by arrows; `.nodes`, `.arrows`",
    "self.axes(zone='MAIN_NARROW', x_range, y_range, x_label, y_label)": "(axes, labels) sized to the zone",
    "self.derivation(lines, zone='SIDE')": "formula lines aligned on '='",
    "self.bridge(covered, upcoming)": "the scene's opening card: explored -> now",
}


def layout_reference() -> str:
    """layout-standards.md: the layout standard, rendered from video_settings.layout() for the default template."""
    template = video_settings.starter(video_settings.DEFAULT_TEMPLATE)
    template["elements"]["subtitles"] = "on"
    plan = video_settings.layout(video_settings.resolve(template))
    safe, sizes, space, reading = plan["safe"], plan["type"]["sizes"], plan["space"], plan["reading"]
    lines = [
        "<!-- GENERATED from backend/templates/video_settings.py (layout, ZONE_USE, PATTERN_USE) and LAYOUT_RULES in "
        "runtime-environment/prompts/export_references.py: edit those, then re-run the export. -->\n",
        "# Layout standards\n",
        "One standard for where things go, used by the scene-planner (LAYOUT_PLAN: a pattern and a zone for every "
        "object), the scene-builder (the helpers below), the layout probe and the critics. The numbers below are "
        f"the default template ({video_settings.DEFAULT_TEMPLATE}, standard margin, subtitles on): **your task's "
        "TEMPLATE brief gives this video's exact boxes**; the zone names and rules are the same for every template.\n",
        "## Rules\n",
        *[f"- **LG{number}** {rule}" for number, rule in enumerate(LAYOUT_RULES, 1)],
        "",
        "## Safe area\n",
        f"x {safe['x_min']} to {safe['x_max']}, y {safe['y_min']} to {safe['y_max']} (margin {plan['inset']}; margin "
        "presets: " + ", ".join(f"{v['id']} {v['inset']}" for v in video_settings.library()["margin"]["variants"].values())
        + f"). Above y {plan['brand_band_y']}: the Faraday mark. Subtitle band: y {plan['subtitle_band']}.\n",
        "## Zones\n",
        "| Zone | Box [x0, y0, x1, y1] | For |",
        "|---|---|---|",
        *[f"| {name} | {box} | {video_settings.ZONE_USE[name]} |" for name, box in plan["zones"].items()],
        "",
        "## Patterns (one per clip)\n",
        "| Pattern | Zones | Text blocks | Diagrams | Other limits | When |",
        "|---|---|---|---|---|---|",
        *[
            f"| {name} | {', '.join(p['zones'])} | {p['text_blocks']} | {p['diagrams']} | "
            + (", ".join(f"{k} {v}" for k, v in p.items() if k not in ("zones", "text_blocks", "diagrams")) or "-")
            + f" | {video_settings.PATTERN_USE[name]} |"
            for name, p in plan["patterns"].items()
        ],
        "",
        "## Type\n",
        "Sizes by style: " + ", ".join(f"{style} {size}" for style, size in sizes.items())
        + f"; line spacing {plan['type']['line_spacing']}; nothing smaller than {plan['type']['min_size']}. "
        "Characters per line that fit (body): "
        + ", ".join(f"{zone} {chars['body']}" for zone, chars in plan["type"]["max_chars"].items()) + ".\n",
        "## Spacing and strokes\n",
        "Gaps (Manim buffers): " + ", ".join(f"{k.upper()} {v}" for k, v in space["gap"].items())
        + f"; arrow buff {space['arrow_buff']}. Strokes: " + ", ".join(f"{k.upper()} {v}" for k, v in space["stroke"].items())
        + ". Dot radius: " + ", ".join(f"{k.upper()} {v}" for k, v in space["dot"].items()) + ".\n",
        "## Layers (z_index)\n",
        ", ".join(f"{k} {v}" for k, v in plan["z"].items()) + ". Content uses content or emphasis.\n",
        "## Minimum reading time\n",
        f"Text: words ÷ {reading['words_per_second']} per second; a formula: {reading['formula_symbol_seconds']} s "
        f"per symbol; a diagram: {reading['diagram_part_seconds']} s per part; never under {reading['floor']} s. "
        "This is the floor: hold longer when the visual needs it.\n",
        "## Helpers (scene code)\n",
        "| Call | Does |",
        "|---|---|",
        *[f"| `{call}` | {does} |" for call, does in LAYOUT_HELPERS.items()],
        "",
    ]
    return "\n".join(lines)


def references() -> dict[str, str]:
    """Reference file name → its full text: the topic list, then one outline reference per approach."""
    texts = {
        name: GENERATED.format(module=module) + f"# {title}\n\n{use}\n---\n\n{getattr(script_prompts, constant)}\n"
        for name, (module, title, use, constant) in PROMPTS.items()
    }
    for key, approach in APPROACHES.items():
        texts[f"outline-{key}.md"] = (
            GENERATED.format(module="approach_outline")
            + f"# Outline — {approach.name}: {approach.tagline}\n\n{OUTLINE_USE.format(approach=key)}\n---\n\n"
            + f"{script_prompts.outline_system(key)}\n"
        )
    texts["layout-standards.md"] = layout_reference()
    return texts


if __name__ == "__main__":
    for name, text in references().items():
        (REFERENCES_DIRECTORY / name).write_text(text)
        print(f"wrote {REFERENCES_DIRECTORY / name}")
