#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# ///
"""Record Creosote's outcome on real projects. See e2e/README.md."""

import argparse
import json
import os
import re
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
PROBE = E2E / "probe.py"
ROOT = E2E.parent

Project = dict[str, Any]


def current_os() -> str:
    return {"darwin": "macos", "win32": "windows"}.get(sys.platform, sys.platform)


def run(
    cmd: list[str], cwd: Path | None = None, env: dict[str, str] | None = None
) -> None:
    print("+", " ".join(cmd), file=sys.stderr)
    subprocess.run(  # noqa: S603
        cmd, cwd=cwd, env=os.environ | env if env is not None else None, check=True
    )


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
    repo: Path = REPOS / str(project["name"])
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


def canonical(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def cross_check(project: Project, result: dict[str, Any]) -> list[str]:
    """Compare used and unused deps with e2e/probe.py, which skips Creosote.

    Skips excluded deps, those in the project's `cross-check-skip`, and those
    not installed: for these, both could only guess the import name.
    """
    repo = REPOS / project["name"]
    bin_dir = "Scripts" if sys.platform == "win32" else "bin"
    probe = json.loads(
        output(
            [str(repo / ".venv" / bin_dir / "python"), "-I", str(PROBE)]
            + result["config"]["paths"],
            cwd=repo,
        )
    )
    installed = {canonical(dist) for dist in probe["installed"]}
    importers = {canonical(dist): files for dist, files in probe["imports"].items()}
    skip = {
        canonical(name)
        for name in result["config"]["exclude_deps"]
        + project.get("cross-check-skip", [])
    }
    problems = [f"probe could not parse {path}" for path in probe["errors"]]
    for dep in result["dependencies"]:
        given = dep["name"]["given"]
        name = canonical(given)
        if name in skip or name not in installed:
            continue
        files = importers.get(name, [])
        if bool(files) == (given in result["unused_deps"]):
            state = f"imported in {files[0]}" if files else "not imported"
            problems.append(f"{given}: Creosote and probe disagree ({state})")
    return problems


def record(settings: dict[str, Any], project: Project) -> list[str]:
    """Write the project's output to its expected file, then cross-check it."""
    EXPECTED.mkdir(exist_ok=True)
    path = EXPECTED / f"{project['name']}.{current_os()}.json"
    result = creosote(settings, project)
    path.write_text(result, newline="\n")
    return cross_check(project, json.loads(result))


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

    failed = False
    for project in projects:
        for problem in record(settings, project):
            print(f"{project['name']}: {problem}", file=sys.stderr)
            failed = True
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
