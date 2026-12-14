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
    subprocess.run(cmd, cwd=cwd, env=env and os.environ | env, check=True)  # noqa: S603


def output(cmd: list[str], cwd: Path | None = None) -> str:
    return subprocess.run(  # noqa: S603
        cmd, cwd=cwd, check=True, capture_output=True, text=True
    ).stdout.strip()


def load_manifest() -> tuple[dict[str, Any], list[Project]]:
    with MANIFEST.open("rb") as f:
        manifest = tomllib.load(f)
    return manifest["settings"], manifest["projects"]


def clone(project: Project) -> Path:
    """Check out the project's pinned commit, cloning at depth 1 if needed."""
    repo: Path = REPOS / project["name"]
    if repo.is_dir():
        if output(["git", "rev-parse", "HEAD"], cwd=repo) == project["commit"]:
            return repo
    else:
        repo.mkdir(parents=True)
        run(
            ["git", "-c", "advice.defaultBranchName=false", "init", "--quiet"], cwd=repo
        )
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

    Creosote runs under the project's Python: it parses code with the
    running interpreter's grammar.
    """
    repo = clone(project)
    install(settings, project, repo)
    cmd = [
        "uv",
        "run",
        "--quiet",
        "--no-project",
        "--python",
        project["python"],
        "--with-editable",
        str(ROOT),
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

    Skips excluded deps and those in the project's `cross-check-skip`.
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
    imports_by_dist: dict[str, set[str]] = {}
    for name, dists in probe["distributions"].items():
        for dist in dists:
            imports_by_dist.setdefault(canonical(dist), set()).add(name)
    skip = {
        canonical(name)
        for name in result["config"]["exclude_deps"]
        + project.get("cross-check-skip", [])
    }
    problems = [f"probe could not parse {path}" for path in probe["errors"]]
    for dep in result["dependencies"]:
        given = dep["name"]["given"]
        name = canonical(given)
        if name in skip:
            continue
        # Not installed: guess the import name, as Creosote does.
        names = imports_by_dist.get(name, {name.replace("-", "_")})
        used = sorted(n for n in names if n in probe["imports"])
        if bool(used) == (given in result["unused"]):
            state = f"imported as {', '.join(used)}" if used else "not imported"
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
