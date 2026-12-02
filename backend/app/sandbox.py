"""How processes are launched in isolation: the bubblewrap jail of a run session, the network-less render jail, and the
Claude Code session command."""

from __future__ import annotations

import functools
import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from app.config import (
    EFFORT,
    PYTHON_EXECUTABLE,
    REPOSITORY_ROOT,
    RUN_ENVIRONMENT,
    SCHEMAS_DIRECTORY,
    SESSION_MODEL,
    USER_CACHE_DIRECTORY,
    runtime_template_directory,
)

# Claude Code's CLAUDE_PLUGIN_DATA for a --plugin-dir plugin: "<name>-inline" (name from .claude-plugin/plugin.json)
PLUGIN_DATA_DIRECTORY = Path.home() / ".claude" / "plugins" / "data" / "text-2-shorts-runtime-environment-inline"

RENDER_JAIL_PREFIX = [
    "bwrap",
    "--ro-bind",
    "/",
    "/",
    "--dev",
    "/dev",
    "--proc",
    "/proc",
    "--tmpfs",
    "/tmp",
    "--bind",
    str(USER_CACHE_DIRECTORY),
    str(USER_CACHE_DIRECTORY),
    "--unshare-net",
    "--die-with-parent",
]


# Runs a command given bwrap's options (--bind/--ro-bind/--ro-bind-try a b, --setenv k v) without a jail: the callers
# append those options to whatever render_jail_prefix() returns.
_NO_NESTED_JAIL = (
    "import os, sys\n"
    "args, env = sys.argv[1:], dict(os.environ)\n"
    "while args and args[0].startswith('--'):\n"
    "    option = args.pop(0)\n"
    "    if option == '--setenv':\n"
    "        name = args.pop(0)\n"
    "        env[name] = args.pop(0)\n"
    "    else:\n"
    "        del args[:2]\n"
    "os.execvpe(args[0], args, env)\n"
)


@functools.cache
def nested_jail_possible() -> bool:
    return subprocess.run(["bwrap", "--ro-bind", "/", "/", "true"], capture_output=True).returncode == 0


def render_jail_prefix() -> list[str]:
    """The render jail, plus the chosen template's copy when it lives outside the repo (tests move it to /tmp)."""
    return ["nice", "-n", "10", *_render_jail()]  # renders take every core: the website must still answer (F57)


def _render_jail() -> list[str]:
    if os.environ.get("TEXT_2_SHORTS_SESSION_JAIL") and not nested_jail_possible():
        # ponytail: inside the session jail every command already runs in Claude Code's sandbox (failIfUnavailable,
        # no unsandboxed commands: read-only system, network only to the voice host), which forbids a nested user
        # namespace; the render runs in that sandbox. Upgrade path: make sandbox.excludedCommands take effect (F40).
        return [PYTHON_EXECUTABLE, "-c", _NO_NESTED_JAIL]
    template = runtime_template_directory()
    if template.is_dir() and REPOSITORY_ROOT not in template.resolve().parents:
        return [*RENDER_JAIL_PREFIX, "--ro-bind", str(template), str(template)]
    return list(RENDER_JAIL_PREFIX)


def secret_environment() -> set[str]:
    """The TTS credentials in this process's environment (from .env): the server voices on the host, so none of them
    ever enters a run's jail. The region stays (it is not a secret, and the Polly client needs it)."""
    return {
        name
        for name in os.environ
        if (name.startswith("AWS_") and name not in {"AWS_REGION", "AWS_DEFAULT_REGION"}) or name.startswith("GOOGLE_")
    }


def build_jail_command(run: Path, command: list[str], interactive: bool = False) -> list[str]:
    """bwrap argv for one run session: system and repo read-only (the repo's .env blanked), only the run folder plus
    Claude Code's own state/caches writable, a private throwaway $HOME into which exactly the PATH folders and the
    install roots of claude and python are mounted back read-only; no TTS credentials (voice runs on the host, through
    the console's mcp__faraday__voice tool); own PID/IPC namespace; network kept for the API."""
    home = Path.home()
    is_within = lambda path, directory: path == directory or directory in path.parents
    mounts = {
        Path(directory)
        for directory in os.environ.get("PATH", "").split(":")
        if directory.startswith(f"{home}/")
        and Path(directory).is_dir()
        and not is_within(Path(directory), REPOSITORY_ROOT)
    }
    claude_executable = Path(shutil.which("claude") or "/").resolve()
    mounts |= {
        claude_executable.parents[1] if len(claude_executable.parents) > 1 else claude_executable,
        Path(sys.base_prefix),
        # .venv/bin/python links through uv's minor-version symlink (cpython-3.14-… → cpython-3.14.7-…), which
        # lives next to base_prefix: without it the link dangles in the jail and every text-2-shorts call fails.
        Path(sys.base_prefix).parent,
    }
    argv = [
        "bwrap",
        "--ro-bind",
        "/",
        "/",
        "--dev",
        "/dev",
        "--proc",
        "/proc",
        "--tmpfs",
        "/tmp",
        "--tmpfs",
        str(home),
        "--unshare-pid",
        "--unshare-ipc",
    ]
    for directory in sorted(mount for mount in mounts if is_within(mount, home)):
        argv += ["--ro-bind-try", str(directory), str(directory)]
    argv += ["--ro-bind", str(REPOSITORY_ROOT), str(REPOSITORY_ROOT)]
    if (REPOSITORY_ROOT / ".env").exists():
        argv += ["--ro-bind", "/dev/null", str(REPOSITORY_ROOT / ".env")]  # repo secrets stay outside the session
    template = runtime_template_directory()  # the chosen template's copy; already in the repo unless moved (tests)
    if template.is_dir() and not is_within(template.resolve(), REPOSITORY_ROOT):
        argv += ["--ro-bind", str(template), str(template)]
    argv += ["--bind", str(run), str(run)]
    for directory in (home / ".claude", home / ".cache"):
        directory.mkdir(exist_ok=True)
        argv += ["--bind", str(directory), str(directory)]
    # …except what Claude Code on the host would later run or obey: a session cannot plant settings, hooks, skills,
    # agents, commands or plugins there (M15). Missing folders are made empty first, so they cannot be created.
    PLUGIN_DATA_DIRECTORY.mkdir(parents=True, exist_ok=True)  # made by Claude Code before every hook: EROFS in here
    for name in ("skills", "agents", "commands", "plugins", "hooks", "output-styles"):
        (home / ".claude" / name).mkdir(exist_ok=True)
        argv += ["--ro-bind", str(home / ".claude" / name), str(home / ".claude" / name)]
    # The user's own settings.json and CLAUDE.md never apply in a run (F13): their plugins and hooks injected unrelated
    # instructions into the session and every subagent. A run gets only runtime-environment's settings and plugin.
    for name, empty in (("settings.json", RUN_ENVIRONMENT / "workspace" / "no-settings.json"), ("CLAUDE.md", "/dev/null")):
        argv += ["--ro-bind", str(empty), str(home / ".claude" / name)]
    for name in sorted(secret_environment()):  # F37: a session that runs `env` must not see the TTS keys
        argv += ["--unsetenv", name]
    argv += [
        "--ro-bind-try",
        str(home / ".claude.json"),
        str(home / ".claude.json.host"),
        # Claude Code drops an MCP call after 60 s by default; the permission prompt waits ANSWER_SECONDS (600) for
        # the user's click (app/web/console_permissions.py), so a slower click got a dead call and a stale prompt
        # headless Claude Code gives up on background subagents 10 minutes after the main loop goes idle and exits, killing
        # them mid-work (an Opus scene plan or build often takes longer): subagents run in the foreground instead
        "--setenv",
        "TEXT_2_SHORTS_SESSION_JAIL",  # renders inside it may need to skip their nested jail (render_jail_prefix)
        "1",
        "--setenv",
        "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS",
        "1",
        "--setenv",
        "MCP_TOOL_TIMEOUT",
        "630000",
        "--setenv",
        "PATH",
        f"{REPOSITORY_ROOT / '.venv' / 'bin'}:{os.environ.get('PATH', '')}",
        "--chdir",
        str(run),
        "--die-with-parent",
        *([] if interactive else ["--new-session"]),  # a console turn gets no terminal to type into (TIOCSTI)
        "--",
        "sh",
        "-c",
        'cp ~/.claude.json.host ~/.claude.json 2>/dev/null; exec "$@"',
        "sh",
        *command,
    ]
    return argv


def jail_self_check() -> str | None:
    """What a run session needs first, tried once in a throwaway jail: `text-2-shorts` starts (F8) and the plugin data
    folder Claude Code makes before every hook can be made (F12). None when both work, else what failed: both broke
    silently in the Fourier run, taking every hook with them (F9)."""
    with tempfile.TemporaryDirectory(prefix="faraday-check-") as folder:
        probe = f"text-2-shorts --help >/dev/null && mkdir -p '{PLUGIN_DATA_DIRECTORY}' && echo ok"
        try:
            done = subprocess.run(
                build_jail_command(Path(folder), ["sh", "-c", probe]), capture_output=True, text=True, timeout=60
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            return f"the run jail did not start: {error}"
    return None if done.stdout.strip() == "ok" else (done.stderr.strip() or done.stdout.strip() or "no output")[-500:]


KICKOFF_PROMPT = "Produce this video: follow the text-2-shorts-produce skill from the current state."


def session_flags() -> list[str]:
    """What every run session gets: the model and effort, the run environment plugin, its settings and references."""
    return [
        "--model",
        SESSION_MODEL,
        "--effort",
        EFFORT,
        "--plugin-dir",
        str(RUN_ENVIRONMENT),
        "--settings",
        str(RUN_ENVIRONMENT / "settings.json"),
        "--add-dir",
        str(RUN_ENVIRONMENT),
        "--add-dir",
        str(SCHEMAS_DIRECTORY),
    ]


def session_command() -> list[str]:
    """The interactive run session (`text-2-shorts open`): verbose, so every tool call is shown as it happens."""
    return ["claude", *session_flags(), "--verbose", KICKOFF_PROMPT]


def console_claude_arguments(message: str, session_id: str | None, options=None) -> list[str]:
    """One turn of the run session from the website's console: the user's message, streamed back as JSON events (text
    as it is written), resuming the same session each turn, with the console's model and permission mode, and its
    permission prompts sent to Faraday (app/web/console_permissions.py). With usage_check_arguments, the only places
    Python starts Claude Code with a message: here the message is always the user's own (no prompts are written here).
    `options`: app.web.console.TurnOptions."""
    flags = session_flags()
    if options is not None and options.model:
        flags[flags.index("--model") + 1] = options.model
    arguments = ["claude", "-p", "--output-format", "stream-json", "--verbose", "--include-partial-messages", *flags]
    if options is not None and options.mode:
        arguments += ["--permission-mode", options.mode]
    if options is not None and options.permission_url and options.token and options.config_dir:
        server = {"type": "http", "url": options.permission_url, "headers": {"X-Turn-Token": options.token},
                  "timeout": 630_000}  # ms: a prompt waits up to 600 s; Claude Code's 300 s idle abort ended it (F55)
        options.config_dir.mkdir(parents=True, exist_ok=True)  # outside the run folder: read-only inside the jail
        options.config_file = options.config_dir / f".turn-{secrets.token_hex(8)}.mcp.json"
        descriptor = os.open(options.config_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)  # owner only
        with os.fdopen(descriptor, "w") as config:
            json.dump({"mcpServers": {"faraday": server}}, config)
        arguments += ["--mcp-config", str(options.config_file),  # the token never appears on a command line
                      "--permission-prompt-tool", "mcp__faraday__permission"]  # fmt: skip
    resume = ["--resume", session_id] if session_id else []
    return [*arguments, *resume, "--", message]  # "--": a message starting with "-" is never read as an option


USAGE_CHECK_MESSAGE = "Reply with OK."


def usage_check_arguments() -> list[str]:
    """A one-line Haiku turn, no tools, used only for the rate_limit_event Claude Code streams with every turn (Home's
    usage limits, app/web/usage.py). Its fixed message asks for nothing; no run, plugin or prompt is involved."""
    return [
        "claude",
        "-p",
        USAGE_CHECK_MESSAGE,
        "--output-format",
        "stream-json",
        "--verbose",
        "--model",
        "haiku",
        "--tools",
        "",
    ]
