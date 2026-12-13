from pathlib import Path

import pytest
from packaging.markers import default_environment

from creosote.markers import marker_environments, python_full_versions

HOST = dict(default_environment())


@pytest.mark.parametrize(
    ["pyvenv_cfg", "want"],
    [
        pytest.param(
            "home = /usr/bin\nuv = 0.13.13\nversion_info = 3.11\n",
            ["3.11.0", "3.11.99"],
            id="uv, X.Y only",
        ),
        pytest.param(
            "home = /usr/bin\nversion = 3.11.17\n",
            ["3.11.17"],
            id="stdlib venv",
        ),
        pytest.param(
            "home = /usr/bin\nversion_info = 3.12.3.final.0\nvirtualenv = 20.26.3\n",
            ["3.12.3"],
            id="virtualenv",
        ),
        pytest.param(
            "version = 3.13.1\nversion_info = 3.12.3\n",
            ["3.12.3"],
            id="version_info before version",
        ),
        pytest.param(
            "version = 3.14.0rc1\n",
            ["3.14.0", "3.14.99"],
            id="pre-release",
        ),
        pytest.param(
            "home = /usr/bin\n",
            [],
            id="no version",
        ),
        pytest.param(
            "version = 3\n",
            [],
            id="major only",
        ),
    ],
)
def test_python_full_versions(tmp_path: Path, pyvenv_cfg: str, want: list[str]) -> None:
    # arrange
    _ = (tmp_path / "pyvenv.cfg").write_text(pyvenv_cfg, encoding="utf-8")

    # act
    got = python_full_versions(str(tmp_path))

    # assert
    assert got == want


def test_python_full_versions_missing_pyvenv_cfg(tmp_path: Path) -> None:
    # act
    got = python_full_versions(str(tmp_path))

    # assert
    assert got == []


def test_marker_environments_without_venvs() -> None:
    # act
    got = marker_environments([])

    # assert
    assert got == [HOST]


def test_marker_environments(tmp_path: Path) -> None:
    # arrange
    uv_venv = tmp_path / "uv"
    uv_venv.mkdir()
    _ = (uv_venv / "pyvenv.cfg").write_text("version_info = 3.11\n", encoding="utf-8")
    stdlib_venv = tmp_path / "stdlib"
    stdlib_venv.mkdir()
    _ = (stdlib_venv / "pyvenv.cfg").write_text("version = 3.13.1\n", encoding="utf-8")
    no_cfg_venv = tmp_path / "no-cfg"
    no_cfg_venv.mkdir()

    # act
    got = marker_environments([str(uv_venv), str(stdlib_venv), str(no_cfg_venv)])

    # assert
    assert got == [
        HOST | {"python_version": "3.11", "python_full_version": "3.11.0"},
        HOST | {"python_version": "3.11", "python_full_version": "3.11.99"},
        HOST | {"python_version": "3.13", "python_full_version": "3.13.1"},
        HOST,
    ]
