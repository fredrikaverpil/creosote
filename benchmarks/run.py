#!/usr/bin/env python3
"""Benchmark Creosote's N-scaling pipeline stages.

Stages:
  imports  Parse N Python files for imports (PR #419 workload).
  deps     Read N declared dependencies from pyproject.toml and requirements.txt.
  venv     Scan N .dist-info folders and parse their RECORD files.
  resolve  Index N imports and associate them with dependencies (508ac61 workload).

Examples:
  uv run benchmarks/run.py
  uv run benchmarks/run.py imports resolve
  uv run benchmarks/run.py --compare main
  uv run benchmarks/run.py imports --runs 7 --compare HEAD~1
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import os
import shutil
import statistics
import subprocess
import sys
import tarfile
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from loguru import logger

import creosote

# Imported per stage at runtime: a --compare ref may lack another stage's API
# ruff: noqa: PLC0415
if TYPE_CHECKING:
    from creosote.models import DepName, ImportInfo

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = Path(__file__).resolve()
GIT = shutil.which("git") or "git"

DEFAULT_RUNS = 5


@dataclasses.dataclass(frozen=True, slots=True)
class BenchResult:
    stage: str
    case: str
    median_s: float
    min_s: float


def measure(stage: str, case: str, fn: Callable[[], object], runs: int) -> BenchResult:
    fn()  # warmup
    timings: list[float] = []
    for _ in range(runs):
        start = time.perf_counter()
        fn()
        timings.append(time.perf_counter() - start)
    return BenchResult(
        stage=stage,
        case=case,
        median_s=statistics.median(timings),
        min_s=min(timings),
    )


def format_duration(seconds: float) -> str:
    if seconds < 1.0:
        return f"{seconds * 1000:.1f}ms"
    return f"{seconds:.3f}s"


def bench_imports(runs: int) -> list[BenchResult]:
    """Parse N files with unique/shared imports and function bodies."""
    from creosote.imports import parse_code

    results: list[BenchResult] = []
    shared = "".join(f"import shared_{i}\n" for i in range(10))
    body_code = (
        "def compute(items):\n"
        "    total = 0\n"
        "    for x in items:\n"
        "        if x > 0:\n"
        "            total += (x * 2) + 1\n"
        "    return total\n\n"
        "def lazy():\n"
        "    from deferred_pkg import helper\n"
        "    return helper([1, 2, 3])\n"
    )
    for file_count in (250, 1_000, 4_000):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for f in range(file_count):
                imports = "".join(f"from pkg.mod_{f}_{i} import y\n" for i in range(30))
                (root / f"m{f}.py").write_text(
                    imports + shared + body_code, encoding="utf-8"
                )
            results.append(
                measure(
                    "imports",
                    f"{file_count:>5} files ({file_count * 41:>7} imports)",
                    lambda p=root: parse_code([p]),
                    runs,
                )
            )
    return results


def _write_pyproject(path: Path, dep_count: int) -> None:
    # Split across PEP 621 and PEP 735 (with include-group), with markers and
    # overlapping declarations to exercise sort + dedupe.
    group_size = max(1, dep_count // 4)
    pep621 = [
        f"  \"pkg-{i}>=1.0; python_version >= '3.11'\""
        if i % 5 == 0
        else f'  "pkg-{i}>=1.0"'
        for i in range(dep_count - group_size)
    ]
    group_a = [f'  "pkg-{i}>=1.0"' for i in range(group_size)]
    group_b = ['  { include-group = "group-a" }'] + [
        f'  "dev-pkg-{i}>=1.0"' for i in range(group_size)
    ]
    lines = [
        "[project]",
        'name = "bench"',
        "dependencies = [",
        ",\n".join(pep621),
        "]",
        "",
        "[dependency-groups]",
        "group-a = [",
        ",\n".join(group_a),
        "]",
        "group-b = [",
        ",\n".join(group_b),
        "]",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_requirements(path: Path, dep_count: int) -> None:
    lines = [
        f'pkg-{i}>=1.0,<2.0; sys_platform == "linux"'
        if i % 5 == 0
        else f"pkg-{i}>=1.0,<2.0"
        for i in range(dep_count)
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def bench_deps(runs: int) -> list[BenchResult]:
    """Read N declared dependencies from pyproject.toml and requirements.txt."""
    from creosote.dependencies import read_dependencies

    results: list[BenchResult] = []
    sections = ["project.dependencies", "dependency-groups.group-b"]
    for dep_count in (100, 500, 2_000):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pyproject = root / "pyproject.toml"
            _write_pyproject(pyproject, dep_count)
            results.append(
                measure(
                    "deps",
                    f"pyproject.toml   {dep_count:>5} deps",
                    lambda p=pyproject: read_dependencies(p, sections),
                    runs,
                )
            )
            reqs = root / "requirements.txt"
            _write_requirements(reqs, dep_count)
            results.append(
                measure(
                    "deps",
                    f"requirements.txt {dep_count:>5} deps",
                    lambda p=reqs: read_dependencies(p, []),
                    runs,
                )
            )
    return results


def _populate_synthetic_venv(venv: Path, pkg_count: int) -> list[DepName]:
    from creosote.models import DepName

    site_packages = venv / "lib" / "python3.12" / "site-packages"
    site_packages.mkdir(parents=True)
    dep_names: list[DepName] = []
    for i in range(pkg_count):
        dep_name = f"pkg-{i}"
        mod_name = f"pkg_{i}"
        dep_names.append(DepName(dep_name))
        # Nested package dirs exercise find_dist_infos pruning at site-packages.
        (site_packages / mod_name / "sub" / "deep").mkdir(parents=True)
        dist_info = site_packages / f"{mod_name}-1.0.0.dist-info"
        dist_info.mkdir()
        if i % 100 == 0:
            # Long-tail distribution with 1,200 RECORD lines
            record_lines = [f"{mod_name}/__init__.py,sha256=abc,100"] + [
                f"{mod_name}/sub_{j // 40}/mod_{j}.py,sha256=abc,100"
                for j in range(1_200)
            ]
        elif i % 10 == 0:
            # PEP 420 namespace package with 50 portions under a .pth dir
            pth_name = f"{mod_name}.pth"
            pth_dir = f"{mod_name}_extra"
            (site_packages / pth_name).write_text(f"{pth_dir}\n", encoding="utf-8")
            record_lines = [f"{pth_name},sha256=abc,12"] + [
                f"{pth_dir}/ns_{i}/sub_{j}/__init__.py,sha256=abc,100"
                for j in range(50)
            ]
        else:
            record_lines = [f"{mod_name}/__init__.py,sha256=abc,100"] + [
                f"{mod_name}/mod_{j}.py,sha256=abc,100" for j in range(20)
            ]
        (dist_info / "RECORD").write_text(
            "\n".join(record_lines) + "\n", encoding="utf-8"
        )
    return dep_names


def bench_venv(runs: int) -> list[BenchResult]:
    """Scan N .dist-info folders and parse their RECORD files."""
    from creosote.resolvers import DepsResolver
    from creosote.venv import find_dist_infos

    results: list[BenchResult] = []
    for pkg_count in (100, 500, 2_000):
        with tempfile.TemporaryDirectory() as tmp:
            venv = Path(tmp) / ".venv"
            dep_names = _populate_synthetic_venv(venv, pkg_count)
            results.append(
                measure(
                    "venv",
                    f"find_dist_infos  {pkg_count:>5} pkgs",
                    lambda v=venv: find_dist_infos(v),
                    runs,
                )
            )
            dist_infos = find_dist_infos(venv)

            def _populate(
                names: list[DepName] = dep_names,
                infos: list[tuple[DepName, Path]] = dist_infos,
            ) -> None:
                resolver = DepsResolver(
                    imports=[], dependency_names=names, dist_infos=infos
                )
                resolver.populate_dependency_info()

            results.append(
                measure(
                    "venv",
                    f"RECORD parse     {pkg_count:>5} pkgs",
                    _populate,
                    runs,
                )
            )
    return results


def _build_resolve_fixture(
    import_count: int, dep_count: int = 200
) -> tuple[list[ImportInfo], list[DepName], list[list[str]]]:
    from creosote.models import DepName, ImportInfo

    namespace_deps = 20
    namespace_portions = 68
    imports = [
        ImportInfo(
            module=(
                f"ns_{i % namespace_deps}",
                f"sub_{i % namespace_portions}",
                f"mod_{i}",
            ),
            name=(f"sym_{i}",),
        )
        if i % 3 == 0
        else ImportInfo(module=(f"pkg_{i % dep_count}", f"mod_{i}"), name=("y",))
        for i in range(import_count)
    ]
    dep_names = [DepName(f"pkg-{i}") for i in range(dep_count)]
    # First 20 deps mimic PEP 420 namespace packages with 68 portions (508ac61)
    record_names: list[list[str]] = [
        [f"ns_{i}.sub_{j}" for j in range(namespace_portions)]
        if i < namespace_deps
        else [f"pkg_{i}"]
        for i in range(dep_count)
    ]
    return imports, dep_names, record_names


def bench_resolve(runs: int) -> list[BenchResult]:
    """Index N imports and associate them with 200 dependencies."""
    from creosote.resolvers import DepsResolver

    results: list[BenchResult] = []
    for import_count in (10_000, 60_000, 240_000):
        imports, dep_names, record_names = _build_resolve_fixture(import_count)

        def _resolve(
            imps: list[ImportInfo] = imports,
            names: list[DepName] = dep_names,
            rec_names: list[list[str]] = record_names,
        ) -> None:
            resolver = DepsResolver(imports=imps, dependency_names=names, dist_infos=[])
            for dep_info, rnames in zip(resolver.dependencies, rec_names, strict=True):
                dep_info.record_import_names = rnames
            resolver.resolve_unused_dependencies()

        results.append(
            measure(
                "resolve",
                f"{import_count:>7} imports, 200 deps",
                _resolve,
                runs,
            )
        )
    return results


STAGE_RUNNERS: dict[str, Callable[[int], list[BenchResult]]] = {
    "imports": bench_imports,
    "deps": bench_deps,
    "venv": bench_venv,
    "resolve": bench_resolve,
}
STAGES = tuple(STAGE_RUNNERS)


def run_stages(stages: list[str], runs: int) -> list[BenchResult]:
    results: list[BenchResult] = []
    for stage in stages:
        results.extend(STAGE_RUNNERS[stage](runs))
    return results


def run_in_subprocess(src_dir: Path, stages: list[str], runs: int) -> list[BenchResult]:
    env = os.environ.copy()
    existing_pythonpath = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = (
        f"{src_dir}{os.pathsep}{existing_pythonpath}"
        if existing_pythonpath
        else str(src_dir)
    )
    proc = subprocess.run(  # noqa: S603
        [
            sys.executable,
            str(SCRIPT),
            *stages,
            "--runs",
            str(runs),
            "--json",
            "--expect-src",
            str(src_dir),
        ],
        env=env,
        check=True,
        stdout=subprocess.PIPE,
        text=True,
    )
    raw: list[dict[str, Any]] = json.loads(proc.stdout)
    return [BenchResult(**item) for item in raw]


def merge_rounds(rounds: list[list[BenchResult]]) -> list[BenchResult]:
    return [
        BenchResult(
            stage=case[0].stage,
            case=case[0].case,
            median_s=statistics.median(r.median_s for r in case),
            min_s=min(r.min_s for r in case),
        )
        for case in zip(*rounds, strict=True)
    ]


def run_compare(ref: str, stages: list[str], runs: int) -> int:
    base_rounds: list[list[BenchResult]] = []
    current_rounds: list[list[BenchResult]] = []
    with tempfile.TemporaryDirectory(prefix="creosote-bench-") as tmp:
        archive = Path(tmp) / "src.tar"
        archived = subprocess.run(  # noqa: S603
            [GIT, "archive", "--format=tar", f"--output={archive}", ref, "src"],
            cwd=ROOT,
            check=False,
        )
        if archived.returncode != 0:
            print(f"error: could not export src from git ref {ref!r}", file=sys.stderr)
            return 1
        with tarfile.open(archive) as tar:
            tar.extractall(tmp, filter="data")

        # Alternate the sides, so that a change in machine load hits both
        sides = [(Path(tmp) / "src", base_rounds), (ROOT / "src", current_rounds)]
        try:
            for _ in range(runs):
                for src_dir, rounds in sides:
                    rounds.append(run_in_subprocess(src_dir, stages, runs=1))
                sides.reverse()
        except subprocess.CalledProcessError as exc:
            print(
                f"error: benchmark subprocess failed (exit {exc.returncode})",
                file=sys.stderr,
            )
            return 1

    print_comparison(ref, merge_rounds(base_rounds), merge_rounds(current_rounds))
    return 0


def print_results(results: list[BenchResult]) -> None:
    current_stage = ""
    for r in results:
        if r.stage != current_stage:
            if current_stage:
                print()
            print(f"[{r.stage}]")
            current_stage = r.stage
        print(
            f"  {r.case:<36}  median {format_duration(r.median_s):>8}"
            f"  min {format_duration(r.min_s):>8}"
        )


def print_comparison(
    ref: str, base: list[BenchResult], current: list[BenchResult]
) -> None:
    current_stage = ""
    ref_col = max(10, len(ref))
    header = f"  {'case':<36}  {ref:>{ref_col}}  {'current':>10}  {'delta':>9}"
    for b, c in zip(base, current, strict=True):
        if c.stage != current_stage:
            if current_stage:
                print()
            print(f"[{c.stage}]")
            print(header)
            current_stage = c.stage
        pct = ((c.median_s - b.median_s) / b.median_s * 100) if b.median_s else 0.0
        print(
            f"  {c.case:<36}  {format_duration(b.median_s):>{ref_col}}"
            f"  {format_duration(c.median_s):>10}  {pct:>+8.1f}%"
        )


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Benchmark Creosote's N-scaling pipeline stages."
    )
    parser.add_argument(
        "stages",
        nargs="*",
        metavar="STAGE",
        help=f"Stages to benchmark: {', '.join(STAGES)} (default: all).",
    )
    parser.add_argument(
        "--runs",
        type=int,
        default=DEFAULT_RUNS,
        help=f"Timed iterations per case (default: {DEFAULT_RUNS}).",
    )
    parser.add_argument(
        "--compare",
        metavar="REF",
        help="Compare current working tree against another git ref.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit results as JSON (used internally by --compare).",
    )
    parser.add_argument(
        "--expect-src",
        help=argparse.SUPPRESS,
    )
    args = parser.parse_args(argv)
    if args.runs < 1:
        parser.error("--runs must be at least 1")
    unknown = [s for s in args.stages if s not in STAGES]
    if unknown:
        parser.error(
            f"unknown stage(s): {', '.join(unknown)} (choose from {', '.join(STAGES)})"
        )
    args.stages = list(dict.fromkeys(args.stages)) if args.stages else list(STAGES)
    return args


def main(argv: list[str] | None = None) -> int:
    logger.remove()
    args = parse_args(sys.argv[1:] if argv is None else argv)
    if args.expect_src:
        expected = Path(args.expect_src).resolve()
        actual = Path(creosote.__file__).resolve()
        if not actual.is_relative_to(expected):
            print(
                f"error: imported creosote from {actual}, expected under {expected}",
                file=sys.stderr,
            )
            return 2
    if args.compare:
        return run_compare(args.compare, args.stages, args.runs)

    results = run_stages(args.stages, args.runs)
    if args.json:
        print(json.dumps([dataclasses.asdict(r) for r in results]))
    else:
        print_results(results)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
