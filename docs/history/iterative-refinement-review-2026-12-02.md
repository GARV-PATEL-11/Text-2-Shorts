# Iterative refinement and self-correction: where and how (review, 2026-12-02)

Findings only. Nothing has been changed yet. The sources are the prompts, references and code as they are now:
- `runtime-environment/agents/*.md`
- `skills/text-2-shorts-produce/SKILL.md` and `references/*.md` (shortened to R/ below)
- `workspace/CLAUDE.md`
- `backend/app/workflow/{driver,critiques,validation,approvals,ledger,visual_director,scene_code,production}.py`
- `backend/app/commands/hook_command.py`
- `backend/tools/scene_gates.py`

Two read-only passes collected the evidence: one over what the prompts ask for, one over what the code enforces. The
load-bearing claims were then re-checked by hand: the round cap ends a loop quietly (`driver.py:192-197`), writers get
only 3 errors (`driver.py:305/330/372`), the rebuild task carries no findings (`scene_code.py:174-180`), and the
inconsistencies quoted below.

## The loop every generation stage should follow
1. **Generate** from the brief and the upstream artifacts.
2. **Self-check** against the stage's own checklist, which includes the critic's basic-tier criteria. Fix every
   failure, then check again.
3. **Validate** with the CLI gate until it passes.
4. **External review** by a critic (quality), the accuracy-reviewer (facts) or measurement (sync, media).
5. **Targeted fix**: the smallest change for each issue, keeping what already passed.
6. **Verify the fix**: re-run the self-check and the gate, and say per issue whether it is resolved.
7. **Re-review only what changed.**
8. **Stop rule**: passes, or the cap is reached. Then escalate to the user with the open issues, at that moment and
   not only at approval.

Today the steps the stages most often miss are 2 (the generator never sees the critic's basic criteria), 6 (nothing
asks the fixer to verify its fix) and 8 (an exhausted loop moves on quietly).

## Stage by stage
| Stage | Prompt / instruction | What exists today | Missing or inconsistent | Recommendation |
|---|---|---|---|---|
| **Template** | chosen by the user on the website; gate `validate_template` (driver.py:226) | gate only | nothing to refine; the user chooses | none |
| **Requirements**: brief.json, topics.md, content.md (written by the Haiku session) | R/requirements.md:21-35, R/topic-list.md | "do these steps internally" (topic-list.md:15); structure gates only (validation.py:38-75) | **No fact check of content.md**, the source of every later stage; topics are not checked against the brief's objectives; topic-list.md hard-codes "beginner", "> 6 minutes", "8-12 topics", "high-school math" (lines 9, 27, 30), overridden by one note (line 4) | Add a self-check loop to topic-list.md (check R1-R6 and objective coverage, fix, re-check). Run the accuracy-reviewer in a `content` mode before the requirements checkpoint. Make the hard-coded numbers come from the brief (minutes, audience). |
| **Outline** (CP0) | agents/script-writer.md:17, R/outline-<approach>.md | **The strongest loop**: build level by level, "fix every failure… run all checks again… repeat until every check passes" with AC1-4 and S1-S14 (outline-eli5.md:168-221); validate until it passes | No external review (no critic, no accuracy pass, only the user). Refactor mode reads only outline.json plus the request (script-writer.md:18): **AC/S checks are not re-run after a change**. No retry cap on validation fixes; the writer gets only `errors[:3]`. | Refactor mode re-runs AC/S on the levels it touched. Pass all errors (or a file of them). Add an attempt cap. Optional: a light accuracy pass on the outline's claims. |
| **Script** (CP1) | script-writer.md:20-38, R/script-writing.md, R/script-review.md | Self-review with script-review.md (7 points, script-writer.md:28); validate; accuracy-reviewer loop with a cap of 3 (driver.py:108-137, 336-341); script-critic **only when the user sends the script back** (critiques.py:98-120) | **The first draft is never critiqued for quality**. script-review.md has no stop rule and says "then run the accuracy-reviewer" (line 3), which the script-writer cannot do. **Who refactors?** critique-protocol.md:4 and script-critic.md:11 say "the session"; script-writer.md:33 and the code say the script-writer. Refactor mode doesn't re-run script-review.md. No rule for accuracy WARNs. The critique refactor is the last word (only accuracy re-checks it). After the review cap, a stale review is skipped until approval. | Give script-review.md the S-B basic criteria and a stop rule ("all pass"), and drop the reviewer line. Fix the "who refactors" wording. Refactor = fix → re-run script-review.md → validate → say per issue whether it's resolved. Optionally one critic round on the first draft before CP1 (cost: one Sonnet run). Say what to do with WARNs (fix if cheap, else list). |
| **Scene plans + SSML** (CP2) | scene-planner.md, R/visual-director-system.md, output spec K1-K13 (visual_director.py:81-85), R/scene-visual-planning.md, R/audio-ssml.md | Write mode: K1-K13 "run each check, fix, check again"; validate; plan-critic up to 3 rounds (driver.py:168-190) with §5 rules (B then G, keep strengths, never decline silently); accuracy loop per scene | **Regression introduced today (F66, 9c22b76): refactor and request modes skip plan-task, where K1-K13 live, so the self-check is not re-run after a fix.** SSML has style rules but no checklist (break sizes against animation durations are left to the critic, P-B4/P-G6). The planner doesn't get the previous scene's final picture, though the critic checks it (P-B9). Accuracy ERRORs are sent as "request mode — fix plan_review.json" (driver.py:127), but request mode means "apply the change request" (scene-planner.md:37). **An accuracy fix after round 3 is never re-critiqued** (exhausted returns []). | Put K1-K13 in a short reference that every mode re-runs on the clips it touched. Add an SSML checklist (each break ≤ cap; breaks fall where the plan holds; no rate changes). Give the planner the previous scene's exit state. Add a mode "accuracy: fix plan_review.json ERRORs". Allow one verification round after the cap when a fix arrives later (see Cross-cutting). |
| **Scene code** | scene-builder.md:29-45, R/codegen-system.md (X1-X12, S-SYNC) | Good loop: X1-X12 → `./check all` (static, probe, render) until exit 0; at most 2 look passes on frames; "the same finding after 2 fixes: change the construction"; "never claim a check you did not run"; `accept` re-runs in a jail; build cap 3, then a user hint (driver.py:437-452) | **A rebuild is blind**: the task carries change requests, accuracy notes and "start from it" (scene_code.py:174-180), but not the video-critique round, its strengths, or the last gate findings (`rmtree work/checks`, scene_code.py:138). No critic reads the code itself (only the rendered result). The reply format differs (codegen-system.md:346 vs scene-builder.md:44). | Rebuild tasks include the last critique round (issues and strengths) and the last gate findings, and ask "verify each issue is gone in a frame grab at its time". Make the reply format agree. |
| **Voice** (SSML → audio) | validation.py:237-244 | syntax and word match only | No check of pronunciation or prosody. Beats without timings are "unchecked", not problems. | After `voice`, compare the spoken text (Polly marks) with the narration: any word missing or added is an error. Treat unchecked beats as a warning the session must act on. |
| **Preview + sync** | audio-refactorer.md:20-56 | validate → voice → preview, "repeat while sync.json lists problems, at most 3 times"; measure only from sync.json; pause caps; beyond them, report a rebuild | Caps nest: 3 internal × 3 dispatches = up to 9 cycles (inferred). The driver passes `read: scene-production.md` (driver.py:499) but the agent reads audio-ssml.md. At the cap the driver sends the scene to the video critic while out of sync. Sync problems caused by the animation are still sent to SSML re-timing. | One cap: the agent's own 3, and the driver's counter counts dispatches that end out of sync. Out of sync after the cap → ask the user, not the critic. Send offsets beyond the pause caps to a rebuild automatically (the agent already reports them). Align the `read` list. |
| **Video critique** (CP3) + changes.json | video-critic.md, critique-protocol.md §4-5, driver.py:168-196 | Up to 3 rounds; rounds 2-3 check the change; the fix is routed by the session (sync → audio-refactorer, other → feedback + rebuild); a ChangeRecord before the next round; since F70 a code change makes the critique stale | The ChangeRecord is validated only for shape, not checked against what changed. A fix after round 3 is never re-critiqued. A recorded fix that changed nothing still spends a round (driver.py:193-195). A "V-G2 note" sits in the B table (video-critic.md:30). | ChangeRecord: `files_changed` must match the files whose hashes changed (check in `validate_changes`). Allow one verification round after the cap (cross-cutting). Move the note to the G table. |
| **Final** (CP4) | R/scene-production.md:34-38; production.py:229-310 | media checks (ERROR/WARN); delivery check | **No fix loop**: the driver goes to CP4 whatever the checks say (driver.py:524-540). ERRORs can be forced. No counter for a failed render. No review of the whole video (transitions, flow across scenes). WARNs are never acted on. | An ERROR → `next` hands out the fix (re-assemble, re-render the named scene) and blocks CP4 until clean, with an attempt cap. Optionally one "whole video" critic pass on a contact sheet across scene joins. Show WARNs with their timestamps at CP4. |

## Cross-cutting findings
1. **Generators don't see the rubric they'll be judged by.** Each has its own checklist (AC/S, script-review, K1-K13,
   X1-X12), but none checks itself against the critic's basic criteria (S-B, P-B, V-B). Every basic issue a critic
   finds is a round that a self-check could have saved. *Recommendation: each generator's reference ends with "before
   handing back, check the B-criteria of your critic", listing the criterion IDs.*
2. **Refactor modes drop the self-check.** Outline refactor, script refactor and plan refactor/request (since today's
   F66 edit) re-run only `validate`. *Recommendation: in every refactor, fix → re-run the self-check on what changed →
   validate → reply per issue "resolved / declined (why)".* This is the missing "verify the fix" step.
3. **An exhausted loop moves on quietly.** At the cap, `critique_state` is "exhausted" and the driver returns [] and
   carries on (driver.py:197). The open issues surface only when someone approves. *Recommendation: at the cap, `next`
   asks the user then (accept the issues, give a hint, or allow one more round), as the build loop already does
   (driver.py:437-452).*
4. **Fixes after the cap are never verified.** Late accuracy fixes, CP2 change requests and post-pass polish (F36) land
   on a critique with no rounds left. *Recommendation: a verification-only round that doesn't count toward the cap,
   allowed once per fix, which can only confirm the fix or list what it broke.*
5. **Uncapped loops:** validation fixes (outline, script, plan), the hook's write retries and final-render retries.
   *Recommendation: count them with the same `count_attempt` (cap 3, then the user).*
6. **Truncated feedback:** writers get `errors[:3]` and a rebuild gets no findings. *Recommendation: pass every error
   (or a file path to them) and the last round's issues and strengths, so each pass works from the full picture.*
7. **Quality threshold vs protocol:** critique-protocol.md:26 says G/X issues never trigger a refactor alone, but a user
   `quality_threshold` makes a G-driven score fail. *Recommendation: state the rule once. With a threshold, G issues
   count. Say so in §2.*
8. **Protocol text errors:** §5 has two items numbered 7 (lines 108, 111), and "Say which issue and why… never decline
   silently" sits under "Patch, never rewrite" instead of the decline rule.
9. **Nobody re-reads the file they wrote.** No stage says "re-open your final file and check it against the task before
   replying". It's cheap, and it catches truncated or merged writes (seen in the run: Bash heredocs, a 154 KB command
   that was too long).

## Recommended changes, in order
| # | Change | Where | Size |
|---|---|---|---|
| 1 | Refactor/request modes re-run the stage self-check on what changed and reply per issue "resolved/declined" (also restores K1-K13 after today's F66 change) | scene-planner.md, script-writer.md, critique-protocol.md §5; a short `R/plan-checks.md` holding K1-K13 | small |
| 2 | At a loop's cap, ask the user then (accept / hint / one more round) instead of moving on | driver.py `critic_loop`, sync and review loops | small |
| 3 | A verification-only round after the cap for a late fix (doesn't count toward the cap) | critiques.py, validate_critique, critique-protocol.md | medium |
| 4 | Rebuilds and refactors get full feedback: all errors, the last critique round's issues and strengths, the last gate findings | driver.py:305/330/372, scene_code.py:174-180 (keep `work/checks` as `checks.last`) | small |
| 5 | Each generator self-checks against its critic's B-criteria before handing back | script-review.md, output spec (K list), codegen-system.md | small |
| 6 | The final stage gets a fix loop: ERROR → fix step → re-check; CP4 only when clean (or forced) | driver.py:524-540 | small |
| 7 | content.md gets an accuracy pass and topics a coverage check before the requirements checkpoint | R/requirements.md, R/topic-list.md, accuracy-reviewer content mode | medium |
| 8 | Cap the uncapped loops with `count_attempt` | driver.py, hook_command.py | small |
| 9 | Fix the inconsistencies: who refactors the script; "then run the accuracy-reviewer"; the accuracy route says "request mode"; the audio-refactorer's `read` list; the reply format; the protocol numbering; the V-G2 note; topic-list.md's hard-coded numbers | the files named above | trivial |
| 10 | SSML checklist; spoken-text vs narration check after `voice`; previous scene's exit state for the planner; ChangeRecord checked against changed files | audio-ssml.md, production_commands.py, visual_director.py, validation.py | small-medium |
| 11 | Optional, costs a run each: a critic round on the first script draft; a whole-video pass at the final | driver.py, a contact-sheet critic | medium |

**Note on my own change:** #1 also repairs a regression I introduced today. F66 (commit 9c22b76) made planner
refactors skip `plan-task`, and that is where the K1-K13 self-check lives. Until #1 lands, a refactored plan is
re-checked only by `validate` and the critic.
