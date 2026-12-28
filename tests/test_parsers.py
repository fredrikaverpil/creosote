from pathlib import Path

import pytest

from creosote.parsers import get_marked_deps_which_are_not_installed
from creosote.resolvers import find_dist_infos


@pytest.mark.parametrize(
    ["installed", "marked_deps", "want"],
    [
        pytest.param([], [], [], id="no marked deps"),
        pytest.param(
            ["pywin32"], ["pywin32", "pyobjc"], ["pyobjc"], id="one not installed"
        ),
        pytest.param(
            ["typing_extensions"],
            ["typing-extensions"],
            [],
            id="installed with underscored folder name",
        ),
    ],
)
def test_get_marked_deps_which_are_not_installed(
    tmp_path: Path,
    installed: list[str],
    marked_deps: list[str],
    want: list[str],
) -> None:
    # arrange
    site_packages = tmp_path / "venv" / "site-packages"
    site_packages.mkdir(parents=True)
    for dep_name in installed:
        (site_packages / f"{dep_name}-1.2.3.dist-info").mkdir()

    # act
    got = get_marked_deps_which_are_not_installed(
        marked_deps=marked_deps,
        dist_infos={"venv": find_dist_infos(str(tmp_path / "venv"))},
    )

    # assert
    assert got == want
