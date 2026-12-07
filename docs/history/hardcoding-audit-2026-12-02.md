# Hardcoded values, assumptions and fixed behaviour: audit (2026-12-02)

Findings only. Nothing has been changed. The audit covers:
- prompts: `runtime-environment/agents`, `skills`, `references`, `workspace/CLAUDE.md`, `settings.json`, `hooks.json`
- prompt packages: `runtime-environment/prompts`
- backend: `backend/app/**`
- tools: `backend/tools/**`
- schemas and templates: `backend/schemas/**`, `backend/templates/**`
- frontend: `frontend/src/**`
- `.env.example`, `pyproject.toml`

Three read-only passes (prompts, backend, tools/schemas/frontend) collected the evidence. The top claims were then
re-checked by hand:
- the three different wpm tables
- "Drafts 1280×720 at 30 fps" in `standards.md`
- topic-list's "Greater Than 6 minutes" and "8 to 12 topics"
- the two zone vocabularies
- the SAFE AREA brief lacking a bottom edge
- the probe margin of 0.3 against 0.5
- Brief `minutes` defaulting to 2.0

Paths: `R/` is `runtime-environment/skills/text-2-shorts-produce/references/`; `app/`, `tools/`, `schemas/` and
`templates/` are under `backend/`.

## Headline: the ones that can break a run or mislead an agent
1. **The builder is never told where the subtitle band starts, yet the probe fails scenes inside it.**
   - The TEMPLATE brief's SAFE AREA gives only the inset and the top edge (`templates/video_settings.py:276-278`).
   - `R/codegen-system.md:110` says to align to "TEMPLATE's SAFE AREA (y_min)", which the brief never prints.
   - `tools/layout_probe.py:107-148` fails `IN_SUBTITLE_BAND` below y = −2.88.
   - My F49 fix is half-done: builders can only find the band by failing the gate.
2. **Three speaking-rate tables.**
   - `R/requirements.md:13`: slow 130, medium 150, fast 170.
   - `runtime-environment/prompts/script_prompts/_shared.py:28`, exported into all 8 `R/outline-*.md`: 110, 140, 165.
   - `schemas/script.py:45` `target_wpm` 150, and the template's `base_wpm` 150 × rate (`elements.json`).
   - No code maps `brief.pace` to a wpm (inferred).
   - The outline says "never exceeds 200 wpm"; the schema allows 220. (This is F28, now located.)
3. **The length rules don't fit together.**
   - Brief `minutes` defaults to **2.0** (`schemas/requirements.py:35`), below `MINUTES=(3,20)` (`approaches.py:17`).
   - The topic prompt says "Greater Than 6 minutes" and "8 to 12 topics" (`R/topic-list.md:9,20,27`).
   - The script-writer wants "one segment per topic", but the approaches allow 4–7 segments and G3 caps them at 4–10.
   - Six segments × the 120 s cap (G2) is 12 min, so a 20-min eli5 or visual_intuition video can't be outlined.
4. **The draft and final formats are stated four ways.**
   - What happens: 480p15, `config.DRAFT_QUALITY="l"`, but `tools/scene_gates.py:130` hardcodes `"l"` separately.
   - What some texts say: "1280×720 at 30 fps" (`R/standards.md:4`, `templates/video_settings.py:7`, `.env.example`)
     and "720p30" (`schemas/api.py:96`).
   - The final fps can be set (`TEXT_2_SHORTS_FPS` 60–120, `config.py:75`), but "120 fps" and "1440p120" are written
     into `SKILL.md:35`, `R/scene-production.md:35`, `workspace/CLAUDE.md:14` and `app/driver.py:528`.
   - 2560×1440 is a literal in `app/production.py:238,256` and in the frontend.
5. **Two zone vocabularies in context at once.**
   - `R/standards.md:10-11`: top_center, center, left_half, right_half, bottom_center.
   - `R/visual-director-system.md:79-85` (D2) and `R/scene-visual-planning.md:40`: TOP_STRIP, MAIN_CANVAS, SIDE_PANEL,
     BOTTOM_BAR, CENTER and FULL_SCREEN are "the only ones allowed". `standards.md` stays in context for the whole run.
6. **The gate is looser than the rule.**
   - The brief demands `max(0.5, inset)` edge clearance (`video_settings.py:263,293,340`).
   - The probe defaults to `--margin 0.3` (`layout_probe.py:85`), and `scene_gates.py:71-79` never passes a margin.
   - The probe never checks the brand mark's top band.
   - All border insets in `elements.json` are ≤ 0.45, so the per-template inset never affects layout.
7. **Logic keyed on message wording.** `approvals.py:112` (UNFORCEABLE), `driver.py:145` (`"changes.json" in
   problems[0]`) and `driver.py:480` (`"out of date"`) look for text produced elsewhere. Rewording a message silently
   changes behaviour.
8. **Fallbacks that hide failure.**
   - Any TTS provider other than "google" silently becomes Polly (`app/narration.py:309-311`).
   - A corrupt `preferences.json` silently becomes the defaults (`app/workflow/preferences.py:17`).
   - A missing or corrupt usage cache disables the usage gate (`app/web/usage.py:52-59`).
   - A failed `claude auth status` reads as "not signed in" (`app/web/auth.py:27`).
9. **Audience and style are fixed in text.**
   - "beginner-level", "assume only high-school math" (`R/topic-list.md:9,17,30`).
   - "ELI5 / Feynman" for every scene (`R/standards.md:23-29`), against brief `audience`, `technical_complexity`,
     `style` and the technical and case_study approaches.
10. **The scene-builder's rules contradict each other.**
    - "Run only ./check, python, ffmpeg, ffprobe, ls" (`agents/scene-builder.md:41`) against "run `text-2-shorts task`"
      (line 13).
    - Imports: math, numpy, random (line 19) against CG13's itertools, functools and typing (`R/codegen-system.md:307`).
    - X3 "total equals the plan's duration" (`:319`) against CG6 "CLIP_TIMINGS wins".
    - Timing slack ±0.2 s (`scene-builder.md:24`) against the 0.35 s tolerance.

## A. Conflicts: one concept, different values
| Concept | Values and locations | Source of truth to keep |
|---|---|---|
| Speaking rate | 130/150/170 (`R/requirements.md:13`); 110/140/165 (`prompts/script_prompts/_shared.py:28` → `R/outline-*.md:33`); 150 (`schemas/script.py:45`, `elements.json` base_wpm); max 200 (G4) vs 220 (schema) | the template's `base_wpm × rate`, mapped from `brief.pace` in one function; exported to the references |
| Video length | Brief default 2.0 (`schemas/requirements.py:35`); 3–20 (`approaches.py:17`, `api.py:169` as literals, `frontend NewRun.tsx:134,223`, `R/requirements.md:13`); "> 6 minutes" (`R/topic-list.md:9,20`); outline default 5 | `approaches.MINUTES` + one default, imported everywhere and exported to the prompts |
| Topics and segments | 8–12 topics (`topic-list.md:27`); one segment per topic (`script-writer.md:25`); 4–7 segments per approach (`approaches.py`); G3 4–10 segments; G2 10–120 s each | derive the topic count from minutes and the approach's segment range |
| Draft format | 480p15 (`config.DRAFT_QUALITY`; `scene_gates.py:130` own `"l"`); 1280×720 at 30 fps (`R/standards.md:4`, `video_settings.py:7`, `.env.example`); 720p30 (`schemas/api.py:96`) | `config.DRAFT_QUALITY`, imported by the gates; generated text |
| Final format | `FINAL_FRAME_RATE` from env (60–120); "120 fps" (`SKILL.md:35`, `scene-production.md:35`, `CLAUDE.md:14`, `driver.py:528`); 2560×1440 literal (`production.py:238,256`, `driver.py:528`, `templates.py:159`, frontend `Production.tsx:170`, `Reshuffle.tsx:106`, `useTemplateEditor.tsx:146`) | `config.FINAL_WIDTH/HEIGHT/FPS`; served to the frontend; generated text |
| Edge clearance | 0.5 (`R/standards.md:4,11`, `video_settings.py` ×3); probe 0.3 (`layout_probe.py:85`, `template_kit.py:198,338`); template inset ≤ 0.45 never used | one `safe_area(look)` in `video_settings`, printed whole in the brief and read by the probe |
| Subtitle band | reserve 0.14 → y −2.88 (probe); one-line paging in the harness (`scene_harness.py:91-99`) vs `max_lines` 2 in previews (`look_renderer.subtitle`, `elements.json`) | the band computed from max_lines × line height + edge offset, shared by the harness, probe and preview (F50) |
| Zones | lower-case names (`R/standards.md`) vs D2 upper-case "only allowed" (`R/visual-director-system.md`, `R/scene-visual-planning.md`) | D2's vocabulary; rewrite `standards.md` to it |
| Duration tolerances | outline ±10 % total, ±15 % words (G1, G4); script ±20 % total (`script-writing.md:29`; literal `0.2` in `validation.py:177` and `production.py:222`); ±25 % words (`config.WORD_BUDGET_TOLERANCE`, but "(±25%)" hardcoded in the message at `validation.py:173`); scene 20–90 s (`script-writing.md:24`) vs 10–120 s (G2) | config constants, with messages built from them and exported to the prompts |
| Clip length | 4–20 s, max 30 (D0, `output-spec.md:8`, and 4 more prompt files); schema `est_seconds ≤ 45` (`schemas/plans.py:48`); 4–20 not enforced in code (inferred) | one constant, validated, exported |
| Sync slack | tolerance 0.35 (config); builder ±0.2 (`scene-builder.md:24`); audio-fit +0.2 (`production.py:182`); probe "too long" 1.5 s floor (`layout_probe.py:264`) | name each one in config, with what it's for |
| Loudness | check −16 LUFS ±1.5 with peak −1.0 dBTP (`production.py:292,295`); mixer −16 with peak −1.5 (`assemble_clips.py:151`) | one loudness block in config |
| Pause length | "600 ms" (`R/audio-ssml.md:14`); `narration.PAUSE_MS=600` (`narration.py:137`); `preferences.pause_ms` default 600 (`schemas/requirements.py:81`) | the preference; drop PAUSE_MS |
| Rounds and score | `MAX_CRITIQUE_ROUNDS=3` (config) vs `ChangeRecord.iteration le=3` (`schemas/reviews.py:110`); 25/10/3 in the `TIER_PENALTY` constant + description (`reviews.py:39`) + error message (`:92`) + `critique-protocol.md:22` | config constants; descriptions and messages built from them |
| Music and transitions | −24 dB in `assemble_clips.py:231`, `media.py:149`, `requirements.py:60`; 0.5 s in `assemble_clips.py:164`, `media.py:143`, `requirements.py:58` | the schema defaults; drop the tool's `.get` fallbacks |
| Reshuffle seed and groups | seed 2³¹−1 (`api.py:191`) vs 999999999 (`Reshuffle.tsx:92,100`); groups in `video_settings.RESHUFFLE_GROUPS`, `api.py:192` (Literal) and `Reshuffle.tsx:27-31` | served by the API |
| Starter templates | "7 starters" (`R/requirements.md:39`) vs 12 files in `templates/template_kit/templates/` (not all confirmed as starters) | count from the folder |
| Stage order | `checkpoints.py:11` (no template); `run_views.py:29` and `status.py:119-125` (requirements → template); `driver.py:44,49` (template first) | one ordered list |
| Timeouts | ANSWER_SECONDS 600 and VOICE_SECONDS 600 (`console_permissions.py:31,175`); MCP 630000 (`sandbox.py:175`) and `630_000` (`:248`); "10 Minutes" in text (`console_permissions.py:253`) | one constant; the MCP timeout = (ANSWER_SECONDS + 30) × 1000 |
| Manim version | `pyproject.toml` pin; `config.MANIM_VERSION`; `preflight.py:43` default `--pin`; "0.20.1" in 6 prompt files, the skill folder name and `SKILL.md:15-16` | `config.MANIM_VERSION`, generated into prompts; preflight imports it |
| Approach default | "visual_intuition" in `cli.py:86`, `validation.py:85-86`, `driver.py:292` | one constant |
| REFERENCES_DIRECTORY | `config.py:40` and `visual_director.py:28` | import from config |

## B. The same rule repeated across prompts (drift risk)
| Rule | Where | Recommendation |
|---|---|---|
| 0.35 s sync tolerance | `audio-refactorer.md:55`, `video-critic.md:29`, `audio-ssml.md:55` | a generated "LIMITS" block |
| 0.3 s lead-in, ≥ 0.8 s hold | `standards.md:12,14`, `audio-ssml.md:60`, D13, `codegen-system.md:37`, `video-critic.md:41`, `output-spec.md:375` | the LIMITS block (the code already reads config) |
| 4–20 s per clip | `audio-refactorer.md:38`, `plan-critic.md:28`, `audio-ssml.md:61`, `scene-visual-planning.md:11`, D0, `output-spec.md:8` | the LIMITS block, plus a validator |
| ≤ 3 rounds or attempts | `SKILL.md:24`, `CLAUDE.md:13-14`, the plan-critic and video-critic descriptions, `critique-protocol.md:27,127`, `scene-production.md:13-15,23,28`, `scene-visual-planning.md:51,55`, `audio-refactorer.md:51` | say "the round cap" once, with the number generated |
| 2560×1440 / 480p | `SKILL.md:35`, `scene-production.md:13,18,35`, `standards.md:4`, `video-critic.md:3,31`, `scene-builder.md:33`, `CLAUDE.md:13`, `driver.py:488,528` | generated from config |
| "Manim CE 0.20.1" | `plan-critic.md:10,29`, `scene-planner.md:8`, `scene-builder.md:9`, `codegen-system.md:3`, `visual-director-system.md:3`, `scene-visual-planning.md:54`; the bump steps in `SKILL.md:36-41` don't list them | generated from `MANIM_VERSION`; or say "the pinned Manim" |
| Models and effort | agent frontmatter (test-checked against config) and prose in `CLAUDE.md:20-22` (not checked) | generate the prose or drop the model names from it |
| ≤ 2 text blocks + 1 diagram; 0.5-unit margin | `standards.md:4,11`, `plan-critic.md:31`, `scene-visual-planning.md:42` | the margin from the template's safe area |
| Animation durations (Write 0.8–1.5, Transform 0.8–1.2, FadeOut 0.4–0.6) | `standards.md:12`, `audio-ssml.md:57`, `transitions.md:7` | one table, referenced |
| Frame sampling max(2 s, len/36), 3 sheets | `video-critic.md:16` and `production_commands.py:153` | the CLI prints what it sampled |
| Prompt-only limits: "2 look passes", "same finding after 2 fixes" | `scene-builder.md:35,40` | fine as prompt rules, or name them in config |

## C. Values that should come from the brief, template or context
| Value | Where | Should come from |
|---|---|---|
| Audience "beginner", "high-school math" | `R/topic-list.md:9,17,30` | `brief.audience`, `technical_complexity` |
| "ELI5 / Feynman" style for every scene | `R/standards.md:23-29`, `script-writer.md:28` | `brief.style` + approach |
| Pause caps 0.6 s per break, 1.0 s per clip; constant pace | `agents/audio-refactorer.md:43-44` (a dated user rule) | preferences (pause cap, pace rule) |
| Prosody ranges (rate 85–110 %, ±6 dB; delivery 90–95 % and 103–106 %) | `R/audio-ssml.md:15,38` | relative to the template's voice speed |
| Outline input defaults (5 min, "medium") | `R/outline-*.md` INPUTS | the brief (always given) |
| Index scene s01 of 10–25 s; "s01" treated as first | `script-writing.md:21`, `validation.py:245` | fine as a product rule; one constant |
| Font sizes 24/28 in an example | `critique-protocol.md:84-85` | mark it as an example, or take from the template |
| Fixed English phrases required ("empty canvas", "The scene ends with") | `validation.py:122-124` | fine while English-only; tie to the prompt text (VP rules) |

## D. Fallbacks and defaults that hide failure
| Behaviour | Where | Recommendation |
|---|---|---|
| Unknown TTS provider becomes Polly | `app/narration.py:309-311`, `templates.py:156,213` | raise on an unknown provider |
| `TEXT_2_SHORTS_TTS` default not checked against choices | `config.py:66`, `cli.py:96-99` | validate env at config load |
| `int()` of FPS and PARALLEL at import; the range checked only at `final`; PARALLEL=0 breaks the executor (inferred) | `config.py:75,77`, `production_commands.py:114`, `utilities.py:72` | validate env at config load with a clear message |
| Corrupt `preferences.json` → defaults | `preferences.py:17` | use `validate_preferences`; fail loudly |
| Usage cache missing or corrupt → no gate; missing status → "allowed" | `usage.py:52-59` | treat unknown as "unknown" and say so on Home |
| `claude auth status` failed or timed out → "not signed in" | `auth.py:27` | a distinct message for "couldn't check" (C9 in an older audit) |
| Speech-marks failure → beats unsynced with a warning only | `narration.py:363`; Google InvalidArgument → plain text (`:392`) | surface it in sync.json as "unchecked" (it is) and in `voice` output |
| AWS region falls back to us-east-1; template_kit reads only AWS_REGION | `narration.py:333`; `template_kit narration` 222, 275 | one region resolver |
| Missing font → Pango default, silently | `generate_preview.py:205-209` | warn |
| Fonts fetched from the `google/fonts` main branch, unpinned | `generate_preview.py:61` | pin a commit |
| No timeout on the gates subprocess, run_or_explain, ffprobe/ffmpeg checks, preflight | `scene_code.py:200`, `utilities.py:47`, `production.py:233,269,300`, `run_workspace.py:49` | add timeouts |
| Rate function unknown → `smooth` | `R/codegen-system.md:139` | fine (documented) |

**Environment overrides that exist:**
- `TEXT_2_SHORTS_RUNTIME_TEMPLATE`
- `TEXT_2_SHORTS_TTS` (polly)
- `TEXT_2_SHORTS_FPS` (120)
- `TEXT_2_SHORTS_PARALLEL` (4)
- `TEXT_2_SHORTS_SESSION_JAIL` (flag)
- `AWS_*` and region (us-east-1)
- `PATH`

Nothing else can be overridden: port, logs, artifacts folder, timeouts and limits are all fixed.

## E. Assumptions that limit flexibility or scale
- **Landscape 16:9 only**, despite "Shorts" in the name.
  - `FRAME_HALF_HEIGHT=4.0`, the preview sizes, and "2560 × 1440" in the UI.
  - `scene_harness.py`'s `PORTRAIT_RESOLUTIONS` is dead code, and D2 mentions "Portrait renders".
  - Decide: support 9:16 end to end, or delete the dead paths.
- **English only:** the voices are filtered to `en-` (`web/voices.py:76-77`); `narration.py`'s symbol, unit and
  abbreviation tables are English (some units are ambiguous single letters: m, s, A, N); "plain spoken English" in
  `standards.md:18`; the Brief has no language field.
- **Two TTS providers, one in the UI:** the web voice catalogue, previews and custom voice checks are Polly-only. The
  frontend forces Google drafts back to Polly (`NewRun.tsx:95`, `VoiceStudio.tsx:149`), while `.env.example` says
  Google works. Google's tier is fixed to `neural2`.
- **One machine, one user, one process:** sessions, TURNS, PROMPTS and ALLOWED, the run-page cache, the log budget and
  the voice-list cache all live in memory. Localhost only; `claude auth` decides the account; the bwrap jail uses this
  $HOME. One `usage.json` for all accounts. One shared `runtime-environment/template` folder that every run's template
  is copied into (concurrent runs with different templates may collide; inferred).
- **IDs:** `sNN` / `sNNcMM` everywhere (`clip_id[:3]`, the glob `s[0-9][0-9]`), so at most 99 scenes.
- **Fixed port 8765** (`--port` only); artifacts inside the repo.
- **Delivery ignores the template's `frame` element** (intended, but `elements.json` still offers 5 frames: F35).

## F. Brittle text
- Logic keyed on messages: `approvals.py:112`, `driver.py:145`, `driver.py:480` (use codes).
- Section numbers in prompts: `R/codegen-task.md:8` ("sections 6-8 … 9 … 10"); `critique-protocol.md:108,111` has two
  steps numbered 7.
- Anecdotes and metrics written into rules: `scene-planner.md:32` ("~154k tokens", added by me today);
  `audio-refactorer.md:23` ("Fourier run"); dated user rules ("2026-12-01").
- `video-critic.md:30`: a "V-G2 note" row in the Basic table.
- The plugin data folder name `text-2-shorts-runtime-environment-inline` (`sandbox.py:28`) must match `plugin.json`:
  derive it.
- Copies that must stay identical (`runtime-environment/template/look_renderer.py` and the logo) with nothing checking.
- Duplicated helpers: `luminance` and `background_colour` in `video_settings.py:232,250` and `look_renderer.py:83,360`,
  with different hex parsing.

## G. Intentional and fine as fixed (keep)
- **Security lists:** WRAPPERS, SHELL_OPERATORS, the SSML tag allowlist, allowed hosts, the bwrap mounts.
- **Product rules kept in code:** contrast ratios (4.5, 3, 7), the brand mark geometry, z-orders, the tier and score
  formula, and the D/CG/VP rule texts.
- **Operational constants:** console coalescing and heartbeats, the render timeouts (7200, 3600, 300 s), log rotation
  (5 MB × 3), frontend poll intervals, and the Claude Code minimum versions.
- **Model ids in config** (test-checked against agent frontmatter); the Manim pin in `pyproject.toml`.
- **The outline references generated from `approaches.py` and `_shared.py`:** the pattern to copy for everything in B.

## Recommended improvements
| # | Change | Fixes |
|---|---|---|
| 1 | **The SAFE AREA brief prints the whole safe area** (x/y min/max, including the subtitle band's top), computed once in `video_settings.safe_area()`; the probe reads the same function, with its margin and the brand band, from `TEXT_2_SHORTS_LOOK` | headline 1, 6; F50 |
| 2 | **One speaking-rate source**: `pace → wpm` from the template's `base_wpm × rate`; `script.target_wpm`, `_shared.py` and `requirements.md` read it; the 200/220 cap agreed | headline 2; F28 |
| 3 | **Length rules made consistent**: the Brief default from `MINUTES`; the topic count from minutes and the approach's segment range; drop "> 6 minutes"; allow longer segments, or more of them, for long videos | headline 3 |
| 4 | **A `LIMITS` block generated from `config.py`** (formats, fps, tolerance, lead-in and hold, clip range, rounds, Manim version) and included in the references, the way the outline references are generated today; delete the copies in B | headline 4; B |
| 5 | **Delivery format constants** (`FINAL_WIDTH/HEIGHT`, the draft quality imported by the gates); served to the frontend by the API; stale 720p30 text removed | headline 4 |
| 6 | **Fix the prompt contradictions**: zone vocabulary; scene-builder's command, import and timing rules; X3 vs CG6; "who refactors"; numbering | headline 5, 10; F |
| 7 | **Error codes instead of message matching** in approvals and driver | headline 7 |
| 8 | **Fail loudly**: unknown provider, bad env values (validated at config load), corrupt preferences, an unknown usage state, missing fonts; timeouts on the subprocesses that have none | D |
| 9 | **Audience and style from the brief** in topic-list.md and standards.md | headline 9; C |
| 10 | **Config constants for the media checks** (loudness, peak, silence, black, A/V slack) and the duration tolerances, with messages built from them | A |
| 11 | **Frontend enums from the API** (approaches, reshuffle groups, engines, text limits, minutes) | A |
| 12 | **Decide the product scope**: 9:16 support or remove the portrait code; language field or keep English-only; Google in the UI or drop it | E |
