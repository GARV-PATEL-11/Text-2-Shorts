# Scene-driven workflow, deterministic variants, assembly layer and one console: plan

## Context
You asked (2026-12-02) for these changes, built on the current pipeline without new engines or extra layers:
- a scene-by-scene, clip-by-clip workflow
- reproducible visual variants
- narration that carries delivery instructions
- a dedicated opening/transition/ending assembly layer
- one simple console at the bottom
- approvals only where they matter

**Your decisions:**
1. Add a themed title card and end card.
2. Approve each scene's script on its own.
3. Narration & SSML get their own checkpoint.
4. The console is a collapsible bottom panel.

## 1. Existing architecture (what is reused)

| Area | Where | State |
|---|---|---|
| Order of work | `backend/app/workflow/driver.py` (`text-2-shorts next`), the skill `runtime-environment/skills/text-2-shorts-produce/SKILL.md` | Done; it routes every step |
| Scene structure | `outline.json` (script-writer), approved at **CP0** | Done |
| Script | `script.json` (`backend/schemas/script.py` `ScriptScene`), written **in one go** by the script-writer, approved whole at **CP1** | **Gap** (Phase 3) |
| Clip plans | `backend/schemas/plans.py` `ClipPlan`: objective, visual intent, beats, narration, SSML, entry/exit continuity, est_seconds, transition_out | Done (1388c65) |
| Clip context | `visual_director.clip_task`: the skeleton, the previous clip's block and exit, the next clip's entry, earlier-scene summaries | Done |
| Narration/SSML | `backend/app/narration.py`; `voice` re-voices only clips whose SSML changed; the audio-refactorer re-times the animation to the voice | Partial: no delivery hints, no way to edit a clip's words |
| Look & layout | `backend/templates/video_settings.py` (`drawing`, `layout`); harness helpers read the look **at render time** (`TEXT_2_SHORTS_LOOK`) | On the unmerged `layout-standards` branch |
| Reshuffle | `video_settings.reshuffle` + `workflow/reshuffle.py`: a seeded `random.shuffle` over library variants, a hex-regex recolour of code, no Claude | Partial: random, one variant, typography excluded |
| Assembly | `backend/tools/assemble_clips.py`: per-clip A/V pad, clip and scene transitions, music, loudness; F54 drift fix; `final_checks` | Partial: no opening or ending |
| Console | `simple-console`: Auto mode only, a plain PageView, step lines | Done, but it sits in a drawer and the "Claude Says" block (`ClaudePanel.tsx`) duplicates it |
| Text input | `MarkdownField` (Write/Preview toggle), used in NewRun, ChangeModal, CheckpointPanel, ClaudePanel | To replace |

**Problems found:**
- **Branches:** the work is spread over three unmerged branches.
- **Script approval:** approving the script as one block means one edit makes every plan stale. `fingerprints.py` binds plans to the whole `script.json`.
- **Clip key:** `clip_key` includes the narration words. A one-word narration edit therefore rebuilds the whole scene (an Opus job), even though subtitles come from the audio timings.
- **Reshuffle:** it relies on random sampling and keeps no variant history (only `versions/final-before-reshuffle-*.mp4`).
- **Opening and ending:** none exist; the video starts and ends on generated scenes.
- **Duplicate text:** the same Claude text appears in two places, `ClaudePanel` and the console drawer.

## 2. Proposed workflow

```
template → requirements → CP0 scene structure (outline)
  → scene scripts, one writer task per scene → CP1 per scene (approve/change each)
  → clip plans per scene → CP2 scene & clip plans
  → voice all clips → CP-N narration & SSML (words, delivery, durations; editable per clip)
  → per scene: build → preview → re-time → critic → CP3 scene previews
  → [optional] visual variants (deterministic) → pick one
  → assembly layer: title card + scenes + transitions + end card + audio → validate → CP4 final
```

Routine work runs without prompts (Auto mode, already in place). You are asked only at the checkpoints above, at a
variant choice, and before **important updates**: rebuilding a scene you already saw at CP3, or a change that
re-opens an approved stage. `next` returns `ask_user` for those.

## 3. Stages (implementation order)

### Stage 0: one working branch
- Create `scene-workflow` off `CCW-V02` and merge `layout-standards` + `simple-console` (which contains `clear-logging`).
- Resolve the conflicts, mostly `video_settings.py`, the prompts and `test_web.py`.
- The full suite must pass, and the JSON schemas are regenerated.
- Not pushed, not added to PR #1.

### Stage A: console and input (Phase 7)
- **Remove the "Claude Says" block:** delete `frontend/src/pages/run/ClaudePanel.tsx`.
  - Its question buttons already exist in the console.
  - The "Claude is asking" signal, which quiets the approval bar, comes from `fold()`: the last block is a question.
- **Bottom console:** in `RunPage.tsx`, replace the `Drawer` and `console-dock` with a bottom-docked panel, a sticky
  `con--dock` holding the existing `Console`.
  - Collapsed, it shows the working line or last step plus the message box.
  - Expanded, it shows the conversation.
  - It expands by itself when Claude asks something. Ctrl+` toggles it.
- **Step wording** (`backend/app/web/console.py` `AGENT_STATUS`/`COMMAND_STATUS`), using your wording:
  - Preparing project
  - Generating scene scripts
  - Planning clips
  - Reviewing narration
  - Generating animations
  - Rendering clips
  - Synchronizing audio
  - Assembling final video
  - Validating final output
- **Final report:** "Video generated successfully" comes from the `final` result. It shows the location, the
  duration and the validation status, built from `final_checks`, never Claude's words alone.
- **Plain text input:** delete `MarkdownField` from `components/ui/fields.tsx` and use `<Field multiline>` in
  NewRun, ChangeModal and CheckpointPanel.
- **Settings:** already done.
- **Tests:** update `console.test.ts`, and rewrite `e2e/console.e2e.mjs` against the docked console. That rewrite
  is overdue from the last change.

### Stage B: deterministic visual variants (Phase 2)
- **No random choice:** `video_settings.reshuffle(template, seed, groups)` becomes `variant(template, groups, step,
  choices)`:
  - Each element takes the `step`-th alternative, in the library's fixed order, that passes `problems()`.
  - `choices` lets you name exact variants (for example `background_color: slate`).
- **New groups:** `typography` (text/math font and size scale) and `spacing` (the margin preset from the layout).
  - These are now safe because the helpers read sizes at render time.
  - The gates re-run anyway (`state.regate`, which exists).
- **Stored:** `variants/vNN.json` holds the base template fingerprint, groups, step/choices, the resulting
  `elements` + `overrides`, the drawing hash and, once rendered, `variants/vNN/final.mp4`. Re-applying a stored
  variant reproduces it exactly.
- **No Claude and no new code:** scenes built with the helpers simply re-render. `reshuffle.recolour` stays only
  for legacy code with literal hex values. The lint for literal values goes from WARN to ERROR (layout plan step 9),
  so new scenes are always variant-safe.
- **API** (`app.py` reshuffle endpoints, `schemas/api.py` `ReshuffleInput`/`ReshuffleView`): list, preview (one
  still), render, choose.
  - `Reshuffle.tsx` shows the variants with their settings and a "Use This Variant" decision.
  - The choice is recorded like any checkpoint (Phase 8 item 6).

### Stage C: scene-based scripts (Phase 3)
- **Per-scene writing:** `script.json` keeps its schema, but `next` issues one **script-writer** task per scene, as a
  parallel batch.
  - The task text comes from `text-2-shorts task . script sNN`.
  - It contains the outline segment and a structured neighbour summary: the previous scene's objective, key
    concepts and last sentence; the next scene's objective. Never the whole history.
  - The writer writes `script/sNN.json` (a `ScriptScene`).
  - `text-2-shorts` merges the scene files into `script.json`.
  - The existing whole-script validator runs on the merge: bridges, index previews, word budget, objective coverage.
- **Per-scene approval:**
  - `approvals.py`/`checkpoints.py` record `script:sNN` with that scene's fingerprint.
  - CP1 counts as approved when every scene is approved for its current text.
- **Per-scene invalidation:**
  - `fingerprints.py` binds scene sNN's plan to script sNN only, so changing s03 re-plans and rebuilds only s03.
  - A bridge change in s04 touches s04 only, because `bridge_in` belongs to its scene.
- **Reviews:** the accuracy reviewer and the script critic run per scene, with findings keyed by scene. The CP1
  critic round runs only on the scenes you asked to change.
- **UI:** `Writing.tsx` shows one card per scene, with Approve and Request a Change on each.

### Stage D: clips (Phase 4)
Already built (1388c65). Two small additions:
- The clip task also gets the next clip's objective and first sentence, not just its entry state.
- The scene-level plan critic keeps reviewing the scene as a whole, while clip refinements stay per clip (unchanged).

### Stage E: narration & SSML (Phase 5)
- **New clip fields:** `ClipPlan.delivery`, which says how the words are delivered: pace, pauses, emphasis,
  pronunciation, and cues like "pause before the reveal". It defaults to `""` for old runs.
  - The SSML must carry out the delivery, and the plan critic checks it.
  - `references/audio-ssml.md` and the clip spec gain the field.
- **Voice before review:** after CP2, `voice` runs for every clip (Polly, cheap), so the measured seconds are
  known. The audio index already stores them.
- **Narration checkpoint (`narration`):** a new stage view lists per clip:
  - the words
  - the delivery
  - the SSML, shown readably
  - estimated vs measured seconds
  - a play button for the voice
- **Editing a clip's words:** `PUT /api/runs/{run}/clips/{clip}/narration` with `{text, delivery}`.
  - It updates the clip in `plan.json` and the scene's text in `script.json` together, keeping the word-for-word
    rule in `validation.py:227`.
  - That clip's SSML is marked stale, so `next` sends the **audio-refactorer** (Sonnet) to rewrite only that clip's
    SSML.
  - `voice` then re-voices only that clip (existing behaviour), and the durations are measured again.
  - The audio-refactorer re-times a built scene's animation (existing behaviour).
  - Because you made the edit, that scene's script approval moves with it and is recorded as yours.
- **No rebuild for word edits:** `clip_key` excludes `narration` and `delivery`. Subtitles come from the audio
  timings, and the beats, which stay in the key, are re-timed. A word edit is then re-voice + re-time, not an Opus
  rebuild.

### Stage F: assembly layer (Phase 6)
- **Title and end cards:** two fixed Manim scenes in `backend/templates/look_renderer.py`, using the look's
  background, grid, border, fonts and palette. No Claude.
  - The **title card** (about 3 s) shows `script.title`.
  - The **end card** (about 4 s) shows "What we covered" with the objectives (at most 4) and the title.
  - They render at the final resolution and fps, cached by fingerprint (look + texts).
  - They have no narration: only music when the template has some, otherwise silence at the same audio parameters.
- **Manifest:** `assemble_clips.py` gains `opening`/`ending` parts joined with the template's scene transition.
  `final_fingerprint` includes them.
- **Protecting narration:**
  - A transition may only overlap the padding around a clip's words (`lead_in`/`tail`). Where it is longer, the
    padding is extended with a held frame.
  - Music fades in on the title card and out on the end card. There are no audio overlaps across a boundary.
- **Validation before "complete"** (`final_checks`, extended):
  - one resolution, fps and audio format throughout
  - total duration equals the sum of the parts (±1 frame)
  - per-boundary A/V drift under 1 frame
  - loudness on target
  - no unplanned silence over 1.5 s
  - no black or frozen stretch outside the planned holds

  CP4 is offered only when every check passes.

### Stage G: approvals (Phase 8)
- **Checkpoint order** (`checkpoints.py` `CHECKPOINTS`, the skill table, `config/stages` in the frontend):
  1. structure (CP0)
  2. scene scripts (CP1, per scene)
  3. scene & clip plans (CP2)
  4. **narration (new)**
  5. scene previews (CP3, kept)
  6. variant choice (only when variants were made)
  7. final (CP4)
- **Important updates:** `ask_user` before rebuilding a CP3-approved scene, or before a change request that would
  re-open an approved stage.
- **What each review shows:** the result itself (text, plans, audio, video), never the work behind it.

## 4. Critical files
- **Backend:** `workflow/driver.py`, `fingerprints.py`, `approvals.py`, `checkpoints.py`, `validation.py`,
  `reshuffle.py`, `visual_director.py`, `production.py`; `app/web/app.py`, `console.py`; `schemas/script.py`,
  `plans.py`, `api.py`, `run_state.py`.
- **Templates and tools:** `templates/video_settings.py`, `look_renderer.py`, `tools/assemble_clips.py`.
- **Prompts and agents:** `agents/script-writer.md`, `scene-planner.md`, `plan-critic.md`, `audio-refactorer.md`;
  the skill's `SKILL.md`, `references/script-writing.md`, `audio-ssml.md`, `visual-director-clip-spec.md`.
- **Frontend:** `RunPage.tsx`, `console/*`, `stages/Writing.tsx`, `Production.tsx`, `Reshuffle.tsx`, a new
  `stages/Narration.tsx`, `components/ui/fields.tsx`, `NewRun.tsx`, `ChangeModal.tsx`, `CheckpointPanel.tsx`.

## 5. Risks and compatibility
- **Old runs:**
  - A whole-script approval is honoured as approval of every scene, the same rule `stage_approval_problem` already
    uses for approvals without upstream binding.
  - A missing `narration` checkpoint is treated as approved when CP3 is already approved.
  - `delivery` defaults to empty.
- **Cost:** per-scene script writing means N Opus calls instead of one, but each is small, with no full history.
  SSML rewrites use Sonnet. A word edit no longer triggers an Opus rebuild.
- **Variants that change typography or spacing** can overflow a zone. The re-gate (layout probe) catches it, and that
  variant is shown as unusable rather than applied.
- **Merge conflicts** in Stage 0: `video_settings.py` is touched by both branches.
- **Voicing before the narration checkpoint** adds a Polly call per clip earlier. It is the same calls, just moved.

## 6. Verification
- **After every stage:** `uv run pytest -q`, `npm test`, `npm run build`, and the JSON schema export. Each stage is
  committed on its own.
- **New tests:**
  - Variants: the same variant twice gives the same drawing hash and identical frame hashes of a golden scene;
    `step` order is stable; no `random` import remains.
  - Per-scene scripts: merge + validator; editing s03 makes only s03's plan stale.
  - Narration edit: only that clip is re-voiced, the scene is not rebuilt, and script/plan words still match.
  - Assembly: title/end cards render in the theme; drift under 1 frame at every boundary; the final checks fail on a
    crafted silence gap.
  - Console: no ClaudePanel; a question expands the dock; the e2e script passes in a browser.
- **Live check:** one short run (2–3 scenes) end to end on the restarted server, confirming:
  - each checkpoint appears in order
  - the console shows only plain steps
  - a narration word edit re-voices one clip
  - a variant renders without Claude
  - the final video has the title and end cards and passes the checks
