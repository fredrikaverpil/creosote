import json
import os
import re
import shutil
import subprocess
import sys
import sysconfig
from collections.abc import Generator
from pathlib import Path

import pytest

UV = os.environ.get("UV") or "uv"


class VenvManager:
    def __init__(self, temporary_path: Path) -> None:
        self.temporary_path: Path = temporary_path

    def create_venv(self, python_version: str | None = None) -> tuple[Path, Path]:
        """Create a virtual environment, by default with the running Python."""
        venv_path = self.temporary_path / "venv"
        _ = subprocess.run(  # noqa: S603
            [
                UV,
                "--no-config",
                "venv",
                "--quiet",
                "--python",
                python_version or sys.executable,
                str(venv_path),
            ],
            check=True,
        )
        path_vars = {"base": str(venv_path)}
        if python_version:
            path_vars["py_version_short"] = python_version
        site_packages_path = Path(sysconfig.get_path("purelib", "venv", vars=path_vars))
        return venv_path, site_packages_path

    def create_deps_file(
        self,
        relative_filepath: str,
        contents: list[str],
    ) -> Path:
        """Create a file which defines the dependencies.

        For example, this could be a pyproject.toml file, a Pipfile, or
        a requirements.txt file.
        """
        pyproject_path = self.temporary_path / relative_filepath
        _ = pyproject_path.write_text("\n".join(contents))
        return pyproject_path

    def create_dist_info(
        self, site_packages_path: Path, dependency_name: str, version: str
    ) -> Path:
        """Create the dist-info folder of a dependency, with its METADATA."""
        folder_name = re.sub(r"[-_.]+", "_", dependency_name)
        dist_info_path = site_packages_path / f"{folder_name}-{version}.dist-info"
        dist_info_path.mkdir(exist_ok=True)
        _ = (dist_info_path / "METADATA").write_text(
            f"Metadata-Version: 2.1\nName: {dependency_name}\nVersion: {version}\n"
        )
        return dist_info_path

    def create_record(
        self,
        site_packages_path: Path,
        dependency_name: str,
        contents: list[str],
        version: str = "1.2.3",  # Add version parameter
    ) -> Path:
        """Install a dependency: its METADATA, RECORD and the files RECORD lists."""
        dist_info_path = self.create_dist_info(
            site_packages_path, dependency_name, version
        )
        for line in contents:
            filepath = site_packages_path / line.split(",")[0]
            if not filepath.parent.name.endswith(".dist-info"):
                filepath.parent.mkdir(parents=True, exist_ok=True)
                filepath.touch()
        record_path = dist_info_path / "RECORD"
        _ = record_path.write_text("\n".join(contents))
        return record_path

    def create_editable(
        self,
        site_packages_path: Path,
        dependency_name: str,
        import_name: str,
        version: str = "1.2.3",
    ) -> Path:
        """Install a dependency as setuptools does for an editable src layout."""
        project_path = self.temporary_path / "projects" / dependency_name
        source_path = project_path / "src"
        package_path = source_path / import_name
        package_path.mkdir(parents=True)
        (package_path / "__init__.py").touch()
        pth_filename = f"__editable__.{import_name}-{version}.pth"
        record_path = self.create_record(
            site_packages_path,
            dependency_name,
            contents=[f"{pth_filename},sha256=x,1"],
            version=version,
        )
        _ = (site_packages_path / pth_filename).write_text(str(source_path))
        _ = (record_path.parent / "direct_url.json").write_text(
            json.dumps({"dir_info": {"editable": True}, "url": project_path.as_uri()})
        )
        _ = self.create_top_level_txt(
            site_packages_path, dependency_name, [import_name], version
        )
        return project_path

    def create_top_level_txt(
        self,
        site_packages_path: Path,
        dependency_name: str,
        contents: list[str],
        version: str = "1.2.3",  # Add version parameter
    ) -> Path:
        """Simulate an installed dependency and its top_level.txt file."""
        dist_info_path = self.create_dist_info(
            site_packages_path, dependency_name, version
        )
        top_level_txt_path = dist_info_path / "top_level.txt"
        _ = top_level_txt_path.write_text("\n".join(contents))
        return top_level_txt_path

    def create_source_file(
        self,
        relative_filepath: str,
        contents: list[str],
    ) -> Path:
        """Create a source file with the given contents."""
        filepath = self.temporary_path / relative_filepath
        filepath.parent.mkdir(parents=True, exist_ok=True)
        _ = filepath.write_text("\n".join(contents))
        return filepath


def remove(filepath: Path) -> None:
    if filepath.exists():
        if filepath.is_file():
            filepath.unlink()  # Delete a file
        else:
            shutil.rmtree(filepath)  # Delete a directory


@pytest.fixture()
def venv_manager(tmp_path: Path) -> Generator[VenvManager, None, None]:
    """The virtual environment manager.

    This fixture is used to create virtual environments and manage
    their contents.

    The pytest builtin "tmp_path" fixture is used here to create the
    virtual environment in a temporary directory, which is removed
    after the test is run.
    """
    # setup
    vm = VenvManager(tmp_path)

    # yield
    yield vm

    # cleanup
    remove(tmp_path)
