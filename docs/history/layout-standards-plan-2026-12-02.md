# Layout standards: audit and implementation plan (2026-12-02)

This is a plan for review. No code or prompt has been changed. It covers branch `CCW-V02` at `1388c65`, which includes
clip-by-clip planning and transitions.

Two read-only audits collected the evidence: one over the prompts, one over the code. The load-bearing claims were
then re-checked by hand:
- no zone constants exist in Python
- scene code may import only manim and the standard library
- `template_kit` is unused
- `TOP_STRIP` sits at y 3.2, above `content_top` 3.0
- a third zone list, `TITLE_ZONE` at 0.75 (CP:139)
- P6 still calls beats "optional"
- nothing produces the "SYMBOL COLORS" block the brief refers to

It builds on `hardcoding-audit-2026-12-02.md` and `iterative-refinement-review-2026-12-02.md`.

Shorthand:
- `R/` = `runtime-environment/skills/text-2-shorts-produce/references/`
- `M/` = `runtime-environment/skills/manim-ce-0-20-1-reference/topics/`
- VDS = visual-director-system.md, SVP = scene-visual-planning.md, OS/CS = the output and clip specs
- CG = codegen-system.md, CP = manim-construction-patterns.md

---

## 1. Current state

### Where layout is defined today
| Concept | Defined in | Reaches the builder as |
|---|---|---|
| Frame (14.22 × 8, 16:9) | `video_settings.FRAME_HALF_HEIGHT=4.0`; `template_kit.py:53` its own; Manim config at run time | prompt prose ("14.2 × 8") |
| Safe area, inset | `max(0.5, border inset)` ×3 in `video_settings.py:263,293,340`; `max(0.3, …)` in template_kit; `look_renderer.safe_area()`; probe margin 0.3 | a SAFE AREA line with the **inset and top only** |
| Brand-mark band | `video_settings.BRAND` + `content_top()` = y 3.0 | "below y = 3.0" in the brief |
| Subtitle band | `elements.json caption_position.reserve` (0.14 → y −2.88), computed separately in `look_renderer.safe_area` and `layout_probe.py:105-111` | **nothing**: CG tells the builder to use a y_min the brief never gives |
| Zones | **prompt text only**, in three versions: standards.md (lower case), D2 + SVP rule 5 (TOP_STRIP 0.80, MAIN_CANVAS −0.10, SIDE_PANEL 0.62, "only allowed"), CP L1 (TITLE_ZONE 0.75, MAIN ORIGIN, LEFT 0.5) | hand-computed `FX/FY` vectors in every scene |
| Type scale | `elements.json typography` (5 variants: title, heading, body, label, caption, math; line spacing) | sizes in the brief; `FS_*` hand-coded |
| Colours | `video_settings.ROLES` + mode tones; brief as hex | `TPL_*` hand-coded; the "SYMBOL COLORS" block is never produced |
| Spacing, strokes, dots | prompt tables only (CG 5.2) | hand-coded |
| Screen budget | prose "≤ 2 text blocks + 1 diagram" (standards, CP L9, SVP, P-B7); "text block" and "diagram" are undefined | critic only |
| Transitions | `ClipPlan.transition_out` (cut, fade, crossfade ≤ 0.3 s), `SceneTransition`; applied by ffmpeg | plan field |
| Helpers | `template_kit.py` (`text(style)`, `color(role)`, `fit`, `safe_area`, `lint`, `_check_safe_area`) **unused**; `look_renderer.text/maths` (with the Pango spacing fix) **not importable** by scene code (`ALLOWED_IMPORTS` = manim and stdlib) | none: only `self.beat()` and `self.content()` |

### Problems
**Conflicts:**
- **Title placement:** TOP_STRIP at y 3.2 (CG) and `to_edge(UP)` (CG:125) both cross the brand band (content_top
  3.0), and nothing checks that band.
- **Zones:** three vocabularies with different fractions, two of them "the only ones allowed".
- **Margins:** 0.5 is the rule (standards, P-B7, the brief); 0.3 is what's enforced (probe, template_kit).
- **Splits:** standards has left_half/right_half and the outline rule VP12 asks for side-by-side comparisons, but D2 has
  only a right-hand SIDE_PANEL.
- **Formula hold:** ≥ 2 s (CP P8) vs ≥ 0.8 s (standards).
- **Scene end:** faded out (standards, transitions.md, V-B3) vs "HoldFinal / objects kept" (OS:160-165) and a summary
  final frame (V-X3).
- **Beats:** "optional" (CP P6) vs the `BEAT_NOT_MARKED` gate.
- **Colour roles that don't exist:** TPL.stroke, grid, highlight (CP C6, C7, A1).
- **Wrong examples:** the critique-protocol example uses sizes 24/28 and "YELLOW"; examples hard-code sizes (44,
  40/60/32), `x_length=6`, `buff=0.15`.
- **Name collision:** "TRANSITION OUT" means prose about objects in CS field 9, and an ffmpeg style in
  `transition_out`.
- **Fade vs continuing objects:** a `fade` fades objects that continue across the cut, which P-G3 forbids.

**Duplicated rules:**
- edge margin: 5 places
- screen budget: 4
- zone lists: 5
- lead-in and hold: 6
- "never set the background": 6
- "one role per symbol": 6
- VP1-VP15 copied into all 8 outline files

**No standard at all:**
- flowcharts and processes (node size, spacing, direction, maximum nodes, connectors)
- zone widths and heights
- axes ranges and tick labels
- aligning multi-line equations
- how long a title stays (per scene or per clip; the title/formula swap)
- captions vs burned-in subtitles
- scale consistency across scenes
- maximum text width
- padding between zones
- a z-order policy for content

**Validation gaps.** The probe checks:
- text-on-text overlap (> 0.15 of the smaller box)
- a 0.3 margin
- the subtitle band (bottom only)
- tiny text (only top-level text objects, so text inside a VGroup is missed)

Nothing checks:
- the brand band
- shapes over text
- the screen budget
- zone placement
- line length
- the inset beyond 0.3
- literal colours or sizes in code

K1-K14 and X1-X12 contain no layout checks, so layout is judged only by the probe and the critics (P-B7, V-B5).

---

## 2. Proposed architecture: one layout source, three consumers
One `layout(look)` function, in Python, computes everything geometric from the chosen template. It reaches each stage
through channels that already exist:
- **Planner:** gets the zone names, patterns and limits.
- **Builder:** gets helpers that place things correctly by construction.
- **Probe and critics:** check against the same numbers.

```
template look (elements.json) ──► video_settings.layout(look) ──┬─► drawing() JSON → TEXT_2_SHORTS_LOOK
                                                                 │      ├─► scene_harness: self.zone/fit/title/… helpers
                                                                 │      └─► layout_probe: zone, band, budget checks
                                                                 ├─► brief(): full SAFE AREA + zone table (planner + builder)
                                                                 └─► export: R/layout-standards.md (generated, like outline refs)
```

**What `layout(look)` holds** (all in frame units, derived; nothing typed into prompts):
- `frame`: width, height, aspect.
- `safe`: x/y min and max = frame − effective inset (one inset rule, replacing 0.5 vs 0.3), top = below the brand band,
  bottom = above the subtitle band when subtitles are bottom-anchored. The band comes from max lines × line height + edge
  offset (also fixes F50).
- `zones`: named **boxes** (x0, y0, x1, y1) plus an anchor, cut from `safe`: TITLE, MAIN, SIDE (right), LEFT and RIGHT
  (halves, for comparisons), CAPTION (above the subtitle band), FULL. With a side panel MAIN narrows; with no title it
  grows. That replaces the three vocabularies with one.
- `type`: sizes by style (title, heading, body, label, caption, math), line spacing, the maximum characters per line for
  each zone width, and the minimum readable size.
- `space`: the gap ladder (tight / normal / loose = SMALL / MED_SMALL / MED_LARGE_BUFF), stroke widths, dot radii, and
  arrow buff.
- `budget`: per pattern, the text blocks and diagrams allowed on screen (definitions: a text block = one Text/MarkupText
  group in one zone; a diagram = one group in MAIN).
- `z`: backdrop < content < highlights < captions < subtitles < brand (the existing −100/400/500 extended to content
  layers).
- `timing` (from config, already single-sourced): lead-in, end hold, minimum hold for text and for formulas.

### Builder helpers (on `self`, so the import ban stays)
The harness already injects `self.beat()` and `self.content()`. The plan is to add a small set by **promoting existing
code** (template_kit's `fit`, `safe_area` and `text(style)`; look_renderer's `text`/`maths` with the Pango fix):
- `self.zone(name)` → the box; `self.place(mob, zone, align="center")`; `self.fit(mob, zone)`, which scales down only,
  never up past the type size.
- `self.text(content, style)` and `self.math(tex, style="math")`: the template's font, size and colour role, with the
  kerning fix.
- `self.title(text)`: TITLE zone, below the brand band. `self.caption(text)`: CAPTION zone, above the subtitles.
- `self.label(target, text, side)`: `next_to` with the label size and normal gap.
- `self.flow(nodes, direction="right", max_per_row=4)`: rounded nodes, equal spacing, arrows with the standard buff;
  wraps to a second row.
- `self.axes(zone, x_range, y_range, labels=…)`: axes sized to the zone, label size for ticks and axis labels.
- `self.derivation(lines, zone)`: an equation chain aligned on `=`, sized to the zone.

That's seven to nine helpers, each a few lines over Manim. No new framework: they're methods on the harness scene the
builder already subclasses.

### Global rules vs content-specific rules
**Global** (every scene, enforced): the safe area with both bands; one zone vocabulary; the type scale and minimum size;
colour roles only (no literal colours, sizes or coordinates in scene code); spacing ladder; z policy; no overlap of
text with anything; nothing outside its declared zone; the screen budget; lead-in, hold and minimum readable time;
empty frame at scene start; carried objects never faded by a transition.

**Content patterns** (each clip picks one; the planner names it, the builder's helpers implement it, the probe checks
its budget):
| Pattern | Zones used | Limits |
|---|---|---|
| TITLE_CARD | TITLE (+ MAIN subtitle line) | 1 heading, ≤ 1 line under it |
| FOCUS | MAIN (+ CAPTION) | 1 diagram, ≤ 1 text block |
| EXPLAIN | MAIN + SIDE | 1 diagram + ≤ 2 text/formula blocks in SIDE |
| COMPARE | LEFT + RIGHT (+ TITLE) | 2 parallel diagrams at the **same scale**, labels matched |
| PROCESS / FLOW | MAIN | ≤ 4 nodes per row, ≤ 2 rows, one direction, equal gaps |
| GRAPH | MAIN (axes) + SIDE or CAPTION | 1 axes, ≤ 2 curves, ≤ 3 annotations |
| DERIVATION | SIDE or MAIN | ≤ 4 aligned lines on screen; older lines fade or move up |
| SUMMARY | MAIN | end card; ≤ 3 items; then fade to empty (or HoldFinal, see decision 4) |

Patterns adapt by geometry, not by new rules:
- zones are recomputed for each template (inset, subtitles on or off, caption position)
- `fit` scales content down to its zone
- a COMPARE scene keeps both sides at one scale
- an object recalled in a later scene keeps its scale (D19 extended with "scale")

A portrait aspect, if ever wanted, is just another set of zone boxes from the same function.

---

## 3. Decisions needed before building (conflicts the audit found)
1. **Titles:** one per scene, held through the scene (recommended), or per clip? And when a running formula takes over
   the top: TITLE zone, or a SIDE "formula home"? *Recommended: the title stays per scene; formulas live in SIDE (or
   MAIN for a DERIVATION).*
2. **Split layouts:** adopt LEFT/RIGHT halves for COMPARE (meets VP12) alongside the right SIDE panel. *Recommended:
   yes.*
3. **Formula hold:** ≥ 2 s (CP P8) or ≥ 0.8 s (standards)? *Recommended: text 0.8 s, formulas 2 s, both from config.*
4. **Scene end:** always fade to empty (current V-B3), or allow HoldFinal when the next scene opens on that picture?
   *Recommended: fade to empty; the next scene rebuilds the picture (current transition_in rule).*
5. **Fade transitions between clips:** allowed only when no object carries over (else a cut). *Recommended: yes,
   checked by the plan validator.*
6. **Margin:** one effective inset (0.5) for both rule and gate. *Recommended: yes.*

---

### Decided (user, 2026-12-02)
| # | Decision | What it means in the build |
|---|---|---|
| 1 | **One title per scene**, held through the scene | `self.title()` once per scene, in clip 1; the TITLE zone stays reserved for the scene. Running formulas live in SIDE (MAIN for a DERIVATION): recommendation applied, since this part wasn't answered. |
| 2 | **LEFT / RIGHT halves**: yes | zones LEFT and RIGHT for COMPARE, alongside SIDE |
| 3 | **Holds depend on the visuals** | no fixed global hold. `layout()` gives a **minimum reading time** per element from its content: text by word count at a reading rate, a formula by its symbol count, a diagram by its part count. The planner sets each hold at or above that minimum to suit the visual. The validator and critics check the minimum only. CP P8 (2 s) and standards (0.8 s) become this rule. |
| 4 | **Scenes fade to empty, then a transition** ("we've explored this → now this") | scene end = fade to empty (V-B3 stays). A new pattern **BRIDGE** opens each scene after s01: a short card naming the topic just covered and the one starting (a route or breadcrumb built from the script's scene titles, like s01's route row), timed to the narration's `bridge_in`, then cleared for the scene. Replaces OS's "HoldFinal". |
| 5 | Fades between clips (not answered) | recommendation applied: `fade` / `crossfade` only when no object carries over; otherwise a cut (plan validator) |
| 6 | **Margin presets** (minimal, standard, …) | `layout()` offers presets, e.g. minimal 0.3 · standard 0.5 · comfortable 0.75 units. The template chooses one (replacing `max(0.5, border inset)`), and the rule, the brief, the harness and the probe all read the chosen preset. |

## 4. Files and components to change
**New** (kept small, reusing what exists):
| New | Purpose | Built from |
|---|---|---|
| `video_settings.layout(look)` (+ tests) | the single source of the layout numbers | `content_top`, `safe_area` maths, `elements.json` typography, template_kit numbers |
| harness helpers (§2) | place things correctly by construction | `template_kit.fit/safe_area/text`, `look_renderer.text/maths` |
| `R/layout-standards.md`, **generated** | the one human-readable standard: zones, patterns, sizes, budget, spacing | exported from `layout()` + patterns, the way `outline-*.md` are generated from `approaches.py` |
| probe checks `IN_BRAND_BAND`, `OUTSIDE_ZONE`, `OVER_BUDGET`, `TEXT_TOO_WIDE`, `COVERS_TEXT` (shape over text), `TINY_TEXT` inside groups | the gate measures what the standard says | `layout_probe.py`'s existing finding format |
| static lint: literal colour, size or coordinate in scene code (WARN → ERROR later) | "roles and helpers only" | `template_kit.lint` rules, moved into `validate_manim_code.py` |
| plan field `ClipPlan.layout = {pattern, zones: {object: zone}}` | the planner's choice, machine-checkable | extends `ContinuityState.object_positions` |

**Change, by stage:**
| Stage | Files | Change |
|---|---|---|
| Template | `backend/templates/video_settings.py` (`brief`, `drawing`, BRAND, inset ×3), `templates/look_renderer.py` (`safe_area`, subtitle edge), `template_kit/elements.json` (reserve, `avoid_content`) | brief prints the full safe area + zone table; `drawing()` carries `layout`; one inset rule; subtitle band from line count |
| Planner | `R/visual-director-system.md` (D2 zones, D5, D8, D12, D19), `R/scene-visual-planning.md` (rules 5, 6, budget), `R/visual-director-output-spec.md` and `visual-director-clip-spec.md` (LAYOUT_PLAN, TRANSITION OUT naming, K-checks), `backend/app/workflow/visual_director.py` (clip task: pattern + zones of the previous exit) | zones and budget point to layout-standards; each clip names a pattern; add K-checks: budget, zones, carried objects vs fade |
| Builder | `R/codegen-system.md` (5.2 tokens and 5.3 zones → helpers; X-checks), `M/manim-construction-patterns.md` (L1, L9, C6/C7/A1 roles, P6 beats, P8 hold, examples), `M/manim-vocabulary.md` (`Title` advice, hard-coded sizes), `M/manim-common-mistakes.md`, `agents/scene-builder.md`, `backend/tools/scene_harness.py`, `backend/tools/validate_manim_code.py` | use helpers, never hand-computed zones; delete the duplicated tables; fix wrong roles and examples; X-check: "layout via helpers; probe clean" |
| Checks | `backend/tools/layout_probe.py`, `backend/tools/scene_gates.py` (pass the look's margin), `backend/app/workflow/validation.py` (`clip_problems`: pattern, zones, budget, fade-vs-carry) | new codes; plan validator for layout fields |
| Critics | `agents/plan-critic.md` (P-B7, P-G2/4), `agents/video-critic.md` (V-B5, V-G4), `R/critique-protocol.md` (the wrong example), `R/standards.md` | criteria cite layout-standards; the video critic receives the probe's layout findings and judges what the probe cannot (hierarchy, balance, legibility) |
| Shared | `R/standards.md`, `R/transitions.md`, outline VP rules (`prompts/script_prompts/_shared.py`) | standards.md keeps style and voice, with layout moved out; VP12 points to COMPARE |
| Tidy (same pass) | duplicate `luminance`, `contrast`, `background_colour`; the two `look_renderer.py` copies (add a test that they match); dead portrait code (keep, or delete with decision); `ScenePlan.color_roles` says "Manim constant" but the brief sends hex | small fixes so there's one copy of each |

---

## 5. Implementation sequence and dependencies
| Step | Work | Depends on | Size |
|---|---|---|---|
| 0 | The user decides §3 (1-6) | — | — |
| 1 | `layout(look)` + tests; `drawing()` carries it; `brief()` prints the full safe area + zones; one inset; subtitle band from line count | 0 | S-M |
| 2 | Harness helpers (promote template_kit and look_renderer code) + a render test per helper | 1 | M |
| 3 | Generate `R/layout-standards.md` from `layout()` + the pattern table; a test that it's current | 1 | S |
| 4 | Rewrite the prompt references to point at layout-standards and the helpers; remove duplicates; fix the conflicts and wrong examples; planner names a pattern per clip | 2, 3 | M |
| 5 | `ClipPlan.layout` + plan validator (zone names, budget, fade-vs-carry) + K-checks | 3 | S-M |
| 6 | Probe: new codes, the look's margin, text-in-groups; static lint (WARN first) | 1, 2 | M |
| 7 | Critics: P-B7 / V-B5 cite the standard; the video critic gets probe findings | 4, 6 | S |
| 8 | Correction loop wiring (§6) | 5, 6 | S |
| 9 | Golden scenes: one per pattern, rendered and probed in tests; re-probe the Fourier s01-s07 code to measure findings; lint → ERROR once clean | 2, 6 | M |

Steps 1–3 fix the live bugs (the missing subtitle band and the title crossing the brand band) and can ship alone.

---

## 6. Validation and the self-correcting loop
| Stage | Self-check (generator) | Automatic gate | Review | Correction |
|---|---|---|---|---|
| Plan, per clip | K-checks: pattern named, every object has a zone from the list, budget for the pattern, carried objects vs `transition_out` | `clip_problems`: zone names, budget, fade-vs-carry, entry = previous exit | plan-critic P-B7 (cites layout-standards), P-G2/4 | refactor gets **all** findings; re-runs the K-checks on the touched clips (iterative-refinement #1) |
| Code | X-check: helpers only, no literal colour, size or coordinate; `./check probe` until clean | static lint; probe: OUT_OF_FRAME (look margin), IN_BRAND_BAND, IN_SUBTITLE_BAND, OUTSIDE_ZONE, OVERLAP and COVERS_TEXT, OVER_BUDGET, TEXT_TOO_WIDE, TINY_TEXT (in groups) | — | the builder fixes each finding with the helper the finding names; same finding twice → change construction (existing rule); rebuild tasks carry the last probe findings |
| Video | — | the probe report attached to the preview | video-critic V-B5 / V-G4 judges hierarchy, balance and legibility, with the probe report as evidence | sync → audio-refactorer; layout → rebuild with the issue + probe evidence; re-critique (code hash makes it stale, F70) |
| Any loop at its cap | — | — | — | ask the user then (accept / hint / one more round), not only at approval (iterative-refinement #2) |

**Expected outcomes, measurable on the next run:**
- 0 probe ERRORs at `accept` in the first build for ≥ 80 % of clips (the Fourier run needed rebuilds for the subtitle
  band in s02, s03, s04 and s05)
- 0 brand-band or subtitle-band collisions
- no literal colours or sizes in scene code
- every clip has a valid pattern
- critic layout issues (P-B7, V-B5) down to ≤ 1 per scene
- equal-scale comparisons
- titles in the same place in every scene

---

## 7. What this deliberately doesn't do
- No new layout engine or constraint solver: zones are boxes and helpers place things in them.
- No per-video layout configuration in the UI: the template already varies inset, type and subtitles, and the zones follow.
- No new agent: the existing planner, builder, probe and critics use one standard.

## Status (2026-12-02, branch `layout-standards`, not pushed)
| Step | Commit | Result |
|---|---|---|
| 1 Layout source | 1779fb4 | `video_settings.layout()`; margin element (minimal 0.3 / standard 0.5 / comfortable 0.75); subtitle band measured from the style; brief gives the whole safe area + zones |
| 2 Helpers | ac3e610 | `self.zone/place/fit/text/math/title/caption/label/flow/axes/derivation/bridge` in the harness |
| 3 Reference | 21f74bf | `references/layout-standards.md` generated (LG1-LG10, zones, patterns, type, spacing, reading time, helpers) |
| 4 Prompts | ac2b21b | one zone vocabulary everywhere; decisions applied (title per scene, BRIDGE, fade rule, reading time); audit fixes |
| 5 Plan schema + validator | a87449f | `ClipPlan.layout`; `layout_problems` (pattern, zones, BRIDGE from s02, no fade with carry-over) |
| 6 Probe + lint | 7dab633 | margin from the template, `IN_BRAND_BAND`, `TINY_TEXT` inside groups; lint WARNs for literal colours, sizes, frame positions, coordinates |
| 7-8 Critics + loop | c9bd1fa | critics cite the standard; rebuilds get the last check findings; writers get every error; planner refactors re-run K1-K14 |
| 9 Golden scenes + measurement | (this commit) | one clip per pattern renders through the harness with no probe error at the smallest and largest type; the Fourier scenes, built before the standard, would need rebuilds (see below) |

**Measured on the Fourier run's scenes** (probe ERROR events, one per snapshot; lint WARNs): s01 none · s02 subtitle band 6 ·
s03 subtitle band 10 · s04 outside the safe area 728, subtitle band 110 · s05 outside 23 · s06 outside 308, Faraday mark
band 91, subtitle band 115 · s07 outside 93, subtitle band 2; every scene uses to_edge or frame maths (1-9 each).
Causes: the band now reserves the template's two-line subtitles (the old reserve was too small, so videos forced one
line), the double border makes the margin 0.55, s06 had content in the mark's band nothing checked, and every scene
placed things by hand. New runs use the helpers.

**Open:** lint WARN → ERROR once new scenes are clean; asking the user at a critique loop's cap (iterative-refinement
review item 2); zone membership, pattern budget and shapes over text are judged by X13, the validator and the critics,
not the probe (no reliable signal); helper duplicates (`luminance` etc.) stay, because `look_renderer` runs alone in the
render sandbox.
