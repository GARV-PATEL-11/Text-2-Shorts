"""Validators for what the session writes: brief, topics, content, outline, script, scene plans and accuracy reviews."""

from __future__ import annotations

import re
from pathlib import Path

import video_settings
from pydantic import ValidationError
from schemas.outline_models.approaches import stage_order
from schemas.outline_models.base_outline import VideoOutline
from schemas.plans import ClipPlan, ScenePlan
from schemas.requirements import Brief
from schemas.reviews import ReviewReport
from schemas.script import Script

from app import narration
from app.config import VOICE_LEAD_IN_SECONDS, WORD_BUDGET_TOLERANCE
from app.utilities import format_validation_errors
from app.workflow import visual_director
from app.workflow.artifacts import load_brief, load_outline, load_scene_plans, load_script, read_topics, spoken_text
from app.workflow.checkpoints import stage_approval_problem
from app.workflow.fingerprints import plans_fingerprint, script_fingerprint


def scene_end_problems(plan: ScenePlan) -> list[str]:
    """Each scene renders as its own Manim Scene, so no object can cross a scene boundary."""
    problems = []
    if plan.clips[0].entry.persistent_objects:
        problems.append(f"{plan.clips[0].clip_id} entry must be empty (scenes start on an empty frame)")
    if plan.clips[-1].exit.persistent_objects:
        problems.append(f"{plan.clips[-1].clip_id} exit must be empty (scenes end with everything faded out)")
    return problems


REVIEW_FILES = {"script": "script_review.json", "plan": "plan_review.json"}


def validate_brief(run: Path) -> list[str]:
    """Stage 1: brief.json holds the user's requirements."""
    try:
        Brief.model_validate_json((run / "brief.json").read_text())
    except FileNotFoundError:
        return ["brief.json does not exist"]
    except ValidationError as validation_error:
        return format_validation_errors(validation_error)
    return []


def validate_topics(run: Path) -> list[str]:
    """Stage 1: topics.md, the request-modifier's numbered topic list (references/topic-list.md)."""
    if not (run / "topics.md").exists():
        return ["topics.md does not exist"]
    lines = [line.strip() for line in (run / "topics.md").read_text().splitlines() if line.strip()]
    numbered = [re.match(r"^(\d+)\.\s+\S", line) for line in lines]
    if not lines or not all(numbered) or [int(m[1]) for m in numbered if m] != list(range(1, len(lines) + 1)):
        return ["topics.md must be a numbered list (1., 2., 3., …) with one topic per line and nothing else"]
    return []


def validate_content(run: Path) -> list[str]:
    """Stage 1: content.md, the educational text the outline is built from (raw_content): one '## <topic>' section
    per topic, in the topic list's order."""
    if not (run / "content.md").exists():
        return ["content.md does not exist"]
    text = (run / "content.md").read_text()
    headings = re.findall(r"^## (.+)$", text, re.MULTILINE)
    topics = read_topics(run)
    errors = [f"content.md has no '## {topic}' section" for topic in topics if topic not in headings]
    if not errors and [heading for heading in headings if heading in topics] != topics:
        errors.append("content.md sections must follow the topic list's order")
    sections = re.split(r"^## .+$", text, flags=re.MULTILINE)[1:]
    errors += [
        f"content.md section '{heading}' is empty" for heading, body in zip(headings, sections) if not body.strip()
    ]
    return errors


def validate_outline(run: Path) -> list[str]:
    """Stage 2: outline.json against the outline model and its approach's stages (approaches.py): every stage, in
    order, the first and last as the approach opens and closes; then 10–120 s per segment, transitions, and the
    visual-plan standard. (The segment count is the prompt's rule A1, like G3.)"""
    for stage in ("template", "requirements"):  # the outline starts from an approved look and confirmed requirements
        if problem := stage_approval_problem(run, stage):
            return [problem]
    brief = load_brief(run)
    approach = brief.approach if brief else "visual_intuition"
    try:
        outline = VideoOutline.model_validate_json((run / "outline.json").read_text())
    except FileNotFoundError:
        return ["outline.json does not exist"]
    except ValidationError as validation_error:
        return format_validation_errors(validation_error)
    segments, errors = outline.outline, []
    if [segment.scene_id for segment in segments] != list(range(1, len(segments) + 1)):
        errors.append("segment scene_id values must be 1, 2, 3, … in order")
    if order := stage_order(approach):  # custom: the writer designs its stages
        types = [segment.segment_type for segment in segments]
        ranks = [order.index(kind) if kind in order else None for kind in types]
        errors += [
            f"segment {n}: {kind} is not a stage of the {approach} approach ({' → '.join(order)})"
            for n, (kind, rank) in enumerate(zip(types, ranks), 1)
            if rank is None
        ]
        known = [rank for rank in ranks if rank is not None]
        if known != sorted(known):
            errors.append(f"segments break the {approach} order (A2): {' → '.join(order)}")
        if missing := [stage for stage in order if stage not in types]:
            errors.append(f"every stage appears at least once (A2); missing: {', '.join(missing)}")
        if types[0] != order[0] or types[-1] != order[-1]:
            errors.append(f"the video opens with {order[0]} and closes with {order[-1]} (A3)")
    for number, segment in enumerate(segments, 1):
        label = f"segment {segment.scene_id}"
        if not 10 <= segment.duration_seconds <= 120:
            errors.append(f"{label}: {segment.duration_seconds}s — every segment is 10–120 s (G2)")
        if (segment.transition_to_next is None) != (number == len(segments)):
            errors.append(f"{label}: transition_to_next is null only on the last segment (S13)")
        plan = segment.visual_plan.strip()
        sentences = [sentence for sentence in re.split(r"(?<=[.!?])\s+", plan) if sentence]
        needed = min(max(round(segment.duration_seconds * 0.7), 20), 60)
        if len(sentences) < needed:
            errors.append(f"{label}: visual_plan has {len(sentences)} sentences, needs at least {needed} (VP2)")
        if sentences and "empty canvas" not in sentences[0]:
            errors.append(f"{label}: visual_plan's first sentence describes the empty canvas (VP3)")
        if sentences and not sentences[-1].startswith("The scene ends with"):
            errors.append(f"{label}: visual_plan's last sentence must begin 'The scene ends with' (VP4)")
        if '"' in plan:
            errors.append(f"{label}: visual_plan uses double quotes; on-screen text goes in single quotes (VP5)")
    return errors


def validate_script(run: Path) -> list[str]:
    """Stage 2: script.json — every objective covered, every scene after the first bridged, each scene's narration
    sized for its duration, the whole video within ±20% of the requested length."""
    if problem := stage_approval_problem(run, "outline"):
        return [problem]
    brief = load_brief(run)
    try:
        script = Script.model_validate_json((run / "script.json").read_text())
    except FileNotFoundError:
        return ["script.json does not exist"]
    except ValidationError as validation_error:
        return format_validation_errors(validation_error)
    outline = load_outline(run)
    segment_ids = [segment.scene_id for segment in outline.outline] if outline else []
    narrated = [scene.outline_segment for scene in script.scenes if scene.outline_segment is not None]
    unmapped = [scene.scene_id for scene in script.scenes if scene.role != "index" and scene.outline_segment is None]
    mapping_errors = (
        [
            f"outline_segment: the scenes after the index must narrate outline segments {segment_ids} once each, in "
            f"order; got {narrated}" + (f" (none on {unmapped})" if unmapped else "")
        ]
        if narrated != segment_ids or unmapped
        else []
    )
    covered = {index for scene in script.scenes for index in scene.covers}
    errors = mapping_errors + [
        f"objective {index} is not covered by any scene: {objective!r}"
        for index, objective in enumerate(script.objectives, 1)
        if index not in covered
    ]
    errors += [
        f"brief objective missing from the script's objectives: {objective!r}"
        for objective in (brief.objectives if brief else [])
        if objective not in script.objectives
    ]
    for scene in script.scenes:
        budget = scene.duration_seconds * script.target_wpm / 60
        count = len([word for word in spoken_text(scene).split() if word != narration.PAUSE])
        if abs(count - budget) > WORD_BUDGET_TOLERANCE * budget:
            errors.append(
                f"{scene.scene_id} has {count} spoken words, but {scene.duration_seconds:g}s "
                f"at {script.target_wpm} wpm "
                f"needs about {budget:.0f} (±25%): rewrite the narration or change duration_seconds"
            )
    if brief and (minutes := brief.minutes):
        total, target = sum(scene.duration_seconds for scene in script.scenes), minutes * 60
        if abs(total - target) > 0.2 * target:
            errors.append(
                f"scenes total {total:g}s but the target is {target:.0f}s (±20%): "
                "rescale duration_seconds, drop or merge scenes"
            )
    return errors


def load_plan_or_problems(run: Path, scene_id: str) -> tuple[ScenePlan | None, list[str]]:
    """scenes/sNN/plan.json as a ScenePlan, or why it is not one yet (no CP1, missing, malformed)."""
    if problem := stage_approval_problem(run, "script"):
        return None, [problem]
    try:
        return ScenePlan.model_validate_json((run / "scenes" / scene_id / "plan.json").read_text()), []
    except FileNotFoundError:
        return None, [f"scenes/{scene_id}/plan.json does not exist"]
    except ValidationError as validation_error:
        return None, format_validation_errors(validation_error)


def clip_planned(plan: ScenePlan, clip: ClipPlan) -> bool:
    """The skeleton gives a clip its words, objective and boundaries; its own planning call adds what is seen (visual
    intent, beats), how it is said (SSML) and its CLIP block's body under the header line."""
    block = visual_director.clip_block(plan.execution_plan, clip.index)
    return bool(clip.visual_intent.strip() and clip.beats and clip.ssml.strip() and len(block.splitlines()) > 1)


def skeleton_problems(run: Path, scene_id: str) -> list[str]:
    """The scene pass of planning: the clips speak exactly the approved script's text for the scene; scenes after the
    first describe their opening transition; empty scene boundaries; one colour per symbol; the execution_plan's
    scene sections with one CLIP header per clip; the last clip hands over to the template's scene transition."""
    plan, problems = load_plan_or_problems(run, scene_id)
    if plan is None:
        return problems
    errors = [] if plan.scene_id == scene_id else [f"scene_id is {plan.scene_id}, expected {scene_id}"]
    if not plan.execution_plan.strip():
        errors.append(
            f"{scene_id} execution_plan is empty: run `text-2-shorts plan-task . --scene {scene_id}` and write the "
            "scene's sections of the Scene Execution Plan into plan.json first, then derive the scene fields from it"
        )
    else:
        errors += [
            f"{scene_id} execution_plan: {problem}"
            for problem in visual_director.problems(plan.execution_plan, len(plan.clips))
        ]
    script = load_script(run)
    script_scene = next((scene for scene in script.scenes if scene.scene_id == scene_id), None) if script else None
    if script_scene is None:
        errors.append(f"{scene_id} is not a scene of the approved script")
    else:
        if " ".join(" ".join(clip.narration for clip in plan.clips).split()) != spoken_text(script_scene):
            errors.append(
                f"{scene_id}: the clips' narration must be the script's spoken text for this scene (bridge_in, then "
                "narration), word for word and in order; to change what is said, edit script.json and get CP1 again"
            )
        if scene_id != "s01" and not plan.transition_in.strip():
            errors.append(
                f"{scene_id} transition_in is empty: describe how it opens from the previous scene's final image"
            )
    if plan.clips[-1].transition_out.style != "cut":
        errors.append(
            f"{plan.clips[-1].clip_id} transition_out must be a cut: the last clip hands over to the template's "
            "scene transition"
        )
    errors += scene_end_problems(plan)
    for earlier in (candidate for candidate in load_scene_plans(run) if candidate.scene_id < scene_id):
        errors += [
            f"`{symbol}` is {color} here but {earlier.color_roles[symbol]} in {earlier.scene_id}: one colour per symbol"
            for symbol, color in plan.color_roles.items()
            if earlier.color_roles.get(symbol, color) != color
        ]
    return errors


def clip_problems(run: Path, plan: ScenePlan, clip: ClipPlan) -> list[str]:
    """One clip's own planning: planned at all, entry objects described, sound effects present, SSML over exactly
    its words, and a transition into the next clip that stays inside the silent lead-in and hold."""
    if not clip_planned(plan, clip):
        return [
            (
                f"{clip.clip_id} not planned yet: run `text-2-shorts plan-task . --scene {plan.scene_id} --clip "
                f"{clip.clip_id}` and fill its CLIP block, visual_intent, beats and ssml"
            )
        ]
    errors = []
    if undescribed := [n for n in clip.entry.persistent_objects if n not in clip.entry.descriptions]:
        errors.append(
            f"{clip.clip_id} entry: add {undescribed} to entry.descriptions (type, text or LaTeX, colour) — "
            "a clip re-creates what it takes over when it runs alone"
        )
    errors += [
        f"{clip.clip_id}: sound effect {effect.file} not found (the user's own file, relative to the run)"
        for effect in clip.sound_effects
        if not (run / effect.file).is_file()
    ]
    if problems := narration.ssml_problems(clip.ssml):
        errors += [f"{clip.clip_id} ssml: {problem}" for problem in problems]
    elif [w for w in narration.ssml_words(clip.ssml) if w != narration.PAUSE] != [
        w for w in clip.narration.split() if w != narration.PAUSE
    ]:
        errors.append(f"{clip.clip_id} ssml must speak exactly the clip's narration (add tags, never change words)")
    errors += layout_problems(plan, clip)
    if clip.transition_out.style != "cut" and clip.transition_out.seconds > VOICE_LEAD_IN_SECONDS:
        errors.append(
            f"{clip.clip_id} transition_out lasts {clip.transition_out.seconds}s: at most {VOICE_LEAD_IN_SECONDS}s, "
            "so it covers only the silent lead-in and hold, never the voice"
        )
    return errors


def layout_problems(plan: ScenePlan, clip: ClipPlan) -> list[str]:
    """The clip's layout against the standard (references/layout-standards.md, from video_settings): a known pattern,
    every object in a zone the pattern uses (TITLE always: the scene's title is held), a BRIDGE opening every scene
    after s01, and no fade or crossfade while objects carry into the next clip (LG1, LG2, LG6, LG7)."""
    if clip.layout is None:
        return [f"{clip.clip_id}: layout missing: name its pattern and each object's zone (layout-standards.md)"]
    patterns, errors = video_settings.PATTERNS, []
    if clip.layout.pattern not in patterns:
        return [f"{clip.clip_id}: unknown pattern {clip.layout.pattern}; one of {', '.join(patterns)}"]
    allowed = {"TITLE", *patterns[clip.layout.pattern]["zones"]}
    errors += [
        f"{clip.clip_id}: {name} in {zone}: pattern {clip.layout.pattern} uses {', '.join(sorted(allowed))}"
        for name, zone in clip.layout.zones.items()
        if zone not in allowed
    ]
    if plan.index > 1 and clip.index == 1 and clip.layout.pattern != "BRIDGE":
        errors.append(f"{clip.clip_id}: from s02 a scene opens with a BRIDGE clip (explored -> now), not {clip.layout.pattern}")
    if clip.transition_out.style != "cut" and clip.exit.persistent_objects:
        errors.append(
            f"{clip.clip_id}: transition_out {clip.transition_out.style} while {clip.exit.persistent_objects} carries "
            "into the next clip: a fade would blink them; use a cut"
        )
    return errors


def validate_plan(run: Path, scene_id: str) -> list[str]:
    """Stage 4: scenes/sNN/plan.json — the scene skeleton, every clip planned, and the script's on-screen text shown
    by some clip (checked once every clip is planned)."""
    if errors := skeleton_problems(run, scene_id):
        return errors
    plan, _ = load_plan_or_problems(run, scene_id)
    errors = [error for clip in plan.clips for error in clip_problems(run, plan, clip)]
    if errors:
        return errors
    script = load_script(run)
    script_scene = next(scene for scene in script.scenes if scene.scene_id == scene_id)
    shown = " ".join(" ".join([clip.visual_intent, *clip.beats, *clip.on_screen_math]) for clip in plan.clips)
    return [
        f"{scene_id}: the script's on-screen text {text!r} appears in no clip (visual_intent, beats or on_screen_math)"
        for text in script_scene.on_screen_text
        if text not in shown
    ]


def validate_review(run: Path, stage: str) -> list[str]:
    """script_review.json (findings per scene) or plan_review.json (findings per clip), from the accuracy-reviewer."""
    name = REVIEW_FILES[stage]
    try:
        report = ReviewReport.model_validate_json((run / name).read_text())
    except FileNotFoundError:
        return [f"{name} does not exist: run the accuracy-reviewer subagent"]
    except ValidationError as validation_error:
        return [f"{name}: {error}" for error in format_validation_errors(validation_error)]
    if report.reviewed != review_subject_hash(run, stage):
        what = "script" if stage == "script" else "plans"
        return [f"{name} reviewed an older version of the {what}: run the accuracy-reviewer again"]
    if stage == "script":
        script = load_script(run)
        known = {scene.scene_id for scene in script.scenes} if script else set()
    else:
        known = {clip.clip_id for plan in load_scene_plans(run) for clip in plan.clips}
    return [f"{name}: unknown target {finding.target}" for finding in report.findings if finding.target not in known]


def review_subject_hash(run: Path, stage: str) -> str | None:
    """What an accuracy review must have checked: the script, or every scene plan (without SSML, as CP2)."""
    return script_fingerprint(run) if stage == "script" else plans_fingerprint(run)
