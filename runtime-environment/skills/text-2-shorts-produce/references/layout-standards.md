<!-- GENERATED from backend/templates/video_settings.py (layout, ZONE_USE, PATTERN_USE) and LAYOUT_RULES in runtime-environment/prompts/export_references.py: edit those, then re-run the export. -->

# Layout standards

One standard for where things go, used by the scene-planner (LAYOUT_PLAN: a pattern and a zone for every object), the scene-builder (the helpers below), the layout probe and the critics. The numbers below are the default template (obsidian, standard margin, subtitles on): **your task's TEMPLATE brief gives this video's exact boxes**; the zone names and rules are the same for every template.

## Rules

- **LG1** One title per scene: `self.title(...)` in its first clip (after the bridge), held until the scene fades out. The TITLE zone holds nothing else.
- **LG2** Every object lives in one named zone from the plan's LAYOUT_PLAN; place it with the helpers (`self.place`, `self.title`, `self.caption`, `self.flow`, `self.axes`, `self.derivation`, `self.bridge`). Never compute a position from the frame, never `to_edge`/`to_corner` for content, never a literal coordinate.
- **LG3** Nothing leaves the safe area: not into the Faraday mark's band at the top, not into the burned-in subtitles.
- **LG4** Colours only by role, text sizes only by style (the TEMPLATE brief); never a literal colour or size.
- **LG5** Each clip names one pattern and stays within its budget (text blocks, diagrams). A text block is one Text/MarkupText group in one zone; a diagram is one group of shapes in MAIN, LEFT or RIGHT.
- **LG6** Every scene after s01 opens with a BRIDGE clip (`self.bridge(covered, upcoming)`) timed to the narration's bridge, then clears it. Every scene ends faded to an empty frame.
- **LG7** A clip's `transition_out` may be fade or crossfade only when no object carries over to the next clip; otherwise it is a cut.
- **LG8** Hold each element at least its minimum reading time (below); choose the actual hold to suit the visual.
- **LG9** COMPARE: both sides at the same scale, matching labels. An object recalled in a later scene keeps its look, colour role, zone and scale.
- **LG10** Labels sit next to what they name (`self.label`), in the label size, at the normal gap; arrows use the standard buff; no text on top of a shape or another text.

## Safe area

x -6.61 to 6.61, y -2.29 to 3.0 (margin 0.5; margin presets: minimal 0.3, standard 0.5, comfortable 0.75). Above y 3.0: the Faraday mark. Subtitle band: y [-4.0, -2.29].

## Zones

| Zone | Box [x0, y0, x1, y1] | For |
|---|---|---|
| FULL | [-6.61, -2.29, 6.61, 3.0] | a single picture that needs the whole safe area (no title on screen) |
| TITLE | [-6.61, 2.1, 6.61, 3.0] | the scene's one title, held through the scene; nothing else |
| MAIN | [-6.61, -1.49, 6.61, 1.85] | the main diagram, graph, flow or picture |
| MAIN_NARROW | [-6.61, -1.49, 1.73, 1.85] | the main visual when SIDE is used beside it |
| SIDE | [1.98, -1.49, 6.61, 1.85] | formulas, a derivation, or short notes beside MAIN_NARROW |
| LEFT | [-6.61, -1.49, -0.12, 1.85] | the left side of a comparison |
| RIGHT | [0.12, -1.49, 6.61, 1.85] | the right side of a comparison, at the same scale as LEFT |
| CAPTION | [-6.61, -2.29, 6.61, -1.74] | one short line about what is on screen, above the subtitles; never the narration word for word |

## Patterns (one per clip)

| Pattern | Zones | Text blocks | Diagrams | Other limits | When |
|---|---|---|---|---|---|
| TITLE_CARD | TITLE, MAIN | 2 | 0 | - | a scene's opening line or a section heading |
| BRIDGE | MAIN | 2 | 1 | - | the first clip of every scene after s01: what was just explored -> what comes now (self.bridge) |
| FOCUS | MAIN, CAPTION | 1 | 1 | - | one idea, one picture |
| EXPLAIN | MAIN_NARROW, SIDE, CAPTION | 2 | 1 | - | a picture with its formula or notes beside it |
| COMPARE | LEFT, RIGHT, CAPTION | 2 | 2 | - | two things side by side (before/after, A vs B, two orders) |
| FLOW | MAIN, CAPTION | 1 | 1 | nodes_per_row 4, rows 2 | a process: steps in reading order joined by arrows (self.flow) |
| GRAPH | MAIN_NARROW, SIDE, CAPTION | 2 | 1 | curves 2 | axes with a curve or bars, notes in SIDE (self.axes) |
| DERIVATION | MAIN, SIDE | 1 | 1 | lines 4 | a formula built step by step, lines aligned on '=' (self.derivation) |
| SUMMARY | MAIN | 3 | 0 | - | the end card: at most three takeaways, then fade to empty |

## Type

Sizes by style: title 48, heading 38, body 32, label 24, caption 22, math 42; line spacing 0.9; nothing smaller than 22. Characters per line that fit (body): FULL 52, TITLE 52, MAIN 52, MAIN_NARROW 33, SIDE 18, LEFT 26, RIGHT 26, CAPTION 52.

## Spacing and strokes

Gaps (Manim buffers): TINY 0.1, SMALL 0.25, MEDIUM 0.5, LARGE 1.0; arrow buff 0.25. Strokes: HAIRLINE 1, THIN 2, NORMAL 4, THICK 6. Dot radius: TINY 0.04, SMALL 0.06, MEDIUM 0.08, LARGE 0.12.

## Layers (z_index)

backdrop -100, content 0, emphasis 100, caption 200, border 400, subtitles 500. Content uses content or emphasis.

## Minimum reading time

Text: words ÷ 3.0 per second; a formula: 0.15 s per symbol; a diagram: 0.4 s per part; never under 0.8 s. This is the floor: hold longer when the visual needs it.

## Helpers (scene code)

| Call | Does |
|---|---|
| `self.zone(name)` | the zone's box [x0, y0, x1, y1] |
| `self.place(mob, zone, align='center')` | fit mob into the zone (shrinks only), at its centre or an edge (top, bottom, left, right) |
| `self.fit(mob, zone)` | shrink mob to fit the zone and nudge it inside |
| `self.text(words, style='body', role='text')` | Text in the template font, the style's size and the role's colour |
| `self.math(*tex, role='text')` | MathTex in the template's maths font and size |
| `self.title(words)` | the scene's one title in the TITLE zone |
| `self.caption(words, role='secondary')` | one line in the CAPTION zone |
| `self.label(target, words, side=DOWN)` | a label next to target |
| `self.flow(steps, zone='MAIN', direction='right')` | boxed steps joined by arrows; `.nodes`, `.arrows` |
| `self.axes(zone='MAIN_NARROW', x_range, y_range, x_label, y_label)` | (axes, labels) sized to the zone |
| `self.derivation(lines, zone='SIDE')` | formula lines aligned on '=' |
| `self.bridge(covered, upcoming)` | the scene's opening card: explored -> now |
