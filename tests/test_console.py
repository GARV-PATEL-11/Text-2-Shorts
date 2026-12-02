"""The website's console as a Claude Code terminal: events → entries, permission prompts answered from the page,
stop, modes and model, new session, @ files. Claude Code is replaced by small scripts; event shapes come from a real
turn (fixtures/console/turn-bash.jsonl, Claude Code 2.1.332)."""

import json
import os
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from app import sandbox
from app.web import console, console_permissions
from conftest import REPOSITORY_ROOT
from test_web import ORIGIN, run_at_cp1, signed_in, web  # noqa: F401  (fixture)

FIXTURE = REPOSITORY_ROOT / "tests" / "fixtures" / "console" / "turn-bash.jsonl"
EVENTS = [json.loads(line) for line in FIXTURE.read_text().splitlines()]


def read_all(run):
    reader = console.EventReader(run)
    return [entry for event in EVENTS for entry in reader.read(event)]


# ── events → entries ─────────────────────────────────────────────────────────────────────────────────────


def test_a_real_turn_becomes_a_tool_call_its_result_streamed_text_and_a_summary(tmp_path):
    entries = read_all(tmp_path)
    roles = [entry.role for entry in entries]
    tool = next(entry for entry in entries if entry.role == "tool")
    assert tool.tool == "Bash" and tool.input["command"] == "date +%Y > year.txt" and tool.id.startswith("toolu_")
    result = next(entry for entry in entries if entry.role == "result")
    assert result.id == tool.id and result.tool == "Bash" and not result.is_error
    assert result.text == "(Bash completed with no output)" and result.duration_ms is not None
    assert "thinking" in roles and "partial" in roles  # live indicators, never stored
    assert roles.index("result") > roles.index("tool")
    done = entries[-1]
    assert done.role == "system" and done.stats is not None
    assert done.stats.model == "claude-haiku-5-5" and done.stats.context_window == 1_000_000
    assert done.stats.context_tokens == 2 + 1001 + 30594  # the last request's input: the context in use
    assert done.stats.cost_usd == pytest.approx(0.0040609) and done.stats.tools == 1


def test_long_tool_output_and_inputs_are_cut_but_say_so(tmp_path):
    reader = console.EventReader(tmp_path)
    call = {
        "type": "assistant",
        "message": {
            "content": [
                {
                    "type": "tool_use",
                    "id": "t1",
                    "name": "Write",
                    "input": {"file_path": "a.md", "content": "x" * 50_000},
                }
            ]
        },
    }
    (tool,) = reader.read(call)
    assert len(tool.input["content"]) < 21_000 and tool.input["content"].endswith("characters cut]")
    output = {
        "type": "user",
        "message": {
            "content": [
                {"type": "tool_result", "tool_use_id": "t1", "content": [{"type": "text", "text": "y" * 50_000}]}
            ]
        },
    }
    (result,) = reader.read(output)
    assert result.text.endswith("characters cut]") and result.tool == "Write"


def test_compact_and_built_in_command_output_are_shown_but_the_summary_claude_reads_is_not(tmp_path):
    reader = console.EventReader(tmp_path)
    assert reader.read({"type": "system", "subtype": "status", "status": "compacting"})[0].role == "thinking"
    (boundary,) = reader.read(
        {
            "type": "system",
            "subtype": "compact_boundary",
            "compact_metadata": {"pre_tokens": 31657, "post_tokens": 10080},
        }
    )
    assert boundary.text == "Conversation Compacted (31,657 → 10,080 tokens)."
    assert reader.read({"type": "user", "message": {"content": "This session is being continued from…"}}) == []
    (output,) = reader.read(
        {"type": "user", "message": {"content": "<local-command-stdout>Compacted </local-command-stdout>"}}
    )
    assert (output.role, output.text) == ("system", "Compacted")


def test_a_failed_turn_is_an_error_with_its_stats(tmp_path):
    reader = console.EventReader(tmp_path)
    (entry,) = reader.read({"type": "result", "is_error": True, "subtype": "error_max_turns", "total_cost_usd": 0.5})
    assert entry.role == "error" and entry.stats.cost_usd == 0.5


# ── a turn's command ─────────────────────────────────────────────────────────────────────────────────────


def test_a_turn_runs_in_auto_mode_with_the_sessions_model_and_the_permission_tool(tmp_path):
    from app.config import SESSION_MODEL

    options = console.TurnOptions(
        mode=console.AUTO_MODE, permission_url="http://127.0.0.1:8765/x", token="t0k", config_dir=tmp_path
    )
    arguments = sandbox.console_claude_arguments("hello", "s-1", options)
    assert arguments[arguments.index("--model") + 1] == SESSION_MODEL and arguments.count("--model") == 1
    assert arguments[arguments.index("--permission-mode") + 1] == console.AUTO_MODE
    assert "--include-partial-messages" in arguments
    config = json.loads(Path(arguments[arguments.index("--mcp-config") + 1]).read_text())
    server = config["mcpServers"]["faraday"]
    assert server == {"type": "http", "url": "http://127.0.0.1:8765/x", "headers": {"X-Turn-Token": "t0k"},
                      "timeout": server["timeout"]}  # fmt: skip
    assert server["timeout"] > console_permissions.VOICE_SECONDS * 1000  # F55: the voice tool runs that long
    assert arguments[arguments.index("--permission-prompt-tool") + 1] == "mcp__faraday__permission"
    assert arguments[-2:] == ["--", "hello"]


# ── permission prompts ───────────────────────────────────────────────────────────────────────────────────

SLEEPY = "import time\ntime.sleep(30)\n"


@pytest.fixture
def running_turn(web, monkeypatch, tmp_path):  # noqa: F811
    runs, client = web
    signed_in(client)
    run = run_at_cp1(runs)
    script = tmp_path / "sleepy.py"
    script.write_text(SLEEPY)
    monkeypatch.setattr(console, "claude_turn_command", lambda *_args, **_kw: [sys.executable, str(script)])
    turn = console.start_turn(run, "go", base_url="http://127.0.0.1:8765")
    yield run, client, turn
    console.stop_turn(run)
    turn.finished.wait(15)


def ask(run, turn, tool, tool_input, results):
    call = {
        "jsonrpc": "2.0",
        "id": 7,
        "method": "tools/call",
        "params": {"name": "permission", "arguments": {"tool_name": tool, "input": tool_input, "tool_use_id": "u1"}},
    }
    thread = threading.Thread(target=lambda: results.append(console_permissions.handle(run, turn.token, call)))
    thread.start()
    return thread


def decision(reply):
    return json.loads(reply["result"]["content"][0]["text"])


def wait_pending(client, run, count=1):
    for _ in range(100):
        pending = client.get(f"/api/runs/{run.name}/console").json()["pending"]
        if len(pending) >= count:
            return pending
        time.sleep(0.05)
    raise AssertionError("no permission prompt appeared")


def test_the_permission_endpoint_answers_only_the_running_turns_token(running_turn):
    run, client, turn = running_turn
    path = f"/api/console-permission/{run.name}"
    init = {"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {"protocolVersion": "2025-11-25"}}
    assert client.post(path, json=init, headers={"X-Turn-Token": "wrong"}).status_code == 403
    assert client.post(path, json=init).status_code == 403
    ok = client.post(path, json=init, headers={"X-Turn-Token": turn.token})
    assert ok.status_code == 200 and ok.json()["result"]["serverInfo"]["name"] == "faraday"
    tools = client.post(
        path, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, headers={"X-Turn-Token": turn.token}
    ).json()["result"]["tools"]
    assert [tool["name"] for tool in tools] == ["permission", "voice"]
    note = client.post(
        path, json={"jsonrpc": "2.0", "method": "notifications/initialized"}, headers={"X-Turn-Token": turn.token}
    )
    assert note.status_code == 202


def test_the_voice_tool_runs_voice_on_the_host_for_the_running_turn(running_turn, monkeypatch):  # F37
    run, client, turn = running_turn
    calls = []
    done = lambda argv, **_: calls.append(argv) or SimpleNamespace(returncode=0, stdout="total narration: 4.2s", stderr="")
    monkeypatch.setattr(console_permissions.subprocess, "run", done)
    call = {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "voice", "arguments": {}}}
    result = client.post(f"/api/console-permission/{run.name}", json=call, headers={"X-Turn-Token": turn.token})
    assert result.json()["result"] == {"content": [{"type": "text", "text": "total narration: 4.2s"}], "isError": False}
    assert calls[0][1:] == ["voice", str(run)]


def test_questions_and_plan_approval_are_never_held_by_the_permission_tool(running_turn):
    run, _, turn = running_turn
    for tool in ("AskUserQuestion", "ExitPlanMode"):
        reply = console_permissions.handle(run, turn.token, {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
            "params": {"name": "permission", "arguments": {"tool_name": tool, "input": {}}}})  # fmt: skip
        assert decision(reply)["behavior"] == "deny"  # the page shows them; the user answers in the console


def test_stop_ends_the_turn_and_says_so(running_turn):
    run, client, turn = running_turn
    assert client.post(f"/api/runs/{run.name}/console/stop", headers=ORIGIN).status_code == 204
    assert turn.finished.wait(15)
    assert not console.is_busy(run)
    assert any(entry.role == "system" and "Stopped" in entry.text for entry in console.history(run))
    assert client.post(f"/api/runs/{run.name}/console/stop", headers=ORIGIN).status_code == 409  # nothing to stop


def test_clear_starts_a_new_session(web):  # noqa: F811
    from app.workflow.ledger import load_state, update_state

    runs, client = web
    signed_in(client)
    run = run_at_cp1(runs)
    update_state(run, lambda state: setattr(state, "console_session", "old"))
    assert client.post(f"/api/runs/{run.name}/console/clear", headers=ORIGIN).status_code == 204
    assert load_state(run).console_session is None
    assert console.history(run)[-1].role == "system" and "New Conversation" in console.history(run)[-1].text


def test_at_files_lists_the_runs_files_only(web):  # noqa: F811
    runs, client = web
    signed_in(client)
    run = run_at_cp1(runs)
    (run / ".console.lock").write_text("")
    found = client.get(f"/api/runs/{run.name}/console/files", params={"q": "scr"}).json()
    assert "script.json" in found and all(not name.startswith(".") for name in found)
    assert client.get(f"/api/runs/{run.name}/console/files", params={"q": "../"}).json() == []


# ── the whole path over real HTTP: Claude Code (a fake) asks Faraday, the page answers ──────────────────────


def test_the_turn_token_is_never_on_a_command_line(tmp_path):
    options = console.TurnOptions(permission_url="http://127.0.0.1:8765/x", token="s3cret", config_dir=tmp_path)
    arguments = sandbox.console_claude_arguments("hello", None, options)
    assert not any("s3cret" in argument for argument in arguments)
    config = arguments[arguments.index("--mcp-config") + 1]
    assert "s3cret" in Path(config).read_text() and (os.stat(config).st_mode & 0o077) == 0  # owner-only file


def test_a_prompt_for_a_turn_that_has_ended_is_denied_at_once(running_turn):
    run, _, turn = running_turn
    token = turn.token
    assert console.stop_turn(run)
    assert turn.finished.wait(15)
    assert console.running(run) is None, console.TURNS
    with pytest.raises(PermissionError):
        console_permissions.handle(run, token, {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {}})


def test_a_subagents_own_events_stay_out_of_the_main_transcript(tmp_path):
    reader = console.EventReader(tmp_path)
    inner = {
        "type": "assistant",
        "parent_tool_use_id": "task1",
        "message": {"content": [{"type": "text", "text": "subagent thinking aloud"}]},
    }
    assert reader.read(inner) == []
    assert (
        reader.read(
            {
                "type": "stream_event",
                "parent_tool_use_id": "task1",
                "event": {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "x"}},
            }
        )
        == []
    )


def test_streamed_text_is_sent_in_batches_and_kept_when_the_turn_is_stopped(running_turn, monkeypatch, tmp_path):
    run, _, turn = running_turn
    console.stop_turn(run)
    turn.finished.wait(15)
    script = tmp_path / "chatty.py"
    script.write_text(
        "import json, time\n"
        "for word in ['one ', 'two ', 'three ']*20:\n"
        "    print(json.dumps({'type': 'stream_event', 'event': {'type': 'content_block_delta',"
        " 'delta': {'type': 'text_delta', 'text': word}}}), flush=True)\n"
        "time.sleep(30)\n"
    )
    monkeypatch.setattr(console, "claude_turn_command", lambda *_args, **_kw: [sys.executable, str(script)])
    chatty = console.start_turn(run, "talk")
    for _ in range(100):
        if any(entry.role == "partial" for entry in chatty.entries):
            break
        time.sleep(0.05)
    time.sleep(0.3)
    console.stop_turn(run)
    assert chatty.finished.wait(15)
    partials = [entry for entry in chatty.entries if entry.role == "partial"]
    assert 1 <= len(partials) < 60  # 60 tokens, far fewer lines
    kept = [entry for entry in console.history(run) if entry.role == "claude"]
    assert kept and kept[-1].text.startswith("one two three") and kept[-1].text.endswith("…")


def test_spend_counts_each_sessions_cumulative_cost_once(tmp_path):  # F27: was summed per result event (~13x)
    from app.workflow.ledger import load_state

    result = lambda session, total: {"type": "result", "session_id": session, "total_cost_usd": total}
    for event in (result("s1", 0.5), result("s1", 0.5), result("s1", 1.2), result("s2", 0.3)):
        console.record_spend(tmp_path, event)  # a turn's repeated result, a resumed turn, then a new session
    state = load_state(tmp_path)
    assert state.spend_usd == 1.5 and state.session_costs == {"s1": 1.2, "s2": 0.3}
    reader = console.EventReader(tmp_path)  # the next turn starts from what s1 had cost so far
    turn_cost = reader.summary(result("s1", 1.9)).stats.cost_usd
    assert abs(turn_cost - 0.7) < 1e-9  # what this turn cost, not the session's running total


def test_shutting_the_server_down_stops_every_running_turn(running_turn):  # F31: a restart left an orphaned turn
    run, _client, turn = running_turn
    deadline = time.monotonic() + 5
    while turn.process is None and time.monotonic() < deadline:
        time.sleep(0.05)
    console.stop_all(grace=2)
    assert turn.finished.wait(5) and turn.process.poll() is not None and console.running(run) is None


def test_a_turn_stopped_by_a_usage_limit_says_why_once(web, monkeypatch, tmp_path, caplog):  # F59
    runs, client = web
    signed_in(client)
    run = run_at_cp1(runs)
    limit = {"type": "result", "is_error": True, "result": "You've hit your 5-hour limit · resets 1:30am"}
    script = tmp_path / "limit.py"
    script.write_text(f"import json, sys\nprint(json.dumps({limit!r}), flush=True)\nsys.exit(1)\n")
    monkeypatch.setattr(console, "claude_turn_command", lambda *_args, **_kw: [sys.executable, str(script)])
    turn = console.start_turn(run, "go", base_url="http://127.0.0.1:8765")
    assert turn.finished.wait(15)
    errors = [entry.text for entry in turn.entries if entry.role == "error"]
    assert errors == ["You've hit your 5-hour limit · resets 1:30am"]  # no vaguer "Stopped Unexpectedly" after it
    assert "5-hour limit" in caplog.text  # and the log says why, not an empty reason


def test_a_turn_logs_its_own_tokens_per_model_and_where_its_time_went(web, monkeypatch, tmp_path, caplog):
    """Claude Code reports a resumed session's running totals (verified 2026-12-02: modelUsage and duration_api_ms
    grow across resumed turns): the log shows this turn's share, per model, with cache reads and writes."""
    import logging

    from app.workflow.ledger import update_state

    runs, client = web
    signed_in(client)
    run = run_at_cp1(runs)
    before = {"models": {"claude-haiku-5-5": {"inputTokens": 2, "outputTokens": 4, "cacheReadInputTokens": 12328,
                                              "cacheCreationInputTokens": 16937, "costUSD": 0.0035}}, "api_ms": 659}  # fmt: skip
    update_state(run, lambda state: state.session_usage.update({"s1": before}))
    events = [
        {"type": "system", "subtype": "init", "session_id": "s1"},
        {"type": "result", "session_id": "s1", "total_cost_usd": 0.0064, "duration_api_ms": 1336, "modelUsage": {
            "claude-haiku-5-5": {"inputTokens": 4, "outputTokens": 8, "cacheReadInputTokens": 27994,
                                 "cacheCreationInputTokens": 30574, "costUSD": 0.0064},
            "claude-sonnet-5-5": {"inputTokens": 10, "outputTokens": 900, "cacheReadInputTokens": 50000,
                                  "cacheCreationInputTokens": 2000, "costUSD": 0.05}}},
    ]  # fmt: skip
    script = tmp_path / "claude.py"
    script.write_text("import json\n" + "".join(f"print(json.dumps({e!r}), flush=True)\n" for e in events))
    monkeypatch.setattr(console, "claude_turn_command", lambda *_args, **_kw: [sys.executable, str(script)])
    with caplog.at_level(logging.INFO, logger="app.web.console"):
        turn = console.start_turn(run, "go", base_url="http://127.0.0.1:8765")
        assert turn.finished.wait(15)
    line = next(r.getMessage() for r in caplog.records if "console turn finished" in r.getMessage())
    assert "claude-haiku-5-5 in 2 · out 4 · cache read 15,666 · cache write 13,637" in line  # this turn's share
    assert "claude-sonnet-5-5 in 10 · out 900 · cache read 50,000 · cache write 2,000" in line  # a subagent's model
    assert "API 0.7s" in line and "ready after" in line


def test_a_subagent_hand_back_is_logged_with_its_time_tools_and_last_request(tmp_path, caplog):
    import logging

    reader = console.EventReader(tmp_path)
    reader.started["t1"] = (time.monotonic(), "Agent")
    done = {"agentType": "scene-builder", "resolvedModel": "claude-opus-5-5", "totalDurationMs": 525311,
            "totalToolUseCount": 20, "usage": {"input_tokens": 2, "output_tokens": 858,
            "cache_read_input_tokens": 152989, "cache_creation_input_tokens": 638}}  # fmt: skip (a real hand-back)
    event = {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1", "content": "ok"}]},
             "tool_use_result": done}  # fmt: skip
    with caplog.at_level(logging.INFO, logger="app.web.console"):
        reader.results(event)
    assert ("subagent scene-builder (claude-opus-5-5) finished in 8m45s · 20 tool calls · its last request: "
            "in 2 · out 858 · cache read 152,989 · cache write 638") in caplog.text


# ── Auto mode and what the page shows ─────────────────────────────────────────────────────────────────────────
def test_auto_mode_runs_routine_work_and_leaves_questions_to_the_user(tmp_path):
    turn = console.Turn(tmp_path)
    for tool, tool_input in (("Bash", {"command": "text-2-shorts preview . s01"}), ("Write", {"file_path": "x.md"}),
                             ("Edit", {"file_path": "plan.json"})):  # fmt: skip
        assert decision(console_permissions.ask(turn, 1, tool, tool_input))["behavior"] == "allow", tool
    assert decision(console_permissions.ask(turn, 2, "AskUserQuestion", {}))["behavior"] == "deny"  # asked in chat
    console_permissions.end_turn(turn)
    assert decision(console_permissions.ask(turn, 3, "Bash", {"command": "ls"}))["behavior"] == "deny"


def test_the_page_sees_progress_and_results_never_commands_output_or_figures(tmp_path):
    from schemas.api import ConsoleEntry, TurnStats

    at = "2026-12-02T12:00:00"
    entry = lambda role, text="", **more: ConsoleEntry(at=at, role=role, text=text, **more)
    agent = lambda kind: entry("tool", "Agent", tool="Agent",
                               input={"subagent_type": f"text-2-shorts-runtime-environment:{kind}"})  # as Claude Code names them
    bash = lambda command: entry("tool", f"Bash {command}", tool="Bash", input={"command": command})
    raw = [
        entry("you", "Make the video."),
        bash("cat brief.json"),  # looking around: no status
        agent("script-writer"), entry("result", "wrote script.json"), agent("script-writer"),  # once, not twice
        entry("permission", "Run a shell command: `rm -rf x`"), entry("answer", "Allowed Once."),
        bash("text-2-shorts preview . s01"),
        entry("system", "Conversation Compacted (900,000 → 40,000 tokens)."),
        entry("claude", "The preview is ready."),
        bash("text-2-shorts preview . s02"),  # the same step after a reply is shown again
        entry("system", "Turn Finished.", stats=TurnStats(model="m", cost_usd=1.2, duration_ms=1, context_tokens=1,
                                                         context_window=1, output_tokens=1, tools=3)),  # fmt: skip
    ]
    view = console.PageView()
    shown = [(e.role, e.text) for e in filter(None, map(view.show, raw))]
    assert shown == [
        ("you", "Make the video."),
        ("status", "Writing the script…"),
        ("status", "Rendering a preview…"),
        ("claude", "The preview is ready."),
        ("status", "Rendering a preview…"),
        ("system", "Turn Finished."),
    ]
    assert console.PageView().show(raw[-1]).stats is None
    stored = console.PageView().show(entry("error", "error_during_execution"))  # a raw error from an older turn
    assert stored.text == console.PAUSED
    limit = entry("error", "You've hit your 5-hour limit · resets 12:40am")
    assert console.PageView().show(limit).text == limit.text


def test_a_failed_turn_tells_the_user_plainly_and_keeps_the_details_in_the_log(tmp_path, caplog):
    import logging

    reader = console.EventReader(tmp_path)
    with caplog.at_level(logging.WARNING, logger="app.web.console"):
        failed = reader.summary({"type": "result", "is_error": True, "result": "Traceback ... KeyError: 'x'"})
    assert failed.text == console.PAUSED and "KeyError" in caplog.text
    limit = reader.summary({"type": "result", "is_error": True, "result": "You've hit your 5-hour limit · resets 1:30am"})
    assert limit.text.startswith("You've hit your 5-hour limit")  # already plain: when it resets
