# Fourier run: log review (2026-12-02)

A review of every log the Fourier run left, written up before any change is made. It adds to
`fourier-run-notes-2026-12-01.md` (F1–F54). New findings are numbered **F55–F82**. A finding that only adds
numbers to an earlier one keeps its old F-number.

## Sources and method
| Source | Size | What it holds |
|---|---|---|
| `artifacts/logs/backend.log` (+ `.1`), `frontend.log`, `runtime.log` | 6.9 MB | the web server: requests with durations, errors, browser reports |
| `scratchpad/serve.out`, `scratchpad/events.log` | 12 MB | the server's stdout; the monitor's event stream |
| `<run>/logs/runtime.log`, `scenes/s0{1,2,7}/logs/runtime.log` | 0.5 MB | the CLI: validate, voice, task, accept, preview, final |
| `<run>/console.jsonl`, `log.jsonl`, `mistakes.jsonl`, `decisions.jsonl`, `state.json`, critiques | 2.7 MB | console turns, prompts, hook log, ledger |
| Claude Code transcripts: main session + 95 subagents | 86 MB | every tool call, error, timing and token count |

Three read-only agents aggregated these with grep, jq and Python, one per source. I then re-checked their main claims
against the raw files:
- 14,545 run-detail calls, 7,720 of them over 1 s, the slowest 117 s
- 75 MCP idle aborts after 300 s
- `spend_usd` $1,350 against $70.71 actual
- the `voice` refusal logged from `scenes/s01`
- `scene_code.py` missing from the video fingerprint

Run window: 2026-12-01 15:20 to 2026-12-02 12:20. Spend per Claude Code was **$70.71** (Opus $53.96, Sonnet $10.15,
Haiku $6.60).

## Headline
1. **Permission prompts still break unattended runs (F55, reopens F26).** Claude Code has a second MCP limit, a
   **300 s idle timeout**, that the F26 fix didn't cover. Each abort left a dead prompt holding a slot for 10 minutes,
   and 4 dead slots locked out every agent:
   - 33 aborts and 100 "Too many permission prompts" denials
   - the video-critic failed 34% of its tool calls
   - about 150 agent-minutes were lost
2. **The website slows down as a run grows and stalls during renders (F56, F57).**
   - The run page's poll went from 53 ms to 1.9–3.1 s on average.
   - During `final`, the server logged nothing for 1–2 minutes, and requests then took 20–117 s.
   - The browser kept sending a new poll every 5 s on top of the ones still waiting.
3. **The run session's context was never reset (F65).** It grew from 37k to 546k tokens over 19.5 h with no
   compaction, giving 62.7M cache-read tokens on Haiku. Planners re-read the full reference set on every run (F66):
   about 154k cache-write tokens each, 19 times.
4. **Some reports say "fine" when they aren't:**
   - The video critique fingerprint ignores `scene_code.py`, so a code fix after a pass is never critiqued again (F70).
   - `mistakes.jsonl` is 73% "pass" rows (F74).
   - Failed commands aren't logged by the hooks at all (F73).
   - The two usage-limit stops were logged with an empty reason (F59).

## Findings

### Failures and errors
| # | Observation (evidence) | Cause | Recommendation |
|---|---|---|---|
| **F55** (S1, reopens F26) | 33 × `MCP server "faraday" tool "permission" sent no response or progress for 300s; aborting … set CLAUDE_CODE_MCP_TOOL_IDLE_TIMEOUT` (01 21:09 to 02 11:06), then 100 × `Too many permission prompts are open at once` (91 of them between 01:00 and 03:00). Video-critic: 116 errors in 343 calls; scene-builder: 32 in 344. | `MCP_TOOL_TIMEOUT=630000` doesn't cover Claude Code's separate idle timeout. `ask()` keeps the aborted prompt in `PROMPTS` for its full 600 s, and `MAX_WAITING=4` is shared by up to 7 parallel agents. | Set `CLAUDE_CODE_MCP_TOOL_IDLE_TIMEOUT` (> 600000) in the jail. Free the slot when the HTTP client disconnects. Make `MAX_WAITING` per agent, or raise it to match parallelism. |
| F59 (S2) | `ERROR … Claude Code stopped (exit 1): ` with an empty reason at 20:31:53 and 21:12:24. The UI showed "Claude Code Stopped Unexpectedly". The real reason, "You've hit your 5-hour limit · resets 1:30am" (429), appeared only in the monitor's stream. | The turn's last `result`/error text isn't put in the log line (`console.py:~473`). | Log the last result text. Show the limit as a usage pause with its reset time. |
| F64 (S3) | 4 × `Permission prompt tool returned an invalid result. Expected a single text block…` (scene-planners, 17:39–18:25). Each time the agent was Writing a large `/tmp/claude-1002/*ep.txt` draft, and it then re-sent the whole draft. | Inferred: the `allow` reply echoes a large `updatedInput`. | Reproduce with a ~30 KB Write. Reply `allow` without echoing the input, if Claude Code accepts that. |
| F67 (S3) | `Sandboxed command is too long … limit 131071` for a 154,256-byte heredoc (17:02). | Files written through Bash (F22). | Covered by F22 (856cc0c). Verify on the next run. |
| F72 (S4) | 10 × `task … stopped: BrokenPipeError` (agents piping through `\| head`), besides F34's 5 for `plan-task`. | `cli.main` doesn't catch BrokenPipe. | Catch BrokenPipe in `cli.main` (one place, every command). |
| F75 (S3) | 5 changes.json schema failures, `Extra inputs are not permitted` (01:55 ×3, 03:21). | `next` says "record … (what changed, files, rendering, audio timing, sync, validation)", and the session used those words as field names. | Have the hint name the real `ChangeRecord` fields. |

### Breakdowns and stalls
| # | Observation | Cause | Recommendation |
|---|---|---|---|
| **F57** (S2) | No log lines from 10:56:50 to 10:58:44 or from 11:29:11 to 11:30:28 (both during `final`). Queued requests then took 20–117 s; the console request took 74.8 s instead of 34 ms. | Renders use every core. The page sends a new poll every 5 s even while the last one is unanswered. | Run renders with `nice`/`ionice`. The page skips a poll while one is in flight. Run `final` as a server job (F53). |
| F61 (S3) | 7 server start-ups. All but two were followed within 2 s by `401 Sign in to continue`. The turn started at 16:31:34 never finished (orphaned, F31, fixed in e92d26f). No shutdown line exists anywhere. | Sessions live in memory; shutdown isn't logged. | Log shutdown and the turns it stopped. Optionally keep sessions in an owner-only file across restarts. |
| F79 (S3) | The run session twice blamed a "permission server stall" (03:15, 11:06); in fact the prompts were waiting for the user. | The deny or abort text doesn't say the user wasn't there. | Deny with "the user did not answer within 10 min (away?)". With F55 fixed, idle aborts stop. |

### Dead loops and repeated execution
| # | Observation | Recommendation |
|---|---|---|
| F71 (S3, extends F32) | Turn 34: `usage-ok ; next` 5 times in 40 s just to write five changes.json records. `usage-ok` was called 13 times in the run. | One `usage-ok` should cover a turn or a time window. Don't gate steps that only write files. |
| F25 (fixed a80da6b) | Script: 6 critic rounds on 2 script versions. | Done. |
| F34 + F68 (S3) | `plan-task` ran 40 times for 7 scenes (s04 ×10). 448 of 893 subagent Bash calls page output through `head`/`tail`/`sed -n`. 62 results were "persisted-output" (a 120 KB brief). 5 Reads of plan.json hit `exceeds maximum allowed tokens (25000)`. | Write the briefs to files the agents Read once. Give the CLI section views (`plan-task --section`, `show plan sNN --clip`). Keep plan.json under 25k tokens. |
| F66 (S2, cost) | Planners and critics re-read the full reference set every run: `critique-protocol.md` 27 times, 8 references 9–12 times each, about 154k cache-write tokens per planner run. About half of the 19 planner runs were refactors. | Refactor runs get a delta brief (the issues and the affected clips), not the full reading list. |
| F10 (fixed 856cc0c) | The `mktemp`/`addsitedir` launcher ran 25 times, still 3.5 h after F8 was fixed, causing 17 prompts. | Done (CLAUDE.md rule). Verify on the next run. |

### Fallbacks and recovery
| # | Observation | Recommendation |
|---|---|---|
| F22/F21/F51 (fixed 856cc0c; numbers) | Subagent Bash: 791 of 893 calls start with `cd … &&`; 151 heredocs; 185 Python writes; 176 `$TMPDIR` uses. Only 87 Write/Edit calls. 33 plan.json writes went through Bash/Python, so 0 plan mistakes were recorded while the CLI logged 8 failed plan validations. 95 prompts were for `text-2-shorts` itself (allow-listed, but hidden behind `cd`). | Done in code and docs. Measure on the next run: `cd`-prefixed share, prompts per hour. |
| F69 (S2, explains F47) | `voice` refused "CP2 not approved" at 20:40:57 because an agent ran it from `scenes/s01`, where `.` is not the run. The same happened with `plan-task` in s02 and `hash` in s07. Those three are the only scenes with their own `logs/`. | Every CLI command resolves the run root upward (the nearest folder with `state.json`), or refuses: "not a run folder". |
| F78 (S2) | The video-critic's frame grabs to `/tmp/claude-1002/*.png`: 36 of its 42 Reads were denied. One agent retried the same Read 5 times in 14 s. 64 of its blocked Bash calls were ffmpeg/ffprobe. | A `text-2-shorts frames . sNN` command writing to `scenes/sNN/work/frames/`. Allow Read inside the run folder. |
| F80 (info) | Each of the 4 account switches showed "Claude can't use thinking from another organization". | Note only: switching accounts drops earlier reasoning; waiting for the reset keeps it. |

### Limitations
| # | Observation | Recommendation |
|---|---|---|
| **F65** (S2, cost) | One Haiku session for the whole run: context grew from 37k to 546k tokens with 0 compactions, giving 62.7M cache-read and 3.2M cache-write tokens. Costliest turns: 16:56 (60 min, $12.73), 18:14 ($10.39), 01:31 (109 min, $10.15). | Start a fresh session at each checkpoint (state.json carries the state). Or compact when the context passes ~200k. |
| **F70** (S2) | The video critique's `reviewed` hash for s02–s05 is the same in round 1 (revise) and round 2 (pass), although the code was patched (s04 re-accepted at 02:40). | `scene_fingerprint` hashes the plan, look, audio and drawing, not `scene_code.py`. Add the accepted code's hash, so a code change needs a new critique. |
| **F77** (S1 for F17) | 1,136 of 1,211 `log.jsonl` rows have `agent: null`, and log.jsonl is missing 20 of 95 Agent calls. | Check whether PreToolUse events carry `agent_id` for subagent calls in this Claude Code version. The F17 guard depends on it (the Phase-6 check "approve guard (agent_id)" is still open). If they don't, the guard needs another signal. |
| F76 (S3) | `state.attempts` stayed `{}` for the whole run, so no loop cap ever counted. | Check that `count_attempt` is called on the failure paths (sync, build, review) and that MAX_ATTEMPTS can fire. |
| F82 (S4, inferred) | The pass rule differs between critics: s06's video critique passed at 70 with 3 issues, while plan rounds at 72 and 75 were "revise". | Check that the rubric thresholds are intended (basic issues vs score), and document them in critique-protocol.md. |
| F27 (fixed c84570d; numbers) | `spend_usd` is $1,350.03 against $70.71 real (19×). | Done for future turns. Reset this run's value with a one-off correction. |

### Delays and performance
| # | Observation | Recommendation |
|---|---|---|
| **F56** (S2) | `GET /api/runs/<run>`: 14,545 calls; 7,720 over 1 s, 82 over 5 s, 13 over 30 s, slowest 117 s. Hourly average: 53 ms at 15:00, 1.46 s at 20:00, 1.9–3.1 s after 04:00. The run folder is 452 MB with 2,360 files. | Cache `run_detail` keyed on the change time of the ledger and plan files. Return 304 with an ETag when nothing changed. Don't walk media folders on each poll. |
| **F58** (S3) | 1,440 requests an hour all night (run detail and console, each every 5 s), including 21:12–01:31 when nothing ran. That's about 40% of a core (inferred). | Poll every 30–60 s when no turn runs, and pause while the tab is hidden (`document.hidden`). |
| Stage timing | Outline 3 min · script 6 min · CP1 loop 28 min · plans 2 h 48 min (+21 min polish) · voice 31 min (failures) · builds and previews 19:52–01:48 (incl. a 4 h 19 min usage outage) · video critics 1 h 14 min · CP3 waited 7.5 h for the user · final ~45 min, then a 7 min re-mux. | Plans and builds dominate: see F33/F48 (pipelining) and F66 (smaller briefs). |
| Subagent time | scene-builder 27 runs (median 5.6 min, max 38.9); scene-planner 19 (4.2, max 19.9); video-critic 15 (6.1); plan-critic 16 (1.8). The main session waited 501 agent-minutes in all. | As above. Planners use 76% of spend (Opus): moving refactor passes to Sonnet is a policy decision for the user. |

### Observability and noise
| # | Observation | Recommendation |
|---|---|---|
| F60 (S3, extends F7) | 94% of backend lines (30,305 of 32,351) are 200 OK poll lines. 344 `404 no such file` warnings, each logged twice. `backend.log` rotates at 5 MB × 3, so this run falls out of rotation in about 4 days. `serve.out` repeats every line and keeps the sign-in tokens in plain text. | Log successful polls at DEBUG and 404s for optional files at DEBUG, once. Keep run-scoped logs in the run folder. Don't write tokens to captured output (or note that `serve.out` holds them). |
| F73 (S3) | Failed Bash calls never appear in the hook log: e.g. `task . s01` at 19:52:27 and `accept` at 20:08:31 have no line. | Add a `PostToolUseFailure` hook (or log in PreToolUse) so failures are visible. |
| F74 (S3, extends F23/F24) | `mistakes.jsonl`: 60 rows, 44 "pass" (73%), 33 duplicates. About 22 rows credited to agents were host-run accept/preview. | Record failures only, de-duplicate per agent run, and attribute host runs to "host". |
| F62/F63/F81 (S4) | 6 × `409 Claude is still working` (then stop and a new turn). 35 × `GET /api/console-permission → 405` at each turn start. Stops wrote two end rows. | A single "stop and send" call. Answer the MCP stream probe quietly. Write one end row per turn. |
| F11, F18 (numbers) | 12 × `console/follow 409` at turn ends; 16 extra "Turn Finished" rows before 16:38. | As in the notes (F18's spend part is fixed). |

## Recommended changes, by priority
**P0: stability and correctness** (each is small)
1. F55: set `CLAUDE_CODE_MCP_TOOL_IDLE_TIMEOUT` in the jail; free a prompt's slot on disconnect; per-agent `MAX_WAITING`.
2. F69: commands find the run root, or refuse.
3. F70: put the scene code's hash in the video fingerprint.
4. F77: verify `agent_id` on subagent PreToolUse events (the F17 guard relies on it).
5. F57: `nice` renders; no overlapping polls.

**P1: performance and cost**
6. F56 + F58: cached run detail with ETag; idle and hidden-tab poll backoff.
7. F65: fresh run session per checkpoint (or compaction).
8. F66 + F34/F68: delta briefs for refactors; briefs as files; section views; plan.json under 25k tokens.
9. F71: usage-ok covers a turn; no gate for file-only steps.
10. F59 + F79: say why a turn stopped (usage limit with reset time; "user away").

**P2: efficiency and observability**
11. F73, F74, F60: log failures; clean mistakes; quiet poll logs; run-scoped logs.
12. F78: `frames` command into the run folder.
13. F72, F75, F76, F62/F63/F81, F64: BrokenPipe, real field names, loop counters, console cosmetics, large-Write reply.
14. One-off: correct this run's `spend_usd` to Claude Code's $70.71.

**Measure on the next run** (to confirm today's fixes): prompts per hour and the `cd`-prefixed share (F51), Bash
writes vs Write/Edit (F22), launcher use (F10), spend vs Claude Code (F27), critic rounds per CP1 reply (F25), and
the voice tool on the host (F37).

## Status after the fixes (2026-12-02)
| Finding | Result | Commit |
|---|---|---|
| F55 | MCP server config gets a per-server `timeout` of 630 s (what the abort message asks for); `MAX_WAITING` 4 → 8 | fdf03fc |
| F69, F72 | `cli.main` resolves the run upward from any subfolder; BrokenPipe is quiet | c4f1484 |
| F70 | `scene_code.py`'s hash is part of the scene fingerprint | 8f83e2e |
| F77 | **Not a guard failure**: Claude Code sends `agent_id`/`agent_type` on subagent hooks (its schema says so); log.jsonl now records the caller | 1d169c3 |
| F57 | renders start under `nice -n 10`; `useApi` never stacks a reload on a request in flight | d642002 |
| F56 | `run_detail` cached on its input files' stats + usage.json + the minute: 1.0 ms cached vs 1.6 s cold | ad7d5ec |
| F58 | covered by F56 (a poll costs 1 ms; hidden tabs already skipped) | — |
| F60 | successful GETs at DEBUG; any request over 1 s is a WARNING | 0e03c35 |
| F59 | the log carries the turn's last error; no vaguer second line | 0816094 |
| F79 | covered by F55 (the idle aborts caused the "stall" wording; our own timeout text already says the user did not answer) | — |
| F66 (+F34 repeats) | planner refactor/request modes skip plan-task and the reading list | 9c22b76 |
| F71 | the usage gate asks only before subagent steps | 2f35bd3 |
| F73 | `PostToolUseFailure` hook logs failed calls | a9849a9 |
| F74 | **Partly wrong**: pass rows are by design (every judgement; passes mark a mistake fixed). The duplicates were F24: only writes are validated now | df359eb |
| F75 | the changes.json hint names the real fields | dabb49d |
| F76 | **Not a bug**: every success clears its attempt key, and every loop ended in success | — |
| F78 | `Read(//tmp/**)` allowed (the jail's /tmp is a private tmpfs) | 115e5d2 |
| F27 one-off | this run's `spend_usd` set to Claude Code's $70.71 | data only |
| Open | **F65** (fresh session per checkpoint vs keeping chat instructions: the user's call; compaction settings are undocumented); F61 (sessions across restarts); F62/F63/F81 console cosmetics; F64 (large-Write reply, needs a repro); F68 (section views, plan.json < 25k tokens); F82 (rubric thresholds) | — |
