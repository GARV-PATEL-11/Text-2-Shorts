"""The Claude Code run environment (runtime-environment/): a plugin with skills, agents and hooks, plus the per-run
workspace template."""

import json
import re
from pathlib import Path

import pytest
from app import config, sandbox, utilities
from app.workflow import run_workspace, status
from conftest import environment_report, write_review
from schemas.requirements import Brief
from schemas.run_state import TokenUsage

RUN_ENVIRONMENT = Path(__file__).resolve().parent.parent / "runtime-environment"


def frontmatter(markdown_path: Path) -> dict:
    match = re.match(r"---\n(.*?)\n---\n", markdown_path.read_text(), re.DOTALL)
    assert match, f"{markdown_path} has no frontmatter"
    return dict(line.split(":", 1) for line in match[1].splitlines() if ":" in line)


def test_plugin_layout():
    manifest = json.loads((RUN_ENVIRONMENT / ".claude-plugin" / "plugin.json").read_text())
    assert manifest["name"] == "text-2-shorts-runtime-environment"
    skills = sorted(RUN_ENVIRONMENT.glob("skills/*/SKILL.md"))
    assert skills, "the environment ships at least one skill"
    for skill_path in skills:
        assert frontmatter(skill_path)["name"].strip() == skill_path.parent.name


REFERENCES_DIRECTORY = RUN_ENVIRONMENT / "skills" / "text-2-shorts-produce" / "references"


def test_no_llm_orchestration_in_app():
    app_directory = Path(__file__).resolve().parent.parent / "backend" / "app"
    for module_path in app_directory.rglob("*.py"):
        source = module_path.read_text()
        assert "SYSTEM = " not in source, f"{module_path} holds prompts"
        # The website's console relays the user's own message to the run's Claude Code session, and Home's usage check
        # sends one fixed message that asks for nothing (both in sandbox.py); nowhere else does Python start Claude Code.
        if module_path.name != "sandbox.py":
            assert '"claude", "-p"' not in source, f"{module_path} starts Claude Code with a message"
    sandbox_source = (app_directory / "sandbox.py").read_text()
    assert sandbox_source.count('"claude", "-p"') == 1 and '"--", message]' in sandbox_source
    assert not (app_directory / "graph" / "prompts").exists()
    for name in (
        "standards",
        "requirements",
        "topic-list",
        "outline-eli5",
        "outline-visual_intuition",
        "outline-story_driven",
        "outline-step_by_step",
        "outline-feynman",
        "outline-technical",
        "outline-case_study",
        "outline-custom",
        "script-writing",
        "script-review",
        "scene-visual-planning",
        "audio-ssml",
        "scene-production",
        "transitions",
    ):
        assert len((REFERENCES_DIRECTORY / f"{name}.md").read_text()) > 300, name
    for agent in (
        "scene-builder",
        "accuracy-reviewer",
        "script-critic",
        "plan-critic",
        "video-critic",
        "audio-refactorer",
        "scene-planner",
    ):
        agent_frontmatter = frontmatter(RUN_ENVIRONMENT / "agents" / f"{agent}.md")
        assert (
            agent_frontmatter["name"].strip() == agent
            and agent_frontmatter["description"].strip()
            and agent_frontmatter["tools"].strip()
        )


def test_standards_reference_matches_the_code():

    text = (REFERENCES_DIRECTORY / "standards.md").read_text()
    assert f"{config.VOICE_LEAD_IN_SECONDS} s" in text and f"{config.END_HOLD_SECONDS} s" in text
    assert "video_settings" in text  # colours, fonts, sizes and background: the template, not a fixed list


def test_provision_creates_the_run_workspace(tmp_path):

    run = tmp_path / "20261120-000000-topic"
    run_workspace.provision_run_workspace(
        run, Brief(requirement="topic", approach="feynman", minutes=1), environment_report()
    )
    assert utilities.read_json(run / "brief.json")["requirement"] == "topic"
    assert utilities.read_json(run / "environment_report.json")["problems"] == []
    assert (run / "CLAUDE.md").read_text() == (RUN_ENVIRONMENT / "workspace" / "CLAUDE.md").read_text()


def test_settings_enable_sandbox_and_deny_secrets():
    settings = json.loads((RUN_ENVIRONMENT / "settings.json").read_text())
    assert (
        settings["sandbox"]["enabled"]
        and settings["sandbox"]["failIfUnavailable"]
        and not settings["sandbox"]["allowUnsandboxedCommands"]
    )
    assert any(".aws" in rule for rule in settings["permissions"]["deny"])


def test_jail_lets_a_session_write_only_its_own_run(tmp_path):
    import shutil
    import subprocess

    import pytest

    if not (shutil.which("bwrap") and subprocess.run(["bwrap", "--ro-bind", "/", "/", "true"]).returncode == 0):
        pytest.skip("needs a working bubblewrap")
    run, sibling = tmp_path / "run", tmp_path / "other"
    run.mkdir(), sibling.mkdir()
    probe = (
        f"touch {run}/ok; touch {sibling}/no 2>/dev/null; touch '{config.REPOSITORY_ROOT}/jail_probe' 2>/dev/null; "
        f"touch ~/home_probe && test -f ~/.claude.json && text-2-shorts --help >/dev/null"
        # Claude Code makes the plugin's data folder before every plugin hook; plugins/ is read-only in here
        f" && mkdir -p ~/.claude/plugins/data/{sandbox.PLUGIN_DATA_DIRECTORY.name} && echo fine"
    )
    result = subprocess.run(sandbox.build_jail_command(run, ["sh", "-c", probe]), capture_output=True, text=True)
    assert result.stdout.strip() == "fine", result.stderr
    assert (
        (run / "ok").exists() and not (sibling / "no").exists() and not (config.REPOSITORY_ROOT / "jail_probe").exists()
    )
    assert not (Path.home() / "home_probe").exists()  # home writes land in the session's private tmpfs


def test_a_session_cannot_plant_settings_hooks_or_skills_that_run_on_the_host_later():  # M15
    from app.sandbox import build_jail_command

    claude = Path.home() / ".claude"
    turn = build_jail_command(Path("/tmp/run"), ["claude", "-p"])
    writable = turn.index(str(claude))  # ~/.claude stays writable for transcripts, credentials, caches …
    for name in ("settings.json", "skills", "agents", "commands", "plugins", "hooks", "CLAUDE.md"):
        place = str(claude / name)
        destination = len(turn) - 1 - turn[::-1].index(place)  # … but these are mounted read-only over it
        assert destination > writable and turn[destination - 2] == "--ro-bind", name
    settings = len(turn) - 1 - turn[::-1].index(str(claude / "settings.json"))
    assert turn[settings - 1].endswith("no-settings.json")  # F13: the user's own plugins and hooks stay out of runs
    assert "--new-session" in turn  # no terminal of the server's to type into (TIOCSTI)
    from app.web.console_permissions import ANSWER_SECONDS

    # Claude Code's own MCP call limit (60 s by default) must outlast Faraday's wait for the user's click
    # headless `claude -p` abandons background subagents after 10 minutes: subagents must run in the foreground
    at = turn.index("CLAUDE_CODE_DISABLE_BACKGROUND_TASKS")
    assert turn[at - 1 : at + 2] == ["--setenv", "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS", "1"]
    timeout_ms = turn[turn.index("MCP_TOOL_TIMEOUT") + 1]
    assert turn[turn.index("MCP_TOOL_TIMEOUT") - 1] == "--setenv" and int(timeout_ms) > ANSWER_SECONDS * 1000
    assert "--new-session" not in build_jail_command(Path("/tmp/run"), ["claude"], interactive=True)


def run_hook(payload: dict):
    import subprocess
    import sys

    return subprocess.run(
        [sys.executable, "-m", "app.cli", "hook"],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        cwd=RUN_ENVIRONMENT.parent,
    )


def test_hooks_resume_validate_and_log(tmp_path):

    run = tmp_path / "run"
    run_workspace.provision_run_workspace(
        run, Brief(requirement="t", approach="feynman", minutes=1), environment_report()
    )
    result = run_hook({"hook_event_name": "SessionStart", "cwd": str(run), "transcript_path": "/x/t.jsonl"})
    assert (
        result.returncode == 0 and "next:" in result.stdout and "template.json does not exist" in result.stdout
    )  # the driver: template first (C3)
    assert utilities.read_json(run / "state.json")["sessions"] == ["/x/t.jsonl"]

    (run / "scenes" / "s01").mkdir(parents=True)
    (run / "scenes" / "s01" / "plan.json").write_text("{}")
    result = run_hook(
        {
            "hook_event_name": "PostToolUse",
            "cwd": str(run),
            "tool_name": "Write",
            "tool_input": {"file_path": str(run / "scenes" / "s01" / "plan.json")},
        }
    )
    assert result.returncode == 2 and "CP1" in result.stderr  # errors go back to Claude: no plans before CP1
    [mistake] = [json.loads(line) for line in (run / "mistakes.jsonl").read_text().splitlines()]
    assert (mistake["loop"], mistake["agent"], mistake["target"]) == (
        "validation",
        "scene-planner",
        "scenes/s01/plan.json",
    )
    result = run_hook(
        {
            "hook_event_name": "PostToolUse",
            "cwd": str(run),
            "tool_name": "Bash",
            "tool_input": {"command": "text-2-shorts voice ."},
        }
    )
    assert result.returncode == 0
    rows = [json.loads(line) for line in (run / "log.jsonl").read_text().splitlines()]
    assert [row["tool"] for row in rows] == ["Write", "Bash"] and rows[1]["detail"] == "text-2-shorts voice ."


def test_report_sums_session_tokens_once_per_message(tmp_path):

    transcript = tmp_path / "s.jsonl"

    def assistant_message(message_id, input_tokens, model="claude-opus-5-5"):
        usage = {
            "input_tokens": input_tokens,
            "output_tokens": 1,
            "cache_read_input_tokens": 10,
            "cache_creation_input_tokens": 5,
        }
        return json.dumps({"type": "assistant", "message": {"id": message_id, "model": model, "usage": usage}})

    transcript.write_text(
        "\n".join(
            [
                assistant_message("a", 3),
                assistant_message("a", 3),
                assistant_message("b", 4, "claude-haiku-5-5"),
                json.dumps({"type": "user"}),
            ]
        )
    )
    utilities.write_json(tmp_path / "state.json", {"approved": {}, "clips": {}, "sessions": [str(transcript)]})
    totals = status.sum_session_tokens(tmp_path)
    assert totals.model_dump(exclude={"by_model"}) == {
        "input": 7, "output": 2, "cache_read": 20, "cache_write": 10, "messages": 2,
    }  # fmt: skip
    assert totals.by_model["claude-opus-5-5"] == TokenUsage(input=3, output=1, cache_read=10, cache_write=5, messages=1)
    assert totals.by_model["claude-haiku-5-5"].input == 4  # each model on its own: the Opus/Sonnet cost question (D8)


def test_a_subagent_cannot_approve_a_checkpoint(tmp_path):  # M31: approving is the user's, through the session
    run = tmp_path / "run"
    run.mkdir()
    (run / "brief.json").write_text("{}")
    asked = {"hook_event_name": "PreToolUse", "cwd": str(run), "tool_name": "Bash"}
    by_subagent = run_hook(
        {**asked, "agent_id": "a1", "tool_input": {"command": "cd . && text-2-shorts approve . plan --force"}}
    )
    assert by_subagent.returncode == 2 and "user" in by_subagent.stderr
    by_session = run_hook({**asked, "tool_input": {"command": "text-2-shorts approve . plan"}})
    assert by_session.returncode == 0  # the session approves after the user said so in the console
    past_the_gate = run_hook({**asked, "agent_id": "a1", "tool_input": {"command": "text-2-shorts usage-ok ."}})
    assert past_the_gate.returncode == 2  # going on past the usage gate is the user's call too
    other = run_hook({**asked, "agent_id": "a1", "tool_input": {"command": "text-2-shorts validate . plan"}})
    assert other.returncode == 0
    for route in (  # F17: the same command by another route (seen in the Fourier run: a $TMPDIR/t2s.py launcher)
        '"$TMPDIR/t2s.py" approve . plan',
        "python -m app.cli approve . scenes --force",
        'T=text-2-shorts; $T usage-ok "$PWD"',
    ):
        assert run_hook({**asked, "agent_id": "a1", "tool_input": {"command": route}}).returncode == 2, route
    reading = run_hook({**asked, "agent_id": "a1", "tool_input": {"command": "grep -c approve decisions.jsonl"}})
    assert reading.returncode == 0  # a word in a search is not an approval
    for name in ("state.json", "decisions.jsonl"):  # nobody edits the ledger by hand, not even the session
        edit = run_hook({**asked, "tool_name": "Write", "tool_input": {"file_path": str(run / name)}})
        assert edit.returncode == 2 and "text-2-shorts" in edit.stderr, name
    hooks = json.loads((RUN_ENVIRONMENT / "hooks" / "hooks.json").read_text())["hooks"]
    assert hooks["PreToolUse"][0]["matcher"] == "Bash|Write|Edit|MultiEdit"


def test_a_crashing_hook_blocks_instead_of_waving_the_file_through(tmp_path, monkeypatch, capsys):  # L1
    import io
    import sys

    from app.commands import hook_command

    run = tmp_path / "run"
    run.mkdir()
    (run / "brief.json").write_text("{}")

    def crashes(_):
        raise KeyError("scenes")

    monkeypatch.setattr(hook_command, "validate_script", crashes)
    event = {"hook_event_name": "PostToolUse", "cwd": str(run), "tool_name": "Write",
             "tool_input": {"file_path": str(run / "script.json")}}  # fmt: skip
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(event)))
    with pytest.raises(SystemExit) as stopped:
        hook_command.handle_hook_command(None)
    assert stopped.value.code == 2 and "not validated" in capsys.readouterr().err


def test_hooks_config_only_calls_real_commands():
    hooks = json.loads((RUN_ENVIRONMENT / "hooks" / "hooks.json").read_text())["hooks"]
    commands = [hook["command"] for groups in hooks.values() for group in groups for hook in group["hooks"]]
    assert commands and all(command.split()[:2] == ["text-2-shorts", "hook"] for command in commands)
    skill = (RUN_ENVIRONMENT / "skills" / "text-2-shorts-produce" / "SKILL.md").read_text()
    for reference in re.findall(r"references/([\w-]+\.md)", skill):
        assert (REFERENCES_DIRECTORY / reference).exists(), reference


def test_the_jail_never_sees_the_voice_credentials(tmp_path, monkeypatch):  # F37: voice runs on the host
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "secret-for-test")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "AKIA-for-test")
    monkeypatch.setenv("GOOGLE_APPLICATION_CREDENTIALS", "/nowhere.json")
    monkeypatch.setenv("AWS_REGION", "us-east-1")
    result = run_in_jail(tmp_path, "env | cut -d= -f1 | sort; text-2-shorts voice . 2>&1 | tail -1")
    names = result.stdout.split()
    assert {"AWS_SECRET_ACCESS_KEY", "AWS_ACCESS_KEY_ID", "GOOGLE_APPLICATION_CREDENTIALS"}.isdisjoint(names)
    assert "AWS_REGION" in names
    assert "mcp__faraday__voice" in result.stdout  # the CLI points the session at the host-side tool


def test_docs_have_no_stale_commands():
    root = RUN_ENVIRONMENT.parent
    docs = [
        root / "README.md",
        root / "docs" / "PROJECT_STRUCTURE.md",
        root / "docs" / "guides" / "deployment-guide.md",
        root / ".env.example",
        root / "backend" / "tools" / "README.md",
        *root.glob("backend/app/**/*.py"),
        *RUN_ENVIRONMENT.rglob("*.md"),
        *root.glob(".claude/skills/*/SKILL.md"),
        *RUN_ENVIRONMENT.glob("skills/*/SKILL.md"),
    ]
    stale = re.compile(
        r"text-2-shorts (clips|build|outline)\b|re-run (clips|build)|claude -p|backend/app/graph/prompts|"
        r"backend/app/sandbox\.json|CLIP_BUILDER_SYSTEM|STAGES|"
        r"backend/app/(pipeline|clips|check|speech)\.py|app\.(pipeline|clips|speech)\b|backend/app/graph/models|"
        r"(?<![\w.-])env/|Plan\.md|MODULE_SPECS|DEPLOYMENT\.md|SKILLS_ASSESSMENT|"
        r"\bt2s\b|\bT2S_(FPS|PARALLEL|TTS|BACKGROUND|TARGET_CLIP|STOP_AFTER)\b|"
        r"math\.json|math-reviewer|validate \S+ math\b|clip-planning|outline-review|references/brief\.md"
    )
    hits = [f"{doc.relative_to(root)}: {match[0]}" for doc in docs for match in stale.finditer(doc.read_text())]
    assert not hits, hits


# ── final-review fixes ────────────────────────────────────────────────────────


def run_in_jail(tmp_path, script):
    import shutil
    import subprocess

    import pytest

    if not (shutil.which("bwrap") and subprocess.run(["bwrap", "--ro-bind", "/", "/", "true"]).returncode == 0):
        pytest.skip("needs a working bubblewrap")
    run = tmp_path / "run"
    run.mkdir(exist_ok=True)
    return subprocess.run(sandbox.build_jail_command(run, ["sh", "-c", script]), capture_output=True, text=True)


def test_jail_hides_the_rest_of_home_host_processes_and_repo_env(tmp_path):

    siblings = [path.name for path in config.REPOSITORY_ROOT.parent.iterdir()]
    result = run_in_jail(
        tmp_path,
        f"ls -A '{config.REPOSITORY_ROOT.parent}'; echo ---; test -e ~/.ssh && echo SSH; "
        f"ls /proc | grep -c '^[0-9]'; cat '{config.REPOSITORY_ROOT}/.env' 2>/dev/null | wc -c",
    )
    listing, rest = result.stdout.split("---\n")
    assert listing.split() == [config.REPOSITORY_ROOT.name] or len(siblings) == 1  # other projects are not mounted
    lines = rest.split()
    assert "SSH" not in lines
    assert int(lines[0]) < 10  # own PID namespace
    assert lines[1] == "0"  # the repo's .env is blanked


def test_api_index_lives_outside_the_read_only_repo():

    assert (
        config.REPOSITORY_ROOT not in config.API_INDEX_PATH.parents
        and Path.home() / ".cache" in config.API_INDEX_PATH.parents
    )


def test_hook_finds_the_run_from_a_subfolder(tmp_path):

    run = tmp_path / "run"
    run_workspace.provision_run_workspace(
        run, Brief(requirement="t", approach="feynman", minutes=1), environment_report()
    )
    (run / "scenes" / "s01").mkdir(parents=True)
    (run / "scenes" / "s01" / "plan.json").write_text("{}")
    result = run_hook(
        {
            "hook_event_name": "PostToolUse",
            "cwd": str(run / "scenes" / "s01"),
            "tool_name": "Write",
            "tool_input": {"file_path": str(run / "scenes" / "s01" / "plan.json")},
        }
    )
    assert result.returncode == 2 and (run / "log.jsonl").exists()


def test_status_survives_a_malformed_plan(tmp_path):

    from conftest import approve, approved_outline, make_script, write_brief, write_json_file

    write_brief(tmp_path / "r", objectives=["understand the topic"])
    approved_outline(tmp_path / "r", (30, 30))
    write_json_file(tmp_path / "r" / "script.json", make_script(30, 30))
    write_review(tmp_path / "r", "script", [])
    approve(tmp_path / "r", "script")
    (tmp_path / "r" / "scenes" / "s01").mkdir(parents=True)
    (tmp_path / "r" / "scenes" / "s01" / "plan.json").write_text('{"scene_id": "s01"}')
    assert any("s01 plan:" in step for step in status.next_steps(tmp_path / "r"))
    assert "next:" in status.status_text(tmp_path / "r")


def test_state_updates_are_safe_across_processes(tmp_path):
    import subprocess
    import sys

    code = (
        "import sys; from pathlib import Path; from app.workflow import ledger\n"
        "from schemas.run_state import ClipBuild\n"
        "for k in range(20): ledger.update_state(Path(sys.argv[1]), "
        "lambda s: s.clips.__setitem__(f'{sys.argv[2]}-{k}', ClipBuild(status='READY')))"
    )
    procs = [
        subprocess.Popen(
            [sys.executable, "-c", code, str(tmp_path), f"p{i}"], cwd=RUN_ENVIRONMENT.parent, stderr=subprocess.DEVNULL
        )
        for i in range(16)
    ]
    codes = [process.wait() for process in procs]

    assert codes == [0] * 16 and len(utilities.read_json(tmp_path / "state.json")["clips"]) == 320


def test_skill_scripts_are_the_repo_tools_not_copies():
    scripts = sorted((RUN_ENVIRONMENT / "skills" / "manim-ce-0-20-1-reference" / "scripts").glob("*.py"))
    assert scripts
    for script in scripts:
        target = (RUN_ENVIRONMENT.parent / "backend" / "tools" / script.name).resolve()
        assert script.is_symlink() and script.resolve() == target, script.name


def test_every_skill_and_agent_meets_the_standard():
    root = RUN_ENVIRONMENT.parent
    files = [
        *root.glob(".claude/skills/*/SKILL.md"),
        *RUN_ENVIRONMENT.glob("skills/*/SKILL.md"),
        *RUN_ENVIRONMENT.glob("agents/*.md"),
    ]
    assert len(files) == 10  # 2 runtime-environment skills, 8 subagents (no repo-session skills)
    for path in files:
        desc = frontmatter(path)["description"].strip()
        assert desc.startswith("Use when") and len(desc) <= 500, f"{path}: {desc[:60]}"
        body = path.read_text().split("---", 2)[2]
        assert len(body.split()) <= 650, f"{path}: {len(body.split())} words"


def test_run_environment_is_not_gitignored():
    import subprocess

    files = [
        str(path.relative_to(RUN_ENVIRONMENT.parent))
        for path in RUN_ENVIRONMENT.rglob("*")
        # template/ is the installed run template (templates.install_template), gitignored on purpose
        if path.is_file()
        and "__pycache__" not in path.parts
        and "template" not in path.relative_to(RUN_ENVIRONMENT).parts[:1]
    ]
    ignored = subprocess.run(
        ["git", "check-ignore", *files], cwd=RUN_ENVIRONMENT.parent, capture_output=True, text=True
    ).stdout
    assert not ignored.strip(), f"git ignores parts of the environment:\n{ignored}"


def test_the_command_is_named_after_the_project():
    import tomllib

    pyproject = tomllib.loads((RUN_ENVIRONMENT.parent / "pyproject.toml").read_text())
    assert pyproject["project"]["scripts"] == {"text-2-shorts": "app.cli:main"}


def test_the_workflow_skill_lists_every_reference_by_path():
    skill = (RUN_ENVIRONMENT / "skills" / "text-2-shorts-produce" / "SKILL.md").read_text()
    from schemas.outline_models.approaches import APPROACHES

    for reference in sorted(REFERENCES_DIRECTORY.glob("*.md")):
        if reference.stem.removeprefix("outline-") in APPROACHES:  # one per approach, named by the pattern
            assert "references/outline-<approach>.md" in skill and reference.stem[8:] in skill, reference.name
        else:
            assert f"references/{reference.name}" in skill, reference.name


def test_outline_and_topic_references_are_generated_from_the_script_prompts_package():
    import sys

    sys.path.insert(0, str(RUN_ENVIRONMENT / "prompts"))
    import export_references
    import script_prompts

    assert "{user_raw_input}" in script_prompts.REQ_MODIFIER_SYSTEM  # the one placeholder the topic prompt keeps
    for name, text in export_references.references().items():  # drift between the package and the references
        assert (REFERENCES_DIRECTORY / name).read_text() == text, (
            f"{name}: run runtime-environment/prompts/export_references.py"
        )


def test_the_layout_standard_names_only_helpers_the_gate_allows():
    import re
    import sys

    sys.path.insert(0, str(RUN_ENVIRONMENT / "prompts"))
    import export_references
    from validate_manim_code import PROJECT_SCENE_METHODS

    named = {re.match(r"self\.(\w+)", call)[1] for call in export_references.LAYOUT_HELPERS}
    assert named <= PROJECT_SCENE_METHODS, named - PROJECT_SCENE_METHODS


def test_conversation_on_haiku_builders_and_refactorers_on_opus_critics_and_audio_on_sonnet():
    builders = {
        "script-writer",
        "scene-planner",
        "scene-builder",
    }  # build and refactor outline, script, plans, scene code
    reviewers_and_audio = {"script-critic", "plan-critic", "video-critic", "accuracy-reviewer", "audio-refactorer"}
    agents = {path.stem: frontmatter(path) for path in RUN_ENVIRONMENT.glob("agents/*.md")}
    assert set(agents) == builders | reviewers_and_audio
    for name, fields in agents.items():
        expected = config.BUILD_MODEL if name in builders else config.REVIEW_AND_AUDIO_MODEL
        assert (fields["model"].strip(), fields["effort"].strip()) == (expected, "medium"), name
    assert (config.SESSION_MODEL, config.BUILD_MODEL, config.REVIEW_AND_AUDIO_MODEL) == (
        "claude-haiku-5-5",
        "claude-opus-5-5",
        "claude-sonnet-5-5",
    )
    command = sandbox.session_command()  # the session: the user's conversation, requirements, routing
    assert command[command.index("--model") + 1] == config.SESSION_MODEL


def test_every_write_and_command_is_shown_to_the_user(tmp_path):

    run = tmp_path / "run"
    run_workspace.provision_run_workspace(
        run, Brief(requirement="t", approach="feynman", minutes=1), environment_report()
    )
    (run / "preferences.json").write_text('{"tone": "warm"}')
    result = run_hook(
        {
            "hook_event_name": "PostToolUse",
            "cwd": str(run),
            "tool_name": "Write",
            "tool_input": {"file_path": str(run / "preferences.json")},
        }
    )
    shown = json.loads(result.stdout)["systemMessage"]
    assert result.returncode == 0 and "preferences.json" in shown and "valid" in shown
    result = run_hook(
        {
            "hook_event_name": "PostToolUse",
            "cwd": str(run),
            "tool_name": "Bash",
            "tool_input": {"command": "text-2-shorts voice ."},
        }
    )
    assert "text-2-shorts voice ." in json.loads(result.stdout)["systemMessage"]
    result = run_hook(
        {
            "hook_event_name": "PostToolUse",
            "cwd": str(run),
            "tool_name": "Task",
            "tool_input": {"subagent_type": "scene-builder", "description": "build s01"},
        }
    )
    assert "scene-builder" in json.loads(result.stdout)["systemMessage"]


def test_each_critic_has_a_tiered_rubric_the_validator_accepts():
    """Every rubric row in a critic's agent file is a criterion id its critique rounds may cite."""
    from app.workflow import critiques

    for kind, prefix in critiques.CRITERION_PREFIX.items():
        text = (RUN_ENVIRONMENT / "agents" / f"{critiques.CRITICS[kind]}.md").read_text()
        rows = re.findall(r"^\| ([A-Z]-[A-Z]\d{1,2}) \| ([\w-]+) \|", text, re.MULTILINE)
        ids = [criterion for criterion, _ in rows]
        assert ids and len(ids) == len(set(ids)), kind
        assert {criterion[0] for criterion in ids} == {prefix}, kind
        assert {criterion[2] for criterion in ids} == {"B", "G", "X"}, kind  # basic, good to have, great
        assert {aspect for _, aspect in rows} <= critiques.ASPECTS[kind], kind
    assert (REFERENCES_DIRECTORY / "critique-protocol.md").exists()


def test_renders_inside_the_session_jail_run_without_a_nested_jail_when_none_can_be_made(monkeypatch):
    """Claude Code's sandbox (always on in the session jail) forbids a nested user namespace, so `accept`/`final`
    could not start their render jail (Fourier run, 2026-12-01: "bwrap: No permissions to create new namespace")."""
    import subprocess
    import sys

    monkeypatch.setenv("TEXT_2_SHORTS_SESSION_JAIL", "1")
    monkeypatch.setattr(sandbox, "nested_jail_possible", lambda: False)
    prefix = sandbox.render_jail_prefix()
    assert "bwrap" not in prefix
    probe = [sys.executable, "-c", "import os; print(os.environ['TEXT_2_SHORTS_LOOK'])"]
    options = ["--bind", "/tmp", "/tmp", "--setenv", "TEXT_2_SHORTS_LOOK", "{}"]  # what the callers append
    assert subprocess.run(prefix + options + probe, capture_output=True, text=True).stdout.strip() == "{}"
    monkeypatch.delenv("TEXT_2_SHORTS_SESSION_JAIL")  # elsewhere (the host, tests) the render jail stays
    assert sandbox.render_jail_prefix()[:4] == ["nice", "-n", "10", "bwrap"]  # renders yield to the website (F57)
    turn = sandbox.build_jail_command(Path("/tmp/run"), ["claude", "-p"])
    assert turn[turn.index("TEXT_2_SHORTS_SESSION_JAIL") - 1 : turn.index("TEXT_2_SHORTS_SESSION_JAIL") + 2] == [
        "--setenv", "TEXT_2_SHORTS_SESSION_JAIL", "1"]  # fmt: skip


def test_the_jail_self_check_passes_here_and_reports_a_broken_jail(monkeypatch):  # F9: serve says it at startup
    import shutil
    import subprocess

    import pytest

    if not (shutil.which("bwrap") and subprocess.run(["bwrap", "--ro-bind", "/", "/", "true"]).returncode == 0):
        pytest.skip("needs a working bubblewrap")
    assert sandbox.jail_self_check() is None
    monkeypatch.setattr(sandbox, "build_jail_command", lambda run, command: ["sh", "-c", "echo broken >&2; exit 1"])
    assert sandbox.jail_self_check() == "broken"


def test_a_command_given_a_folder_inside_a_run_acts_on_the_run(tmp_path):  # F69: `.` from scenes/s01 broke voice
    import subprocess
    import sys

    run = tmp_path / "run"
    (run / "scenes" / "s01").mkdir(parents=True)
    (run / "brief.json").write_text("{}")
    cli = [sys.executable, "-m", "app.cli", "status", str(run / "scenes" / "s01")]
    subprocess.run(cli, capture_output=True, text=True, cwd=RUN_ENVIRONMENT.parent)
    assert (run / "logs" / "runtime.log").exists() and not (run / "scenes" / "s01" / "logs").exists()


def test_the_log_names_the_subagent_behind_each_call(tmp_path):  # F77: 1,136 of 1,211 rows had no agent
    run = tmp_path / "run"
    run.mkdir()
    (run / "brief.json").write_text("{}")
    call = {"hook_event_name": "PostToolUse", "cwd": str(run), "tool_name": "Bash", "tool_input": {"command": "./check"}}
    run_hook({**call, "agent_id": "a1", "agent_type": "audio-refactorer"})
    row = json.loads((run / "log.jsonl").read_text().splitlines()[-1])
    assert row["agent"] == "audio-refactorer"
    assert "sync:refactors" not in json.loads((run / "state.json").read_text() if (run / "state.json").exists() else "{}").get("attempts", {})


def test_a_failed_call_is_logged(tmp_path):  # F73: `task . s01` and `accept` failures left no line
    run = tmp_path / "run"
    run.mkdir()
    (run / "brief.json").write_text("{}")
    run_hook({"hook_event_name": "PostToolUseFailure", "cwd": str(run), "tool_name": "Bash",
              "tool_input": {"command": "text-2-shorts accept . s01"}, "error": "bwrap: No permissions"})  # fmt: skip
    row = json.loads((run / "log.jsonl").read_text().splitlines()[-1])
    assert "FAILED: bwrap: No permissions" in row["shown"] and "accept" in row["shown"]


def test_reading_an_invalid_file_is_not_a_new_mistake(tmp_path):  # F24/F74: one problem became 3 mistake rows
    run = tmp_path / "run"
    run.mkdir()
    (run / "brief.json").write_text("{}")
    (run / "script.json").write_text("{}")  # invalid
    read = run_hook({"hook_event_name": "PostToolUse", "cwd": str(run), "tool_name": "Read",
                     "tool_input": {"file_path": str(run / "script.json")}})  # fmt: skip
    assert read.returncode == 0 and not (run / "mistakes.jsonl").exists()
    written = run_hook({"hook_event_name": "PostToolUse", "cwd": str(run), "tool_name": "Write",
                        "tool_input": {"file_path": str(run / "script.json")}})  # fmt: skip
    assert written.returncode == 2 and (run / "mistakes.jsonl").exists()
