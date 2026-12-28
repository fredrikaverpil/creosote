from pathlib import Path

import pytest
from loguru import logger

from creosote.excludes import (
    get_excluded_deps_which_are_not_installed,
    get_redundant_excludes,
)
from creosote.models import DepName
from creosote.resolvers import find_dist_infos


@pytest.mark.parametrize(
    ["installed", "excluded_deps", "want"],
    [
        pytest.param(
            {"venv1": ["loguru"]},
            ["loguru"],
            [],
            id="installed",
        ),
        pytest.param(
            {"venv1": ["loguru"]},
            ["yolo"],
            ["yolo"],
            id="not installed",
        ),
        pytest.param(
            {"venv1": ["loguru"], "venv2": ["loguru"]},
            ["loguru"],
            [],
            id="installed in all of several venvs",
        ),
        pytest.param(
            {"venv1": ["loguru"], "venv2": []},
            ["loguru"],
            ["loguru"],
            id="not installed in one of several venvs",
        ),
        pytest.param(
            {"venv1": ["loguru"], "venv2": []},
            ["yolo"],
            ["yolo"],
            id="not installed in any of several venvs",
        ),
        pytest.param(
            {"venv1": ["PyYAML"]},
            ["pyyaml"],
            [],
            id="installed with different case",
        ),
        pytest.param(
            {"venv1": ["loguru"]},
            ["typing-extensions"],
            ["typing-extensions"],
            id="not installed, reported as given",
        ),
        pytest.param(
            {"venv1": ["loguru"]},
            ["yolo", "abc"],
            ["yolo", "abc"],
            id="several not installed",
        ),
        pytest.param(
            {"venv1": ["typing_extensions"]},
            ["typing-extensions"],
            [],
            id="installed with underscored folder name",
        ),
    ],
)
def test_get_excluded_deps_which_are_not_installed(
    tmp_path: Path,
    installed: dict[str, list[str]],
    excluded_deps: list[str],
    want: list[str],
) -> None:
    # arrange
    venvs: list[str] = []
    for venv, dep_names in installed.items():
        site_packages = tmp_path / venv / "site-packages"
        site_packages.mkdir(parents=True)
        for dep_name in dep_names:
            (site_packages / f"{dep_name}-1.2.3.dist-info").mkdir()
        venvs.append(str(tmp_path / venv))

    # act
    got = get_excluded_deps_which_are_not_installed(
        excluded_deps=[DepName(d) for d in excluded_deps],
        dist_infos={venv: find_dist_infos(venv) for venv in venvs},
    )

    # assert
    assert got == want


def test_get_excluded_deps_which_are_not_installed_names_venvs(
    tmp_path: Path,
) -> None:
    # arrange
    venv1 = tmp_path / "venv1"
    (venv1 / "site-packages" / "loguru-1.2.3.dist-info").mkdir(parents=True)
    venv2 = tmp_path / "venv2"
    (venv2 / "site-packages").mkdir(parents=True)
    warnings: list[str] = []
    sink_id = logger.add(
        lambda message: warnings.append(message.record["message"]), level="WARNING"
    )

    # act
    try:
        got = get_excluded_deps_which_are_not_installed(
            excluded_deps=[DepName("loguru"), DepName("yolo")],
            dist_infos={str(v): find_dist_infos(str(v)) for v in [venv1, venv2]},
        )
    finally:
        logger.remove(sink_id)

    # assert
    assert (got, warnings) == (
        ["loguru", "yolo"],
        [
            "Excluded dependencies not found in virtual environment:\n"
            + f"  loguru ({venv2})\n"
            + f"  yolo ({venv1}, {venv2})"
        ],
    )


@pytest.mark.parametrize(
    ["all_dep_names", "unused_dep_names", "exclude_deps", "want"],
    [
        pytest.param(
            ["requests", "yolo"],
            {"yolo"},
            ["yolo"],
            [],
            id="excluded dep is unused",
        ),
        pytest.param(
            ["requests", "yolo"],
            set(),
            ["yolo"],
            ["yolo"],
            id="excluded dep is imported",
        ),
        pytest.param(
            ["requests"],
            set(),
            ["yolo"],
            ["yolo"],
            id="excluded dep is not in dep spec",
        ),
        pytest.param(
            ["requests", "used", "unused"],
            {"unused"},
            ["used", "unused", "missing"],
            ["used", "missing"],
            id="mixed excludes",
        ),
        pytest.param(
            ["requests"],
            set(),
            [],
            [],
            id="no excludes",
        ),
        pytest.param(
            ["PyYAML", "typing-extensions"],
            {"PyYAML", "typing-extensions"},
            ["pyyaml", "typing_extensions"],
            [],
            id="excluded unused deps with different case and separators",
        ),
        pytest.param(
            ["PyYAML"],
            set(),
            ["pyyaml"],
            ["pyyaml"],
            id="excluded imported dep with different case",
        ),
    ],
)
def test_get_redundant_excludes(
    all_dep_names: list[str],
    unused_dep_names: set[str],
    exclude_deps: list[str],
    want: list[str],
) -> None:
    # act
    got = get_redundant_excludes(
        all_dep_names={DepName(n) for n in all_dep_names},
        unused_dep_names={DepName(n) for n in unused_dep_names},
        exclude_deps=[DepName(n) for n in exclude_deps],
        deps_file="pyproject.toml",
    )

    # assert
    assert got == want
