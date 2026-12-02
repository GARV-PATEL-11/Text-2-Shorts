"""Run workspaces: creating one from the user's requirements and finding it from a path."""

from __future__ import annotations

import logging
import re
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

from schemas.requirements import Brief, EnvironmentReport

from app.config import (
    PYTHON_EXECUTABLE,
    REPOSITORY_ROOT,
    RUN_ENVIRONMENT,
    RUNS_DIRECTORY,
    SCENE_BUILDER_AGENT_PATH,
    TOOLS_DIRECTORY,
)
from app.utilities import content_hash
from app.workflow.ledger import update_state


def brief_from_arguments(arguments) -> Brief:
    """Stage 1: the user's requirements as a validated `Brief` (raises ValidationError when they are not valid)."""
    return Brief.model_validate(
        {
            "requirement": arguments.requirement,
            "objectives": arguments.objective,
            "audience": arguments.audience,
            "style": arguments.style,
            "approach": arguments.approach,
            "minutes": arguments.minutes,
            "pace": arguments.pace,
            "notes": arguments.notes,
            "tts": arguments.tts,
        }
    )


class RunNotCreated(Exception):
    """Why a run cannot start (missing tools, credentials or font), in words the user can act on."""


def environment_check() -> EnvironmentReport:
    """What preflight finds on this machine (Manim, LaTeX, ffmpeg, bubblewrap, Claude Code)."""
    preflight = subprocess.run(
        [PYTHON_EXECUTABLE, str(TOOLS_DIRECTORY / "preflight.py")], capture_output=True, text=True
    )
    return EnvironmentReport.model_validate_json(preflight.stdout)


def voice_credentials_problem(tts: str) -> str | None:
    if tts == "polly":
        from app.narration import aws_session

        if aws_session().get_credentials() is None:
            return (
                "AWS credentials not found for Polly — set AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY (in .env), "
                "or run `aws configure` (or use Google)"
            )
        return None
    import google.auth

    try:
        google.auth.default()
    except google.auth.exceptions.DefaultCredentialsError:
        return (
            "Google credentials not found — run `gcloud auth application-default login` or set "
            "GOOGLE_APPLICATION_CREDENTIALS (or use Polly)"
        )
    return None


def create_run(brief: Brief, runs_directory: Path = RUNS_DIRECTORY) -> Path:
    """A new run workspace for this brief, after the checks that would otherwise fail only at render time."""
    environment = environment_check()
    if environment.problems:
        logging.getLogger(__name__).warning("run not created: %s", environment.problems)
        raise RunNotCreated(f"Preflight failed: {', '.join(environment.problems)}")
    if problem := voice_credentials_problem(brief.tts):
        raise RunNotCreated(problem)
    slug = re.sub(r"[^a-z0-9]+", "-", brief.requirement.lower())[:40].strip("-")
    stem = f"{datetime.now():%Y%m%d-%H%M%S}-{slug}"
    run = runs_directory / stem
    copy = 1
    while run.exists():  # the same topic twice in one second (a duplicate, a double click): never reuse a folder
        copy += 1
        run = runs_directory / f"{stem}-{copy}"
    try:
        provision_run_workspace(run, brief, environment)
    except BaseException:
        shutil.rmtree(run, ignore_errors=True)  # never a half-made run folder
        raise
    logging.getLogger(__name__).info("run %s created", run.name)
    return run


def provision_run_workspace(run: Path, brief: Brief, environment: EnvironmentReport) -> None:
    """Create one run workspace from the environment definition in runtime-environment/
    (the run's own CLAUDE.md + inputs)."""
    run.mkdir(parents=True)
    (run / "brief.json").write_text(brief.model_dump_json(indent=2))
    (run / "environment_report.json").write_text(environment.model_dump_json(indent=2))
    (run / "CLAUDE.md").write_text((RUN_ENVIRONMENT / "workspace" / "CLAUDE.md").read_text())
    if (REPOSITORY_ROOT / "preferences.json").exists():  # standing preferences carry into every new run
        shutil.copy(REPOSITORY_ROOT / "preferences.json", run / "preferences.json")
    pin_builder_prompt(run)


def pin_builder_prompt(run: Path) -> None:
    """The scene-builder prompt this run is built with, as a hash in its clip keys: editing the prompt later does not
    make this run's clips stale (and rebuild them at Opus cost). A run made before pinning uses the live prompt."""
    prompt = content_hash(SCENE_BUILDER_AGENT_PATH.read_text()) if SCENE_BUILDER_AGENT_PATH.exists() else None
    update_state(run, lambda state: setattr(state, "builder_prompt", prompt))


def find_run_directory(*starts) -> Path | None:
    """The run folder (the one holding brief.json) at or above any of the given paths."""
    for start in filter(None, starts):
        start_path = Path(start).resolve()
        found = next(
            (directory for directory in [start_path, *start_path.parents] if (directory / "brief.json").exists()), None
        )
        if found:
            return found
    return None


def resolve_run_path(arguments):
    arguments.run = str(Path(arguments.run).resolve())
    return arguments
