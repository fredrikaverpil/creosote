#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# ///
"""Run Creosote on real projects and record the outcome. See e2e/README.md."""

import argparse
import os
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

E2E = Path(__file__).resolve().parent
MANIFEST = E2E / "projects.toml"
WORK = E2E / "work"
REPOS = WORK / "repos"
EXPECTED = E2E / "expected"
ROOT = E2E.parent

Project = dict[str, Any]


def current_os() -> str:
    return {"darwin": "macos", "win32": "windows"}.get(sys.platform, sys.platform)


def run(
    cmd: list[str], cwd: Path | None = None, env: dict[str, str] | None = None
) -> None:
    print("+", " ".join(cmd), file=sys.stderr)
    subprocess.run(cmd, cwd=cwd, env=os.environ | env if env else None, check=True)  # noqa: S603


def output(cmd: list[str], cwd: Path | None = None, check: bool = True) -> str:
    return subprocess.run(  # noqa: S603
        cmd, cwd=cwd, check=check, capture_output=True, text=True
    ).stdout.strip()


def load_manifest() -> tuple[dict[str, Any], list[Project]]:
    with MANIFEST.open("rb") as f:
        manifest = tomllib.load(f)
    return manifest["settings"], manifest["projects"]


def clone(project: Project) -> Path:
    """Check out the project's pinned commit, cloning at depth 1 if needed."""
    repo: Path = REPOS / project["name"]
    head = ["git", "rev-parse", "--verify", "--quiet", "HEAD"]
    if repo.is_dir() and output(head, cwd=repo, check=False) == project["commit"]:
        return repo
    repo.mkdir(parents=True, exist_ok=True)
    # Also repairs a clone whose first fetch was interrupted.
    run(["git", "-c", "advice.defaultBranchName=false", "init", "--quiet"], cwd=repo)
    run(
        ["git", "fetch", "--quiet", "--depth", "1", project["repo"], project["commit"]],
        cwd=repo,
    )
    run(["git", "checkout", "--quiet", "--force", "FETCH_HEAD"], cwd=repo)
    return repo


def install(settings: dict[str, Any], project: Project, repo: Path) -> None:
    """Install the project into a fresh .venv in its clone."""
    venv = repo / ".venv"
    run(["uv", "venv", "--quiet", "--clear", "--python", project["python"], str(venv)])
    run(
        [
            "uv",
            "pip",
            "install",
            "--quiet",
            "--python",
            str(venv),
            "--exclude-newer",
            settings["exclude-newer"],
            *project.get("install", ["-e", "."]),
        ],
        cwd=repo,
        env=project.get("env"),
    )


def creosote(settings: dict[str, Any], project: Project) -> str:
    """Install the project, run Creosote in it and return its JSON output.

    Creosote runs under `creosote-python`, at least as new as any project's
    Python: it parses code with the running interpreter's grammar. Its
    dependencies come from uv.lock.
    """
    repo = clone(project)
    install(settings, project, repo)
    cmd = [
        "uv",
        "run",
        "--quiet",
        "--locked",
        "--no-default-groups",
        "--project",
        str(ROOT),
        "--python",
        settings["creosote-python"],
        "creosote",
        "--format",
        "json",
        # uv run points VIRTUAL_ENV at its own environment.
        "--venv",
        ".venv",
        *project.get("creosote-args", []),
    ]
    print("+", " ".join(cmd), file=sys.stderr)
    env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}
    env["UV_PROJECT_ENVIRONMENT"] = str(WORK / "creosote" / settings["creosote-python"])
    result = subprocess.run(  # noqa: S603
        cmd, cwd=repo, env=env, capture_output=True, text=True, check=False
    )
    if result.stderr:
        print(result.stderr, file=sys.stderr, end="")
    if not result.stdout:
        sys.exit(f"{project['name']}: no output, exit code {result.returncode}")
    return result.stdout


def record(settings: dict[str, Any], project: Project) -> None:
    """Write the project's output to its expected file for the current OS."""
    EXPECTED.mkdir(exist_ok=True)
    path = EXPECTED / f"{project['name']}.{current_os()}.json"
    path.write_text(creosote(settings, project), newline="\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("projects", nargs="*", help="project names (default: all)")
    args = parser.parse_args()
    # Git in a broken clone must not fall back to Creosote's own repository.
    os.environ["GIT_CEILING_DIRECTORIES"] = str(REPOS)

    settings, projects = load_manifest()
    if args.projects:
        unknown = set(args.projects) - {p["name"] for p in projects}
        if unknown:
            parser.error(f"unknown projects: {', '.join(sorted(unknown))}")
        projects = [p for p in projects if p["name"] in args.projects]

    for project in projects:
        record(settings, project)


if __name__ == "__main__":
    main()
