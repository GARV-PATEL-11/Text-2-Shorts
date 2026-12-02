"""Console turns' tool permissions and the host-side voice tool: Claude Code's --permission-prompt-tool, served by
Faraday as a tiny MCP server over HTTP (POST /api/console-permission/<run>).

Auto mode is the only mode. A turn runs inside the run's jail (only its run folder and Claude Code's caches writable,
no credentials, network only to the API), so every routine call — Bash, file edits, renders, validation — is allowed
without asking. The user decides where it matters: at the workflow's checkpoints (the checkpoint panel) and when Claude
asks a question in the console. Every call carries the running turn's random token (in an owner-only config file), so
nothing else can ask.
"""

from __future__ import annotations

import json
import logging
import secrets
import subprocess
from pathlib import Path

from app.config import REPOSITORY_ROOT
from app.web import console

log = logging.getLogger(__name__)
TOOL_NAME = "permission"  # → mcp__faraday__permission
ANSWERED_ELSEWHERE = {"AskUserQuestion", "ExitPlanMode"}  # the page shows these; the user answers in the console
TOOL = {
    "name": TOOL_NAME,
    "description": "Decides whether a tool call may run (Faraday's Auto mode).",
    "inputSchema": {
        "type": "object",
        "properties": {"tool_name": {"type": "string"}, "input": {"type": "object"}, "tool_use_id": {"type": "string"}},
        "required": ["tool_name", "input"],
    },
}
VOICE_TOOL = {
    "name": "voice",  # → mcp__faraday__voice
    "description": "Voices the run's narration on the host: `text-2-shorts voice .` run by Faraday itself, so the "
    "voice provider's credentials never enter the jail. Only clips whose SSML changed are voiced again.",
    "inputSchema": {"type": "object", "properties": {}},
}
VOICE_SECONDS = 600  # under the jail's MCP_TOOL_TIMEOUT (630 s)


def reply(ident, result: dict) -> dict:
    return {"jsonrpc": "2.0", "id": ident, "result": result}


def verdict(ident, behavior: str, **fields) -> dict:
    return reply(ident, {"content": [{"type": "text", "text": json.dumps({"behavior": behavior, **fields})}]})


def handle(run: Path, token: str | None, message: dict) -> dict | None:
    """One MCP JSON-RPC message from the turn's Claude Code → its reply (None for a notification). Raises
    PermissionError when the token is not the running turn's (or no turn runs)."""
    turn = console.running(run)
    if turn is None or turn.finished.is_set() or not token or not secrets.compare_digest(token, turn.token):
        raise PermissionError("not this run's running turn")
    method, ident = message.get("method"), message.get("id")
    if ident is None:
        return None
    if method == "initialize":
        version = (message.get("params") or {}).get("protocolVersion", "2025-11-25")
        return reply(ident, {"protocolVersion": version, "capabilities": {"tools": {}},
                             "serverInfo": {"name": "faraday", "version": "1"}})  # fmt: skip
    if method == "tools/list":
        return reply(ident, {"tools": [TOOL, VOICE_TOOL]})
    if method != "tools/call":
        return reply(ident, {})
    if (message.get("params") or {}).get("name") == VOICE_TOOL["name"]:
        return voice(turn.run, ident)
    arguments = (message.get("params") or {}).get("arguments") or {}
    tool_input = arguments.get("input") if isinstance(arguments.get("input"), dict) else {}
    return ask(turn, ident, str(arguments.get("tool_name", "")), tool_input)


def voice(run: Path, ident) -> dict:
    """`text-2-shorts voice <run>` in the server's own environment (which holds the TTS keys): its output, as the
    tool's result."""
    try:
        done = subprocess.run(
            [str(REPOSITORY_ROOT / ".venv" / "bin" / "text-2-shorts"), "voice", str(run)],
            capture_output=True, text=True, timeout=VOICE_SECONDS,
        )  # fmt: skip
        text, failed = (done.stdout + done.stderr).strip() or f"exit {done.returncode}", done.returncode != 0
    except subprocess.TimeoutExpired:
        text, failed = f"voice took longer than {VOICE_SECONDS} s; run it again to go on from the last voiced clip", True
    return reply(ident, {"content": [{"type": "text", "text": text}], "isError": failed})


def ask(turn: console.Turn, ident, tool: str, tool_input: dict) -> dict:
    """Auto mode: allow the call, unless it is a question for the user (asked in the console instead) or the turn has
    already ended."""
    if tool in ANSWERED_ELSEWHERE:
        return verdict(
            ident, "deny", message="The user sees this in the Faraday console and answers in their next message."
        )
    if turn.finished.is_set() or turn.ended:
        return verdict(ident, "deny", message="The turn has ended.")
    log.debug("%s: auto-allowed %s", turn.run.name, tool)
    return verdict(ident, "allow", updatedInput=tool_input)


def end_turn(turn: console.Turn) -> None:
    """The turn ended: later calls from it are refused."""
    turn.ended = True
