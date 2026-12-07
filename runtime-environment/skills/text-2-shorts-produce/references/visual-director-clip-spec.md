# Task: plan clip __CLIP_ID__ (clip __CLIP_INDEX__ of scene __SCENE_ID__)

The scene skeleton is written: its sections in `execution_plan` and every clip's words, objective, `entry` and `exit`. Plan **this clip only**.

1. In `scenes/__SCENE_ID__/plan.json`'s `execution_plan`, write the clip's block body under its header line `CLIP __CLIP_INDEX__ | …` inside <CLIP_SEQUENCE>: the 9 fields below. Leave every other clip's block and every other section as it is, except new rows in OBJECT_REGISTRY (and COLOR_MAP) for objects this clip introduces.
2. In this clip's entry of `clips`, fill `visual_intent`, `beats` (one per narration phrase that changes the picture), `ssml` (references/audio-ssml.md), and `on_screen_math`, `sound_effects` when used, from the block (references/scene-visual-planning.md).
3. Set `transition_out`, how this clip gives way to the next (references/transitions.md): `{"style": "cut"}` when the next clip carries the same objects on, `fade` or `crossfade` with `seconds` at most 0.3 only where the layout or idea changes. The last clip of the scene stays a cut.

Keep `narration`, `entry` and `exit` as the skeleton set them. If this clip cannot end on its `exit`, change the `exit` and say so: the next clip is then planned again.

Rules:
- Events run in order with no gaps: every moment of the clip's span (its header's t= start to end, scene time) belongs to an event or a HOLD (D13).
- Event IDs are `[clip.number]`, e.g. `[3.07]`, numbered in time order.
- Every object named is in OBJECT_REGISTRY (D6). No forbidden phrases (D10).

The block (its header line is already there):

```text
==============================================================================
CLIP [N]  |  t=[start]s -> t=[end]s  |  Duration: [D]s  |  "[Clip title]"
==============================================================================
```

Each clip has these **9 fields**, in this order.

**1. KEY IDEA**
One sentence: what the viewer understands by the end of this clip (D17).

**2. SPEECH**
The words spoken in this clip, split into timed phrases (D16):
```text
t=[a]-[b]s  "[phrase]"          (verbatim from NARRATION, or "(estimated)")
```

**3. EVENT TIMELINE**
Every change in this clip, as atomic events in time order (D15). Format:
```text
[N.nn] t=[a]-[b]s ([D]s) | TYPE | VAR_NAME     (PARALLEL WITH [N.mm])
  what   : the one change, in plain words
  how    : Manim call, run_time, rate_func
  motion : which part shows or moves first and last; stroke before fill;
           path, pivot and direction; speed profile; overshoot or
           settle; what stays still meanwhile; what is in front
  where  : zone or anchor (start -> end, if it moves)
  look   : appearance during and after the change
  speech : "words spoken during this span" | (silence)
  why    : what this event shows, linked to the KEY IDEA
  Q1-Q4  : only if run_time >= 1.5 s (D11): one clause per quarter
  before/after : only for EMPHASIS: the state just before and just after
```
TYPE is one of ENTER, MOVE, TRANSFORM, UPDATE, EMPHASIS, EXIT, HOLD, CAMERA. A HOLD event lists everything visible and still, and why the viewer needs this pause; never "for pacing".

**4. OBJECT STATES**
For every object this clip touches: its state at the start of the clip and at the end (exists or not, opacity, scale, relative position, what it is in front of).

**5. INSTANCE BREAKDOWN**
For collections (D12): each instance or wave, with its order, offset, position relative to neighbors, and whether it supports the scene's pattern. Otherwise `N/A, no collections in this clip.`

**6. STYLE NOTES**
The clip's motion feel: snappy (`rush_into`), natural (`smooth`) or mechanical (`linear`), with the reason; any stagger and its lag_ratio; any ValueTracker or updater and what it drives (dt-based, D14). Shaped easings are written `rate_functions.ease_out_bounce` (vocabulary 11.3).

**7. MANIM COMPONENTS**
```text
Objects  : [class names]
Anims    : [animation names]
Wrappers : AnimationGroup | Succession | LaggedStart | none
Updaters : [always_redraw / add_updater / always_rotate] | none
```

**8. FRAME SNAPSHOT**
The screen at the clip's last moment, zone by zone, listing every visible object and its look in a few words (D18). Unused zones: `empty`.

**9. TRANSITION OUT**
One sentence: which objects stay for the next clip, which were removed, and by which event.

### Example clip (gradient descent; shows the format, not your content)

```text
==============================================================================
CLIP 2  |  t=6.0s -> t=14.0s  |  Duration: 8.0s  |  "The loss curve and a first step"
==============================================================================

1. KEY IDEA
The ball's height on the curve is the loss, and stepping downhill lowers it.

2. SPEECH
t=6.0-8.2   "Here is the loss for every possible weight."
t=8.2-11.0  "We start with a guess, high on the left side."
t=11.0-14.0 "Then we take a step downhill, along the slope."

3. EVENT TIMELINE
[2.01] t=6.0-7.0s (1.0s) | ENTER | loss_axes
  what   : the two axes are drawn
  how    : Create(loss_axes), run_time=1.0s, rate_func=smooth
  motion : the horizontal axis draws from its left end to its right end,
           then the vertical axis draws upward from the origin; tick
           marks appear as each axis passes them
  where  : MAIN_NARROW, self.axes(...): origin toward the lower left
  look   : THIN stroke, TPL.dim; ticks, no numbers
  speech : "Here is the loss"
  why    : sets up the space where every weight has a loss

[2.02] t=6.6-7.2s (0.6s) | ENTER | w_label   (PARALLEL WITH [2.01])
  what   : the label 'w' writes in
  how    : Write(w_label), run_time=0.6s, rate_func=smooth
  motion : strokes draw left to right
  where  : just right of the horizontal axis's right end
  look   : CAPTION, TPL.text
  speech : "for every"
  why    : names the horizontal axis as the weight

[2.03] t=6.8-7.4s (0.6s) | ENTER | loss_label   (PARALLEL WITH [2.01])
  what   : the label 'loss' writes in
  how    : Write(loss_label), run_time=0.6s, rate_func=smooth
  motion : strokes draw left to right
  where  : just above the vertical axis's top end
  look   : CAPTION, TPL.text
  speech : "for every"
  why    : names the vertical axis as the loss

[2.04] t=7.4-8.2s (0.8s) | ENTER | loss_curve
  what   : the U-shaped loss curve is drawn
  how    : Create(loss_curve), run_time=0.8s, rate_func=smooth
  motion : draws from its upper-left end, down through its lowest point,
           up to its upper-right end; the axes stay still behind it
  where  : over loss_axes, lowest point above the horizontal axis's middle
  look   : THICK stroke, TPL.accent, no fill
  speech : "possible weight."
  why    : shows that the loss depends on the weight and has one lowest point

[2.05] t=8.2-8.8s (0.6s) | ENTER | ball
  what   : the ball pops onto the curve's left arm
  how    : GrowFromCenter(ball), run_time=0.6s,
           rate_func=rate_functions.ease_out_back
  motion : grows from a point, slightly overshoots its size, settles
  where  : on loss_curve, high on the left arm
  look   : Dot, MEDIUM, fill TPL.focus at full opacity; in front of
           loss_curve
  speech : "We start with a guess,"
  why    : the starting guess has a high loss

[2.06] t=8.8-9.6s (0.8s) | ENTER | w_marker
  what   : a dashed line drops from the ball to the horizontal axis
  how    : Create(w_marker), run_time=0.8s, rate_func=linear
  motion : draws downward from the ball; later redrawn every frame with
           always_redraw so it follows the ball
  where  : vertical, from ball to the horizontal axis
  look   : DashedLine, HAIRLINE, TPL.dim
  speech : "high on the"
  why    : connects the ball to its weight value

[2.07] t=9.6-11.0s (1.4s) | HOLD | (scene)
  what   : nothing moves
  look   : loss_axes, both labels, loss_curve, ball and w_marker visible
           and still
  speech : "left side."
  why    : gives the viewer time to see how high the start is

[2.08] t=11.0-11.6s (0.6s) | ENTER | slope_arrow
  what   : an arrow grows from the ball, pointing down the left arm
  how    : GrowArrow(slope_arrow), run_time=0.6s, rate_func=smooth
  motion : extends from its tail at the ball to its tip further down the curve
  where  : along the curve's tangent at the ball, pointing toward the bottom
  look   : Arrow, THIN, TPL.text, buff=0
  speech : "Then we take a step"
  why    : shows the downhill direction at the current point

[2.09] t=11.6-13.4s (1.8s) | MOVE | ball
  what   : the ball slides down the left arm to a lower point
  how    : MoveAlongPath(ball, step_path), run_time=1.8s, rate_func=smooth
           (step_path: the stretch of loss_curve between the two
           positions; declared in OBJECT_REGISTRY)
  motion : follows the curve itself, not a straight line; w_marker
           follows through its always_redraw; slope_arrow stays fixed
           where it was drawn
  where  : from high on the left arm to about halfway down it
  look   : unchanged
  speech : "downhill, along the slope."
  why    : stepping in the slope's direction lowers the loss
  Q1     : the ball starts slowly, still near its start
  Q2     : it speeds up and passes the tip of slope_arrow
  Q3     : it slows down, clearly lower than it started
  Q4     : it settles about halfway down the left arm

[2.10] t=13.4-13.8s (0.4s) | EXIT | slope_arrow
  what   : the arrow fades out
  how    : FadeOut(slope_arrow), run_time=0.4s
  motion : fades evenly; nothing else moves
  where  : in place
  look   : fades to fully transparent
  speech : (silence)
  why    : clears the old direction before the next step

[2.11] t=13.8-14.0s (0.2s) | HOLD | (scene)
  what   : nothing moves
  look   : loss_axes, labels, loss_curve, ball (lower), w_marker visible
  speech : (silence)
  why    : lets the new, lower position register

4. OBJECT STATES
loss_axes   : start none          | end visible, still
loss_curve  : start none          | end visible, still
ball        : start none          | end halfway down the left arm
w_marker    : start none          | end visible, following ball
slope_arrow : start none          | end removed at [2.10]

5. INSTANCE BREAKDOWN
N/A, no collections in this clip.

6. STYLE NOTES
Natural feel: smooth on all draws and the slide; ease_out_back gives the
ball a small pop on arrival. w_marker uses always_redraw (no per-frame
steps).

7. MANIM COMPONENTS
Objects  : Axes, Text, ParametricFunction, Dot, DashedLine, Arrow
Anims    : Create, Write, GrowFromCenter, GrowArrow, MoveAlongPath, FadeOut
Wrappers : AnimationGroup ([2.01] with [2.02], [2.03])
Updaters : always_redraw (w_marker)

8. FRAME SNAPSHOT (pattern GRAPH)
TITLE       : scene_title (held from Clip 1)
MAIN_NARROW : axes (TPL.dim) with labels; U-curve (TPL.accent); ball
              (TPL.focus) halfway down the left arm; dashed marker
              from ball to axis
SIDE        : empty
CAPTION     : empty

9. TRANSITION OUT
Everything visible stays for Clip 3; only slope_arrow was removed, at [2.10].
```

## Checks before you output

| # | Check | Fix if it fails |
|---|---|---|
| K1 | Every VAR_NAME used is in OBJECT_REGISTRY (D6) | Rename the use, or add the row to OBJECT_REGISTRY |
| K3 | Events cover the clip's span with no gap (D13) | Add or adjust HOLD events |
| K4 | The clip has all 9 fields | Add the missing field |
| K5 | Every event has what, how, motion, where, look, speech and why (D15) | Fill the missing line |
| K6 | Every event changes one object, or one listed wave (D15) | Split the event |
| K7 | All the clip's words appear in SPEECH and in the events' speech lines, in order (D16) | Realign speech to events |
| K10 | No forbidden phrase (D10); Q1-Q4 on every event >= 1.5 s (D11); collections broken down (D12) | Expand the event |
| K14 | OBJECT STATES "start" is the clip's `entry`, "end" is its `exit`; TRANSITION OUT agrees with `transition_out` (fade only when nothing carries over); every object has a zone of the clip's pattern; holds ≥ the minimum reading time | Fix the states, the transition or the layout |
