import json
import subprocess
import sysconfig
from importlib.machinery import EXTENSION_SUFFIXES
from pathlib import Path
from typing import Any

import pytest
from packaging.markers import default_environment

from creosote import probe
from tests.fixtures.integration import VenvManager


def run_probe(venv_path: Path, import_paths: list[str]) -> dict[str, Any]:  # pyright: ignore[reportExplicitAny]
    scripts_path = sysconfig.get_path("scripts", "venv", vars={"base": str(venv_path)})
    process = subprocess.run(  # noqa: S603
        [str(Path(scripts_path) / "python"), "-I", probe.__file__],
        input=json.dumps(import_paths),
        capture_output=True,
        check=True,
        text=True,
    )
    result: dict[str, Any] = json.loads(process.stdout)  # pyright: ignore[reportExplicitAny]
    return result


@pytest.mark.parametrize(
    "python_version",
    [
        pytest.param(None, id="running Python"),
        pytest.param("3.8", id="oldest supported Python"),
    ],
)
def test_owners(tmp_path: Path, python_version: str | None) -> None:
    """Every import path is credited to the distributions Python finds it in."""

    # arrange

    root = tmp_path / "with space"
    root.mkdir()
    venv_manager = VenvManager(root)
    venv_path, site_packages_path = venv_manager.create_venv(python_version)
    # no ABI tag: importable by every Python version
    extension_suffix = EXTENSION_SUFFIXES[-1]
    for dependency_name, files in {
        "foo": ["foo/__init__.py", "json/__init__.py"],
        "google-cloud-bigquery": ["google/cloud/bigquery/__init__.py"],
        "google-cloud-storage": ["google/cloud/storage/__init__.py"],
        "legacy-a": ["legacy/__init__.py", "legacy/a.py"],
        "lru-dict": [f"lru{extension_suffix}"],
        "opentelemetry-api": ["opentelemetry/propagators/textmap.py"],
        "opentelemetry-b3": ["opentelemetry/propagators/b3/__init__.py"],
        "pywin32": [
            "pywin32.pth",
            "win32/lib/pywintypes.py",
            f"win32/win32api{extension_suffix}",
        ],
        "six": ["six.py"],
    }.items():
        _ = venv_manager.create_record(
            site_packages_path, dependency_name, [f"{file},," for file in files]
        )
    _ = (site_packages_path / "pywin32.pth").write_text(
        "\n".join(["win32", str(Path("win32", "lib"))])
    )
    _ = (site_packages_path / "foo" / "__init__.py").write_text("raise SystemExit(1)")
    _ = venv_manager.create_editable(site_packages_path, "dotty-dict", "dotty_dict")
    project_path = venv_manager.create_editable(
        site_packages_path, "legacy-b", "legacy"
    )
    (project_path / "src" / "legacy" / "b.py").touch()
    # the project around the venv, installed as editable
    _ = venv_manager.create_editable(site_packages_path, "app", "app")
    _ = (site_packages_path / "app-1.2.3.dist-info" / "direct_url.json").write_text(
        json.dumps({"dir_info": {"editable": True}, "url": root.as_uri()})
    )
    # left behind by an interrupted uninstall
    (site_packages_path / "gone-1.0.dist-info").mkdir()
    nameless_path = site_packages_path / "nameless-1.0.dist-info"
    nameless_path.mkdir()
    _ = (nameless_path / "METADATA").write_text("Metadata-Version: 2.1\n")

    want = {
        "app": ["app"],
        "dotty_dict.Dotty": ["dotty-dict"],
        "foo": ["foo"],
        "google.cloud": ["google-cloud-bigquery", "google-cloud-storage"],
        "google.cloud.pubsub": [],
        "google.cloud.storage.Client": ["google-cloud-storage"],
        "json": [],
        "legacy.a": ["legacy-a"],
        "legacy.b": ["legacy-a", "legacy-b"],
        "lru.LRU": ["lru-dict"],
        "missing": [],
        "opentelemetry.propagators.textmap": ["opentelemetry-api"],
        "os.path": [],
        "pywintypes": ["pywin32"],
        "six.moves.urllib": ["six"],
        "win32api": ["pywin32"],
    }

    # act

    got = run_probe(venv_path, list(want))

    # assert

    assert (got["owners"], got["distributions"]) == (
        want,
        [
            "app",
            "dotty-dict",
            "foo",
            "google-cloud-bigquery",
            "google-cloud-storage",
            "legacy-a",
            "legacy-b",
            "lru-dict",
            "opentelemetry-api",
            "opentelemetry-b3",
            "pywin32",
            "six",
        ],
    )


def test_environment(venv_manager: VenvManager) -> None:
    """The marker environment equals what packaging sees in the same Python."""

    # arrange
    venv_path, _ = venv_manager.create_venv()

    # act
    got = run_probe(venv_path, [])

    # assert
    assert got == {
        "distributions": [],
        "environment": dict(default_environment()),
        "owners": {},
    }
