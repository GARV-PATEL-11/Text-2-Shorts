"""The driver: exactly the next batch of work, in order (the `next` command)."""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from schemas.reviews import Critique
from schemas.session import Action, ActionBatch

from app.config import MAX_ATTEMPTS, REFERENCES_DIRECTORY, USAGE_GATE_PERCENT
from app.utilities import content_hash
from app.web.usage import window_over
from app.workflow.artifacts import load_brief, load_final_report, load_scene_plans, load_script
from app.workflow.change_requests import open_requests, request_route
from app.workflow.checkpoints import stage_approval_problem
from app.workflow.critiques import (
    CRITICS,
    critique_file,
    critique_problems,
    critique_state,
    critique_subject_hash,
    load_changes,
    review_problems,
    script_critique_problems,
)
from app.workflow.fingerprints import clip_key, final_fingerprint, fingerprint
from app.workflow.ledger import is_approval_current, load_state
from app.workflow.preferences import load_preferences
from app.workflow.production import preview_problems, stale_audio
from app.workflow.templates import validate_template
from app.workflow.validation import (
    clip_planned,
    clip_problems,
    skeleton_problems,
    validate_brief,
    validate_content,
    validate_outline,
    validate_plan,
    validate_review,
    validate_script,
    validate_topics,
)

WINDOW_NAMES = {"five_hour": "5-hour limit", "seven_day": "weekly limit"}
STEP_NAMES = {
    "1 template": "Choose the Look & Sound", "1 requirements": "Write the Requirements", "2 outline": "Write the Outline",
    "3 script": "Write the Script", "4 plans": "Plan the Scenes", "5 production": "Make the Scenes and the Final Video",
    "change requests": "Apply your change requests",
}  # fmt: skip
CHECKPOINT_QUESTIONS = {
    "template": "Review your Look and Sound, then approve it.",
    "requirements": "Review the Requirements, the topic list and the research notes, then approve.",
    "outline": "Review the Outline: the scenes, their lengths and the visual plans. Then approve.",
    "script": "Review the Script: scenes, the full narration, and the accuracy findings. Then approve.",
    "plan": "Review the Scene Plans: how each scene is composed and how it opens. Then approve.",
    "scenes": "All scenes are built. Watch each preview, then approve.",
    "final": "The Final Video is ready. Watch it, check the video checks, then approve.",
}


def next_actions(run: Path) -> ActionBatch:
    """The planned batch, unless a Claude usage window is USAGE_GATE_PERCENT full: then the user decides, one subagent step at
    a time (`text-2-shorts usage-ok .` lets exactly that batch through; the next one asks again)."""
    planned = planned_batch(run)
    over = window_over(USAGE_GATE_PERCENT)
    if over is None or not any(action.do == "subagent" for action in planned.actions):
        return planned  # only subagents spend real usage: writes, commands and questions go on (F71)
    if load_state(run).usage_ok == content_hash(planned.model_dump()):
        return planned
    window, read_at = over
    step = "; ".join(
        f"{action.agent or action.command or action.tool or action.do} {action.target or ''}".strip() for action in planned.actions
    )
    return ActionBatch(
        stage=planned.stage,
        actions=[
            Action(
                do="ask_user",
                what=f"Claude usage is at {window.used_percent:.0f}% of the {window.id} window (resets "
                f"{datetime.fromtimestamp(window.resets_at):%a %H:%M}; read {read_at or 'at an unknown time'}). "
                f"Next would be: {step}. Ask the user whether to go on; on yes run `text-2-shorts usage-ok .`, "
                "then `text-2-shorts next .` again.",
                user_text=f"Your Claude usage is at {window.used_percent:.0f}% of the "
                f"{WINDOW_NAMES.get(window.id, 'usage limit')}. It resets "
                f"{datetime.fromtimestamp(window.resets_at):%A at %H:%M}. The next step is: "
                f"{STEP_NAMES.get(planned.stage, 'the next step')}. Continue now, or wait for the limit to reset?",
            )
        ],
    )


def planned_batch(run: Path) -> ActionBatch:
    """The one batch to do now. The session runs it (in parallel when `parallel`), then asks again. Each action names
    who does it (you, a subagent, a command, the user), its target, and the files to read — by path."""

    def references(*names):
        return [str(REFERENCES_DIRECTORY / name) for name in names]

    def batch(stage: str, actions: list, parallel: bool = False) -> ActionBatch:
        typed = [action if isinstance(action, Action) else Action.model_validate(action) for action in actions]
        for action in typed:  # a question the user answers by approving names its checkpoint
            if action.do == "ask_user" and (decided := re.search(r"approve \. ([\w:]+)`", action.what)):
                action.checkpoint = decided[1]
                action.user_text = CHECKPOINT_QUESTIONS.get(decided[1])
                if decided[1].startswith("start:s"):
                    action.user_text = f"You asked to confirm each scene. Start Scene {int(decided[1][7:])} now?"
        return ActionBatch(stage=stage, parallel=parallel, actions=typed)

    def reviewer(stage, mode, file, problems):
        if validate_review(run, stage):
            return [{"do": "subagent", "agent": "accuracy-reviewer", "target": mode, "what": f"{mode} mode → {file}"}]
        if stage == "script":  # building and refactoring is Opus's: the script-writer fixes the script
            fixes = [
                {
                    "do": "subagent",
                    "agent": "script-writer",
                    "target": "script",
                    "what": "script refactor — fix the accuracy ERRORs in script_review.json: " + "; ".join(problems),
                }
            ]
        else:  # …and the scene-planner each plan, one clip per call (a finding on a whole scene: its skeleton)
            scenes = sorted(
                {match[1] for problem in problems if (match := re.search(r"\b(s\d{2}(?:c\d{2})?)\b", problem))}
            )
            fixes = [
                {
                    "do": "subagent",
                    "agent": "scene-planner",
                    "target": scene_id,
                    "what": ("clip request mode" if len(scene_id) == 6 else "skeleton request mode")
                    + " — fix the accuracy ERRORs in plan_review.json for "
                    + scene_id
                    + ": "
                    + "; ".join(problem for problem in problems if re.search(rf"\b{scene_id}\b", problem)),
                }
                for scene_id in scenes
            ]
        return [
            *fixes,
            {"do": "subagent", "agent": "accuracy-reviewer", "target": mode, "what": f"{mode} mode again → {file}"},
        ]

    def gave_up(loop: str) -> bool:  # a loop that failed MAX_ATTEMPTS times in a row is the user's to decide
        return load_state(run).attempts.get(loop, 0) >= MAX_ATTEMPTS

    def critic_loop(scene_id, kind, refactor_file, read):
        read = [*read, *references("critique-protocol.md")]  # tiers, scoring, issue fields, refactor rules
        problems = critique_problems(run, scene_id, kind) if kind == "video" else []
        if problems and "changes.json" in problems[0]:  # a refactor not recorded yet
            return [{"do": "write", "file": f"scenes/{scene_id}/changes.json", "what": problems[0]}]
        state = critique_state(run, scene_id, kind)
        rounds_done = (
            len(Critique.model_validate_json((run / critique_file(scene_id, kind)).read_text()).rounds)
            if state != "missing"
            else 0
        )
        follow_up = (
            f" (round {rounds_done + 1}: check the last round's issues and what the refactor changed, "
            "critique-protocol.md §4)"
            if rounds_done
            else ""
        )
        critic = {
            "do": "subagent",
            "agent": CRITICS[kind],
            "target": scene_id,
            "read": read,
            "what": f"one critique round → {critique_file(scene_id, kind)}{follow_up}",
        }
        if state in ("missing", "stale"):
            return [critic]
        if state == "revise":
            refactor = {
                "do": "write",
                "file": refactor_file,
                "read": read,
                "what": f"fix the issues of the last {kind} critique round of {scene_id}",
            }
            if kind == "plan":  # visual planning, refactoring included, is the scene-planner's (Opus), one clip a call
                refactor = {
                    "do": "subagent",
                    "agent": "scene-planner",
                    "target": scene_id,
                    "read": read,
                    "what": f"clip refactor mode — fix the issues of the last plan critique round of {scene_id}",
                }
            record = {
                "do": "write",
                "file": f"scenes/{scene_id}/changes.json",
                "what": "append this iteration's ChangeRecord (issue, findings, modification, files, rendering, "
                "audio timing, sync, validation results)",
            }
            if kind == "plan":
                return [refactor, critic]
            # a video round must watch the rebuilt, re-previewed scene, which the driver hands out next; the critic
            # comes here only when the refactor is recorded but changed nothing, so the round count still ends it
            done = len(Critique.model_validate_json((run / critique_file(scene_id, kind)).read_text()).rounds)
            if done in {entry.iteration for entry in load_changes(run, scene_id)}:
                return [critic]
            return [refactor, record]
        return []

    # the look and sound come first: the user chooses them on the website, before Claude does anything
    if errors := validate_template(run):
        return batch(
            "1 template",
            [
                {
                    "do": "ask_user",
                    "what": "the user chooses the look and sound in the website's Look & sound tree (a starter "
                    "template; anything left alone keeps its default) — or, if they ask you, `text-2-shorts template "
                    ". <name> [--set element=variant | custom.element=value]` — " + errors[0],
                    "user_text": "Choose a Look and Sound in the Look & Sound tab. Anything you leave alone keeps its default.",
                }
            ],
        )
    if stage_approval_problem(run, "template"):
        return batch(
            "1 template",
            [
                {
                    "do": "ask_user",
                    "what": "template checkpoint: show template.json (starter, changed elements, custom values); "
                    "on approval `text-2-shorts approve . template`",
                }
            ],
        )
    if errors := validate_brief(run):
        return batch(
            "1 requirements",
            [
                {
                    "do": "ask_user",
                    "file": "brief.json",
                    "read": references("requirements.md"),
                    "what": "complete and confirm the requirements: " + "; ".join(errors),
                    "user_text": "Finish the Requirements.",
                }
            ],
        )
    if script_critique_problems(run):  # the critique comes before the refactor that applies the request
        return batch(
            "3 script",
            [
                {
                    "do": "subagent",
                    "agent": "script-critic",
                    "target": "script",
                    "read": references(
                        "critique-protocol.md", "script-writing.md", "script-review.md", "transitions.md"
                    ),
                    "what": "one critique round for the changes requested at CP1 → script_critique.json",
                }
            ],
        )
    if routed := [action for request in open_requests(run) if (action := request_route(run, request))]:
        return batch("change requests", routed)
    if errors := validate_topics(run):
        return batch(
            "1 requirements",
            [
                {
                    "do": "write",
                    "file": "topics.md",
                    "read": references("topic-list.md"),
                    "what": "the numbered topic list; confirm it with the user — " + errors[0],
                }
            ],
        )
    if errors := validate_content(run):
        return batch(
            "1 requirements",
            [
                {
                    "do": "write",
                    "file": "content.md",
                    "read": references("topic-list.md"),
                    "what": "the content to outline, one '## topic' section each — " + errors[0],
                }
            ],
        )
    if stage_approval_problem(run, "requirements"):
        return batch(
            "1 requirements",
            [
                {
                    "do": "ask_user",
                    "read": references("requirements.md"),
                    "what": "requirements checkpoint: show brief.json (approach = script type, length, audience, "
                    "detail level, depth, complexity, visual and audio expectations), topics.md and content.md; on "
                    "approval `text-2-shorts approve . requirements`",
                }
            ],
        )
    brief = load_brief(run)
    approach = brief.approach if brief else "visual_intuition"
    if errors := validate_outline(run):
        guide = [f"outline-{approach}.md"]
        return batch(
            "2 outline",
            [
                {
                    "do": "subagent",
                    "agent": "script-writer",
                    "target": "outline",
                    "read": references(*guide),
                    "what": ("outline refactor" if (run / "outline.json").exists() else "outline")
                    + " mode — from content.md: "
                    + "; ".join(errors[:3]),
                }
            ],
        )
    if stage_approval_problem(run, "outline"):
        return batch(
            "2 outline",
            [
                {
                    "do": "ask_user",
                    "what": "CP0: show the outline (segments, timing, visual "
                    "plans); on approval `text-2-shorts approve . outline`",
                }
            ],
        )
    if errors := validate_script(run):
        return batch(
            "3 script",
            [
                {
                    "do": "subagent",
                    "agent": "script-writer",
                    "target": "script",
                    "what": ("script refactor" if (run / "script.json").exists() else "script")
                    + " mode — "
                    + "; ".join(errors[:3]),
                    "read": references("standards.md", "script-writing.md", "transitions.md", "script-review.md"),
                }
            ],
        )
    # fixed until the user decides: MAX_ATTEMPTS reviews in a row with an ERROR, or an approval that accepts it
    if (
        (problems := review_problems(run, "script"))
        and not gave_up("review:script")
        and stage_approval_problem(run, "script")
    ):
        return batch("3 script", reviewer("script", "script", "script_review.json", problems))
    if stage_approval_problem(run, "script"):
        return batch(
            "3 script",
            [
                {
                    "do": "ask_user",
                    "what": "CP1: show the scene table, the full narration and the accuracy findings; "
                    "on approval `text-2-shorts approve . script`",
                    "read": references("script-review.md"),
                }
            ],
        )
    script = load_script(run)
    planning_open = stage_approval_problem(run, "plan")  # an approved, current CP2 is planned and critiqued
    for scene in script.scenes if script and planning_open else []:  # each scene's skeleton, then its clips in order
        scene_id = scene.scene_id
        plan_file = f"scenes/{scene_id}/plan.json"
        planning = references(  # the Visual Director's rules, then how its plan becomes plan.json and audio
            "visual-director-system.md", "scene-visual-planning.md", "audio-ssml.md", "transitions.md"
        )
        if errors := skeleton_problems(run, scene_id):
            return batch(
                "4 plans",
                [
                    {
                        "do": "subagent",
                        "agent": "scene-planner",
                        "target": scene_id,
                        "file": plan_file,
                        "read": planning,
                        "what": ("skeleton refactor" if (run / plan_file).exists() else "skeleton write")
                        + f" mode — run `text-2-shorts plan-task . --scene {scene_id}` first — "
                        + "; ".join(errors[:3]),
                    }
                ],
            )
        plan = next(p for p in load_scene_plans(run) if p.scene_id == scene_id)
        for clip in plan.clips:  # in order: each clip starts from the one before it, so it waits for its critique
            if errors := clip_problems(run, plan, clip):
                return batch(
                    "4 plans",
                    [
                        {
                            "do": "subagent",
                            "agent": "scene-planner",
                            "target": clip.clip_id,
                            "file": plan_file,
                            "read": planning,
                            "what": (
                                f"clip write mode — run `text-2-shorts plan-task . --scene {scene_id} --clip "
                                f"{clip.clip_id}` first — "
                                if not clip_planned(plan, clip)
                                else "clip refactor mode — "
                            )
                            + "; ".join(errors[:3]),
                        }
                    ],
                )
            if loop := critic_loop(clip.clip_id, "plan", plan_file, planning):
                return batch("4 plans", loop)
        if errors := validate_plan(run, scene_id):  # what only the whole scene shows (the script's on-screen text)
            return batch(
                "4 plans",
                [
                    {
                        "do": "subagent",
                        "agent": "scene-planner",
                        "target": scene_id,
                        "file": plan_file,
                        "read": planning,
                        "what": "skeleton refactor mode — give the missing on-screen text to the clip that should "
                        "show it — " + "; ".join(errors[:3]),
                    }
                ],
            )
    # fixed until the user decides: MAX_ATTEMPTS reviews in a row with an ERROR, or an approval that accepts it
    if (
        (problems := review_problems(run, "plan"))
        and not gave_up("review:plan")
        and stage_approval_problem(run, "plan")
    ):
        return batch("4 plans", reviewer("plan", "plan", "plan_review.json", problems))
    if stage_approval_problem(run, "plan"):
        return batch(
            "4 plans",
            [
                {
                    "do": "ask_user",
                    "what": "CP2: show each scene's composition, transition_in, clip "
                    "table and last critique round; on approval `text-2-shorts approve . plan`",
                }
            ],
        )
    plans = load_scene_plans(run)
    state = load_state(run)
    production = references("scene-production.md")
    for plan in plans:  # production: each scene in order, then CP3 for all of them at once
        scene_id = plan.scene_id
        if is_approval_current(state, f"scene:{scene_id}", fingerprint(run, [plan])):
            continue
        if load_preferences(run).confirm_each_scene and not is_approval_current(
            state, f"start:{scene_id}", critique_subject_hash(run, scene_id, "plan")
        ):
            return batch(
                "5 production",
                [
                    {
                        "do": "ask_user",
                        "target": scene_id,
                        "what": f"the user asked to confirm "
                        f"each scene: start {scene_id} now? on yes `text-2-shorts approve . "
                        f"start:{scene_id}`",
                        "user_text": f"You asked to confirm each scene. Start Scene {int(scene_id[1:])} now?",
                    }
                ],
            )
        if stale_audio(run, [plan]):
            return batch(
                "5 production",
                [
                    {
                        "do": "tool",
                        "tool": "mcp__faraday__voice",
                        "target": scene_id,
                        "what": "narration audio from the planned SSML (voiced on the host)",
                    }
                ],
            )
        unbuilt = [
            c
            for c in plan.clips
            if (build := state.clips.get(c.clip_id)) is None or build.key != clip_key(run, plan, c)
        ]
        built_from = clip_key(run, plan, plan.clips[0])[:12]
        if unbuilt and gave_up(f"build:{scene_id}:{built_from}"):  # the same inputs failed accept again and again
            findings = ", ".join(
                dict.fromkeys(f for c in unbuilt if (build := state.clips.get(c.clip_id)) for f in build.open_findings)
            )
            return batch(
                "5 production",
                [
                    {
                        "do": "ask_user",
                        "target": scene_id,
                        "what": f"{scene_id} failed accept {MAX_ATTEMPTS} times ({findings or 'no gate findings'}): "
                        f"show the user the findings and ask for a hint, then record it with `text-2-shorts feedback "
                        f". {unbuilt[0].clip_id} visual \"<hint>\"`, which lets the scene-builder try again",
                        "user_text": f"Scene {int(scene_id[1:])} did not pass its checks after {MAX_ATTEMPTS} tries"
                        f"{f': {findings}' if findings else ''}. Give a hint to help Claude try again.",
                    }
                ],
            )
        if scene_id in state.regate:  # recoloured by a reshuffle: the gates again, no rebuild (M33)
            return batch(
                "5 production",
                [
                    {"do": "command", "command": f"text-2-shorts task . {scene_id}", "target": scene_id,
                     "what": "refresh the task for the recoloured code"},
                    {"do": "command", "command": f"text-2-shorts accept . {scene_id}", "target": scene_id,
                     "what": "the gates on the recoloured code (a failure sends it to the scene-builder)"},
                ],
            )  # fmt: skip
        if unbuilt:  # one file per scene: every clip is a section of it
            return batch(
                "5 production",
                [
                    {
                        "do": "subagent",
                        "agent": "scene-builder",
                        "target": scene_id,
                        "before": f"text-2-shorts task . {scene_id}",
                        "after": f"text-2-shorts accept . {scene_id}",
                        "what": f"write scenes/{scene_id}/work/scene_code.py (clips "
                        f"{', '.join(c.clip_id for c in unbuilt)} to build)",
                    }
                ],
            )
        if (problems := preview_problems(run, plan)) and "out of date" in problems[0]:
            return batch(
                "5 production",
                [
                    {
                        "do": "command",
                        "command": f"text-2-shorts preview . {scene_id}",
                        "target": scene_id,
                        "what": "480p scene preview + sync.json",
                    }
                ],
            )
        if problems and not gave_up(f"sync:{scene_id}") and not gave_up("sync:refactors"):  # given up: CP3 shows it
            return batch(
                "5 production",
                [
                    {
                        "do": "subagent",
                        "agent": "audio-refactorer",
                        "target": scene_id,
                        "read": production,
                        "what": "; ".join(problems[:3]),
                    }
                ],
            )
        if loop := critic_loop(
            scene_id,
            "video",
            f"scenes/{scene_id} (sync → audio-refactorer; other issues → `text-2-shorts feedback` + rebuild that clip)",
            production,
        ):
            return batch("5 production", loop)
    if any(not is_approval_current(state, f"scene:{plan.scene_id}", fingerprint(run, [plan])) for plan in plans):
        return batch(
            "5 production",
            [
                {
                    "do": "ask_user",
                    "what": "CP3: every scene is built, previewed and critiqued; give the user each scene's "
                    "preview.mp4, sync summary and last critique round, all together; on approval "
                    "`text-2-shorts approve . scenes`",
                }
            ],
        )
    report = load_final_report(run)
    if not (run / "final.mp4").exists() or report is None or report.fingerprint != final_fingerprint(run, plans):
        return batch(
            "final",
            [{"do": "command", "command": "text-2-shorts final .", "what": "2560×1440, 120 fps delivery render"}],
        )
    if not is_approval_current(state, "final", final_fingerprint(run, plans)):
        return batch(
            "final",
            [
                {
                    "do": "ask_user",
                    "what": "CP4: give the user final.mp4 and the media checks; on "
                    "approval `text-2-shorts approve . final`",
                }
            ],
        )
    return batch("done", [])


def format_actions(batch: ActionBatch) -> str:
    lines = [f"stage {batch.stage}" + (" — run these in parallel:" if batch.parallel else ":")]
    for action in batch.actions:
        who = action.agent or action.command or action.tool or action.do
        line = f"  - [{action.do}] {who}" + (f" · {action.target}" if action.target else "")
        line += f" — {action.what}"
        if action.before:
            line += f" (first `{action.before}`, then `{action.after}`)"
        if action.read:
            line += f"\n      read: {', '.join(action.read)}"
        lines.append(line)
    return "\n".join(lines) if batch.actions else "done: the video is approved."
