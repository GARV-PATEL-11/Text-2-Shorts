# Task: Scene Execution Plan for __SCENE_ID__

Write the **scene skeleton** of the Scene Execution Plan for scene **__SCENE_ID__**, lasting **__TARGET_DURATION__ s**: every section below, with CLIP_SEQUENCE holding only one header line per clip.

Write the sections below into the `execution_plan` text of `scenes/__SCENE_ID__/plan.json`, **in this order**, each wrapped in its exact XML tag (for example `<SCENE_OVERVIEW> ... </SCENE_OVERVIEW>`). A missing section fails `text-2-shorts validate . plan`. The text holds only the plan: no preamble, no closing remarks. Then derive the plan.json scene fields and each clip's skeleton fields from it (references/scene-visual-planning.md).

How the plan is built:
- The scene is split into **clips** of 4-20 s of narration each (hard maximum 30 s; 2-6 clips, at most 8; rule D0). Each clip becomes one pipeline clip with its own code, audio and checks.
- Each clip is a **time-ordered list of atomic events** (D15). Each event records one change, how it happens, where it happens, what it looks like, and the words being spoken.
- Read in order, the events form a second-by-second log of the whole scene.

---

## <SCENE_OVERVIEW>

```text
Scene ID     : __SCENE_ID__
Title        : [scene title]
Duration     : __TARGET_DURATION__s
Scene Type   : Scene | MovingCameraScene | ZoomedScene | ThreeDScene
               (must match rule V4: camera moves need MovingCameraScene,
               any 3D object needs ThreeDScene)
Clip Count   : [number of clips]
Key Ideas    : [numbered list, one sentence each: what the viewer should
                understand by the end of this scene, in teaching order]
Visual Arc   : [4-6 sentences, in order:
                1. the empty canvas at t=0
                2. the major visual beats, in sequence
                3. the main reveal or animation event
                4. what the final frame shows
                Describe what the viewer sees, not what the math means.]
Screen Start : Empty canvas.
Screen End   : [one sentence: everything visible in the last frame]
Clip Map     : [clip -> key idea -> talking point(s), e.g.
                Clip 1 -> idea 1 -> point 1]
```

## <INPUTS_USED>

```text
Template     : [the TPL roles this scene uses; background: the
               harness draws the template's backdrop (rule C8)]
Narration    : given without timestamps; phrase timings estimated at
               the script's speaking rate
Assets       : [image or SVG files used, or "none"]
Packages     : [non-default LaTeX packages needed (rule T6), or "none"]
```

## <LAYOUT_PLAN>

Which zone holds what, and when, and each clip's pattern (references/layout-standards.md). One line per zone the
scene uses.

```text
PATTERNS    : Clip 1 TITLE_CARD · Clip 2 GRAPH · Clip 3 GRAPH · Clip 4 EXPLAIN
ZONE        | holds                          | from -> to
TITLE       | scene_title                    | Clip 1 -> end
MAIN_NARROW | loss_axes, loss_curve, ball    | Clip 2 -> end
SIDE        | update_rule (MathTex)          | Clip 4 -> end
CAPTION     | (unused)                       | -
```

Two objects may share a zone only if the plan says how they are arranged within it (for example "update_rule sits directly below step_label").

## <CONTINUITY>

`None: this scene recalls nothing earlier.` or one line per recall from PREVIOUS_SCENES (D19):

```text
Recalled: [concept or visual] from [scene id]
Rebuilt as: [VAR_NAME], same look, color role and zone as before
Spoken cue: "[words in the narration that point back to it]"
```

## <MANIM_PRIMITIVE_SELECTION>

List every Manim name this scene uses, grouped by the category of `manim-vocabulary.md` it comes from. For each, state its use **in this scene**. Include only categories the scene uses.

```text
Format:  Name  ->  use in this scene

[SCENE CLASS]          (vocabulary PART 4)
[GEOMETRY]             (PART 5)
[GRAPHING]             (PART 6)
[TEXT AND MATH]        (PART 7)
[DATA AND GRAPHS]      (PART 8)
[MEDIA, 3D, GROUPS]    (PART 9)
[ANIMATIONS]           (PART 10)
[COMPOSITION / RATE]   (PART 11)
[CAMERA / UPDATERS]    (PART 12)
[VISUAL PATTERN]       (PART 13: name the pattern, then its building blocks)
```

## <OBJECT_REGISTRY>

One row per object, persistent or brief. The code agent declares one Python variable per row.

```text
VAR_NAME | CLASS | LOOK | ROLE | ENTERS | EXITS

VAR_NAME  snake_case Python name
CLASS     Manim class; VGroup[ClassName x N] for collections
LOOK      full appearance (D18): shape, stroke (role, token), fill (role,
          opacity), size tokens, label text and style. Never positions.
ROLE      one sentence: what it is for
ENTERS    event id and time, e.g. [2.03] t=7.0s
EXITS     event id and time, or "end"
```

Rules for rows:
- Collections of 12 or fewer instances: one row per instance (D12).
- Larger collections: one VGroup row plus a note listing each wave.
- MathTex rows show the planned split, only for terms targeted later (rule T3: separate strings or {{ }}, never substrings_to_isolate for indexing).
- Every object a clip takes over from the clip before needs a LOOK complete enough to rebuild it alone (D1, rule P4).

```text
Correct:
loss_curve | ParametricFunction via axes.plot | U-shaped curve; THICK
           stroke TPL.accent; no fill | the loss for each weight |
           [2.03] t=7.0s | end
Wrong:     color=BLUE        (Manim constant; use a TPL role)
Wrong:     font_size=40      (use TITLE / BODY / CAPTION / FORMULA)
Wrong:     move_to(CENTER)   (positions belong in events)
```

## <COLOR_MAP>

Map each TPL role this scene uses to its meaning here (D5, D7). The same concept keeps the same role across scenes (D19).

```text
TPL.<role>  ->  meaning in this scene
Background  ->  template, drawn by the harness (rule C8)
```

## <CLIP_SEQUENCE>

Write only the **skeleton** of the sequence here: one header line per clip, in order. Each clip's body (its 9 fields) is planned later, one clip per call (`plan-task . --scene __SCENE_ID__ --clip sNNcNN`), and goes under its header.

```text
CLIP [N]  |  t=[start]s -> t=[end]s  |  Duration: [D]s  |  "[Clip title]"
```

- Clips run in order with no gaps; every moment from t=0.0 to __TARGET_DURATION__ belongs to exactly one clip (D13).
- In plan.json, give each clip only its skeleton fields: `clip_id`, `index`, `objective`, `narration` (its words, verbatim), `entry`, `exit` (with `descriptions`) and `est_seconds`. Leave `visual_intent`, `beats` and `ssml` empty: the clip's own call fills them.

## <CAMERA_SCRIPT>

All CAMERA events in one log. If none: `STATIC. No camera operations in this scene.`

```text
[N.nn] | t=[a]-[b]s | framing before -> framing after | focus target |
         exact call | run_time | speed profile | purpose

Scene-class reason: [one sentence on why this scene class was chosen]
```

## <SCENE_END>

The scene's last seconds. Nothing carries into the next scene (D1).

```text
End Type     : FadeOut (every scene ends on an empty frame; the next opens with a BRIDGE)
Starts at    : t=[N]s (event [N.nn])
Duration     : [N]s (at least the 0.8 s hold of rule P7)
Objects Kept : [VAR_NAMEs visible in the last frame; plan.json's last
                clip exits empty, so FadeOut everything when the next
                scene must open on an empty canvas]
Manim Calls  : [exact final self.play(...) / self.wait(...) lines; the
                last clip ends on the hold that completes its
                its length (rules S3, P7)]
```

## <TIMING_SUMMARY>

One row per clip. Clip N's end time equals clip N+1's start time.

```text
t_start - t_end | Clip [N]: [title] | events [N.01]-[N.nn] | speech covered: yes/no

TOTAL  : [N]s
TARGET : __TARGET_DURATION__s
STATUS : OK (TOTAL equals TARGET within 0.2s)
         | OVER by [X]s: shorten a HOLD event in Clip [N]
         | UNDER by [X]s: lengthen a justified HOLD event in Clip [N]
```

## <IMPLEMENTATION_NOTES>

Notes for the code agent. Cite rule IDs from the reference files instead of restating them, so the plan and the references cannot disagree.

```text
[CRITICAL]  the scene fails or renders wrong if ignored
[WARNING]   a common mistake; the scene renders but looks wrong
[TIP]       quality or maintainability

Always include:
[CRITICAL] E5  Every Tex/MathTex string literal uses r"...".
[CRITICAL] T3  Split MathTex into parts only for terms targeted later.
[CRITICAL] S1  After Transform(A, B), keep animating A; B is not on screen.
[CRITICAL] D5  Every color is TPL.<role>; every [COLOR] entry overridden.
[WARNING]  D12 To stagger a group, use
               LaggedStart(*[FadeIn(d, shift=0.15 * UP) for d in group],
                           lag_ratio=0.15);
               FadeIn(group) reveals every member at once.
[WARNING]  T2  A spin lasting across clips uses always_rotate(mob, rate)
               and mob.clear_updaters() when it should stop. Rotating is
               one timed animation.
[WARNING]  -   SurroundingRectangle does not follow a moving target. Use
               always_redraw(lambda: SurroundingRectangle(target,
               color=TPL.<role>)) and self.remove(...) when done.
[TIP]      -   Each clip becomes one block of self.play() / self.wait()
               calls; event IDs go in code comments, e.g. # [2.09].

[Add scene-specific notes with their rule IDs here]
```

---
## Checks before you output

Run each check, fix failures, and check again.

| # | Check | Fix if it fails |
|---|---|---|
| K1 | Every VAR_NAME used anywhere is in OBJECT_REGISTRY (D6) | Add the row or rename the use |
| K2 | Every TPL role used is in COLOR_MAP and TEMPLATE_REFERENCE; no Manim color constants or hex (D5, D7) | Replace with a template role |
| K3 | The clip headers cover t=0.0 to the target with no gap; TOTAL equals TARGET within 0.2 s (D13) | Adjust the clip times |
| K8 | Every name is in vocabulary PARTS 4-12; none is banned (D3) | Replace with the listed alternative |
| K9 | No coordinates or numeric positions; only D8 tokens for sizes (D2, D8) | Rewrite with zones, anchors and tokens |
| K11 | No object from another scene is reused; every recall is rebuilt and listed in CONTINUITY (D1, D19) | Rebuild it or drop the reference |
| K12 | Scene class matches camera and 3D use (V4); every zone used is in LAYOUT_PLAN; each clip names a pattern within its budget (layout-standards.md); from s02 clip 1 is a BRIDGE | Change the scene class or update the layout |
| K13 | Every clip is 4-20 s of narration (D0); plan.json has the same clips, in order, speaking the same words; each clip's `entry` objects are the previous clip's `exit` objects | Merge or split clips; re-derive plan.json |
