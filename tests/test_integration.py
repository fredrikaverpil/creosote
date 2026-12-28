"""This file holds all integration tests.


The general idea:
- Invoke the test by runing the CLI and provide arguments.
- Assert on the output.
- Use pytest fixtures to set up...
  - A virtual environment.
  - One or more top_level_txt files.
  - One or more RECORD files.
  - A dependency specification file (e.g. pyproject.toml).
  - Source code with imports.

"""

import json
import os
import sys
from importlib.machinery import EXTENSION_SUFFIXES
from pathlib import Path
from typing import Any

import pytest
from _pytest.capture import CaptureFixture

from creosote import cli
from tests.fixtures.integration import VenvManager

OWN_PYTHON = f"{sys.version_info.major}.{sys.version_info.minor}"


def test_creosote_project_success(
    venv_manager: VenvManager,
    capsys: CaptureFixture[Any],  # pyright: ignore[reportExplicitAny]
) -> None:
    """Test running cresote on its own project, successfully."""

    # arrange

    venv_path, site_packages_path = venv_manager.create_venv()
    for dependency_name, module in [
        ("loguru", "loguru/__init__.py"),
        ("packaging", "packaging/__init__.py"),
        ("pip-requirements-parser", "pip_requirements_parser.py"),
        ("typing-extensions", "typing_extensions.py"),
    ]:
        _ = venv_manager.create_record(
            site_packages_path=site_packages_path,
            dependency_name=dependency_name,
            contents=[f"{module},sha256=x,1"],
        )

    args = [
        "--venv",
        str(venv_path),
        "--path",
        "src",  # use this project's "src" folder
        "--deps-file",
        "pyproject.toml",  # use this project's own pyproject.toml
        "--format",
        "no-color",
    ]

    # act

    exit_code = cli.main(args)
    actual_output = capsys.readouterr().err.splitlines()

    # assert

    expected_found_line = (
        "Found dependencies in pyproject.toml: "
        + "loguru, packaging, "
        + "pip-requirements-parser, typing-extensions"
    )
    assert expected_found_line in actual_output
    assert "No unused dependencies found! ✨" in actual_output
    assert exit_code == 0


@pytest.mark.parametrize(
    argnames=["deps_filename", "toml_section", "deps_file_contents"],
    argvalues=[
        pytest.param(
            *[
                "pyproject.toml",
                "project.dependencies",
                [
                    "[project]",
                    "dependencies = [",
                    '"dotty-dict>=1.3.1,<1.4",',
                    '"loguru>=0.6.0,<0.8",',
                    '"pip-requirements-parser>=32.0.1,<33.1",',
                    '"toml>=0.10.2,<0.11",',
                    "]",
                ],
            ],
            id="PEP-621 project dependencies",
        ),
        pytest.param(
            *[
                "pyproject.toml",
                "project.optional-dependencies",
                [
                    "[project.optional-dependencies]",
                    "my_group = [",
                    '"dotty-dict>=1.3.1,<1.4",',
                    '"loguru>=0.6.0,<0.8",',
                    '"pip-requirements-parser>=32.0.1,<33.1",',
                    '"toml>=0.10.2,<0.11",',
                    "]",
                ],
            ],
            id="PEP-621 optional dependencies",
        ),
        pytest.param(
            *[
                "requirements.txt",
                "",  # NOTE: this is not needed for requirements.txt
                [
                    "dotty-dict>=1.3.1,<1.4",
                    "loguru>=0.6.0,<0.8",
                    "pip-requirements-parser>=32.0.1,<33.1",
                    "toml>=0.10.2,<0.11",
                ],
            ],
            id="PEP-508 requirements.txt",
        ),
        pytest.param(
            *[
                "pyproject.toml",
                "tool.pdm.dev-dependencies",
                [
                    "[tool.pdm.dev-dependencies]",
                    "my_group = [",
                    '"dotty-dict>=1.3.1,<1.4",',
                    '"loguru>=0.6.0,<0.8",',
                    '"pip-requirements-parser>=32.0.1,<33.1",',
                    '"toml>=0.10.2,<0.11",',
                    "]",
                ],
            ],
            id="PDM dev dependencies",
        ),
        pytest.param(
            *[
                "pyproject.toml",
                "tool.poetry.dependencies",
                [
                    "[tool.poetry.dependencies]",
                    'python = ">=3.11, <3.12"',
                    'dotty-dict = "^1.3.1"',
                    'loguru = "^0.6.0"',
                    'pip-requirements-parser = "^32.0.1"',
                    'toml = "^0.10.2"',
                ],
            ],
            id="Poetry",
        ),
        pytest.param(
            *[
                "Pipfile",
                "packages",
                [
                    "[packages]",
                    'dotty-dict = "^1.3.1"',
                    'loguru = "^0.6.0"',
                    'pip-requirements-parser = "^32.0.1"',
                    'toml = "^0.10.2"',
                ],
            ],
            id="Pipenv",
        ),
        pytest.param(
            *[
                "Pipfile",
                "dev-packages",
                [
                    "[dev-packages]",
                    'dotty-dict = "^1.3.1"',
                    'loguru = "^0.6.0"',
                    'pip-requirements-parser = "^32.0.1"',
                    'toml = "^0.10.2"',
                ],
            ],
            id="Pipenv dev packages",
        ),
    ],
)
def test_no_unused_dependencies_found(
    venv_manager: VenvManager,
    capsys: CaptureFixture[Any],  # pyright: ignore[reportExplicitAny]
    deps_filename: str,
    toml_section: str,
    deps_file_contents: list[str],
) -> None:
    """Test simulated setup without any unused dependencies found."""

    # arrange

    venv_path, site_packages_path = venv_manager.create_venv()

    deps_filepath = venv_manager.create_deps_file(
        relative_filepath=deps_filename,
        contents=deps_file_contents,
    )

    installed_dependencies = [
        "dotty-dict",
        "loguru",
        "pip-requirements-parser",
        "toml",
    ]

    for dependency_name in installed_dependencies:
        _ = venv_manager.create_record(
            site_packages_path=site_packages_path,
            dependency_name=dependency_name,
            contents=[f"{dependency_name.replace('-', '_')}/__init__.py,sha256=x,1"],
        )

    source_file = venv_manager.create_source_file(
        relative_filepath="src/foo.py",
        contents=[
            "from dotty_dict import Dotty, dotty",
            "from loguru import logger",
            "from pip_requirements_parser import RequirementsFile",
            "import toml",
        ],
    )

    args = [
        "--venv",
        str(venv_path),
        "--path",
        str(source_file),
        "--deps-file",
        str(deps_filepath),
        "--section",
        toml_section,
        "--format",
        "no-color",
    ]

    if not toml_section:
        # this is the case for requirements.txt
        args.remove("--section")
        args.remove(toml_section)

    # act

    exit_code = cli.main(args)
    actual_output = capsys.readouterr().err.splitlines()

    # assert

    assert actual_output == [
        f"Found dependencies in {deps_filepath}: "
        + "dotty-dict, loguru, pip-requirements-parser, toml",
        "No unused dependencies found! ✨",
    ]
    assert exit_code == 0


@pytest.mark.parametrize(
    argnames=["deps_filename", "toml_section", "deps_file_contents"],
    argvalues=[
        pytest.param(
            *[
                "pyproject.toml",
                "project.dependencies",
                [
                    "[project]",
                    "dependencies = [",
                    '"dotty-dict>=1.3.1,<1.4",',
                    '"loguru>=0.6.0,<0.8",',
                    '"pip-requirements-parser>=32.0.1,<33.1",',
                    '"toml>=0.10.2,<0.11",',
                    '"yolo",',  # NOTE: this is the unused dependency
                    "]",
                ],
            ],
            id="PEP-621 project dependencies",
        ),
        pytest.param(
            *[
                "pyproject.toml",
                "project.optional-dependencies",
                [
                    "[project.optional-dependencies]",
                    "my_group = [",
                    '"dotty-dict>=1.3.1,<1.4",',
                    '"loguru>=0.6.0,<0.8",',
                    '"pip-requirements-parser>=32.0.1,<33.1",',
                    '"toml>=0.10.2,<0.11",',
                    '"yolo",',  # NOTE: this is the unused dependency
                    "]",
                ],
            ],
            id="PEP-621 optional dependencies",
        ),
        pytest.param(
            *[
                "requirements.txt",
                "",  # NOTE: this is not needed for requirements.txt
                [
                    "dotty-dict>=1.3.1,<1.4",
                    "loguru>=0.6.0,<0.8",
                    "pip-requirements-parser>=32.0.1,<33.1",
                    "toml>=0.10.2,<0.11",
                    "yolo",  # NOTE: this is the unused dependency
                ],
            ],
            id="PEP-508 requirements.txt",
        ),
        pytest.param(
            *[
                "pyproject.toml",
                "tool.pdm.dev-dependencies",
                [
                    "[tool.pdm.dev-dependencies]",
                    "my_group = [",
                    '"dotty-dict>=1.3.1,<1.4",',
                    '"loguru>=0.6.0,<0.8",',
                    '"pip-requirements-parser>=32.0.1,<33.1",',
                    '"toml>=0.10.2,<0.11",',
                    '"yolo",',  # NOTE: this is the unused dependency
                    "]",
                ],
            ],
            id="PDM dev dependencies",
        ),
        pytest.param(
            *[
                "pyproject.toml",
                "tool.poetry.dependencies",
                [
                    "[tool.poetry.dependencies]",
                    'python = ">=3.11, <3.12"',
                    'dotty-dict = "^1.3.1"',
                    'loguru = "^0.6.0"',
                    'pip-requirements-parser = "^32.0.1"',
                    'toml = "^0.10.2"',
                    'yolo = "^9.9.9"',  # NOTE: this is the unused dependency
                ],
            ],
            id="Poetry",
        ),
        pytest.param(
            *[
                "pyproject.toml",
                "tool.poetry.dependencies",
                [
                    "[tool.poetry.dependencies]",
                    'python = ">=3.11, <3.12"',
                    'dotty-dict = "^1.3.1"',
                    'loguru = "^0.6.0"',
                    'pip-requirements-parser = "^32.0.1"',
                    'toml = "^0.10.2"',
                    "yolo = [",  # NOTE: this is the unused dependency
                    '    { markers = "extra != \'cuda\'", source = "pytorch-cpu"},',
                    '    { markers = "extra == \'cuda", source = "pytorch-cuda"},',
                    "]",
                ],
            ],
            id="Poetry with list",
        ),
        pytest.param(
            *[
                "pyproject.toml",
                "tool.poetry.dependencies",
                [
                    "[tool.poetry.dependencies]",
                    'python = ">=3.11, <3.12"',
                    'dotty-dict = "^1.3.1"',
                    'loguru = "^0.6.0"',
                    'pip-requirements-parser = "^32.0.1"',
                    'toml = "^0.10.2"',
                    'yolo = { source = "private-source" }',  # NOTE: unused dep here
                ],
            ],
            id="Poetry with dict",
        ),
        pytest.param(
            *[
                "Pipfile",
                "packages",
                [
                    "[packages]",
                    'dotty-dict = "^1.3.1"',
                    'loguru = "^0.6.0"',
                    'pip-requirements-parser = "^32.0.1"',
                    'toml = "^0.10.2"',
                    'yolo = "^9.9.9"',  # NOTE: this is the unused dependency
                ],
            ],
            id="Pipenv",
        ),
        pytest.param(
            *[
                "Pipfile",
                "dev-packages",
                [
                    "[dev-packages]",
                    'dotty-dict = "^1.3.1"',
                    'loguru = "^0.6.0"',
                    'pip-requirements-parser = "^32.0.1"',
                    'toml = "^0.10.2"',
                    'yolo = "^9.9.9"',  # NOTE: this is the unused dependency
                ],
            ],
            id="Pipenv dev packages",
        ),
    ],
)
@pytest.mark.parametrize(["exclude_unused_dep"], [[False], [True]])
@pytest.mark.parametrize(["unused_dep_is_installed"], [[False], [True]])
def test_one_unused_dependency_found(  # noqa: PLR0913
    venv_manager: VenvManager,
    capsys: CaptureFixture[Any],  # pyright: ignore[reportExplicitAny]
    deps_filename: str,
    toml_section: str,
    deps_file_contents: list[str],
    exclude_unused_dep: bool,
    unused_dep_is_installed: bool,
) -> None:
    """Test showcasing one unused dependency being found.

    When the 'yolo' dependency is found to be unused, this test covers:
      - when the 'yolo' dependency is installed vs not installed.
      - when the 'yolo' dependency is excluded vs not excluded.
    """

    # arrange

    venv_path, site_packages_path = venv_manager.create_venv()

    deps_filepath = venv_manager.create_deps_file(
        relative_filepath=deps_filename,
        contents=deps_file_contents,
    )

    installed_dependencies = [
        "dotty-dict",
        "loguru",
        "pip-requirements-parser",
        "toml",
    ]

    if unused_dep_is_installed:
        # having the unused dependency installed should trigger a warning
        installed_dependencies.append("yolo")

    for dependency_name in installed_dependencies:
        _ = venv_manager.create_record(
            site_packages_path=site_packages_path,
            dependency_name=dependency_name,
            contents=[f"{dependency_name.replace('-', '_')}/__init__.py,sha256=x,1"],
        )

    source_file = venv_manager.create_source_file(
        relative_filepath="src/foo.py",
        contents=[
            "from dotty_dict import Dotty, dotty",
            "from loguru import logger",
            "from pip_requirements_parser import RequirementsFile",
            "import toml",
            # NOTE: there is no yolo import, hence it is unused
        ],
    )

    args = [
        "--venv",
        str(venv_path),
        "--path",
        str(source_file),
        "--deps-file",
        str(deps_filepath),
        "--section",
        toml_section,
        "--format",
        "no-color",
    ]

    if not toml_section:
        # this is the case for requirements.txt
        args.remove("--section")
        args.remove(toml_section)

    if exclude_unused_dep:
        args.extend(["--exclude-dep", "yolo"])

    # act

    exit_code = cli.main(args)
    actual_output = capsys.readouterr().err.splitlines()

    # assert

    # every declaration of yolo has a marker: skipped when not installed
    yolo_is_skipped = not unused_dep_is_installed and "markers" in "".join(
        deps_file_contents
    )
    assert (
        "Skipping yolo: declared with a marker, not installed" in actual_output
    ) == yolo_is_skipped

    if (exclude_unused_dep and unused_dep_is_installed) or yolo_is_skipped:
        assert "No unused dependencies found! ✨" in actual_output
        assert exit_code == 0
    elif exclude_unused_dep and not unused_dep_is_installed:
        assert (
            "Excluded dependencies not found in virtual environment "
            + f"'{venv_path}': yolo"
        ) in actual_output
        assert "No unused dependencies found! ✨" in actual_output
        assert exit_code == 0
    elif not exclude_unused_dep:
        assert "Unused dependencies found: yolo" in actual_output
        assert exit_code == 1
    else:
        raise NotImplementedError("Case not implemented.")


def test_repeated_arguments_are_accepted(
    venv_manager: VenvManager,
    capsys: CaptureFixture[Any],  # pyright: ignore[reportExplicitAny]
) -> None:
    """The same argument is passed multiple times, when supported."""

    # arrange

    venv_path, site_packages_path = venv_manager.create_venv()

    deps_filepath = venv_manager.create_deps_file(
        relative_filepath="pyproject.toml",
        contents=[
            "[project]",
            "dependencies = [",
            '"dotty-dict>=1.3.1,<1.4",',
            '"loguru>=0.6.0,<0.8",',
            "]",
            "",
            "[project.optional-dependencies]",
            "my_group = [",
            '"pip-requirements-parser>=32.0.1,<33.1",',
            '"toml>=0.10.2,<0.11",',
            "]",
            "lets_ignore = [",
            '"ignore_me",',
            '"ignore_me_too",',
            "]",
        ],
    )

    toml_sections = ["project.dependencies", "project.optional-dependencies"]

    deps_and_imports_map = {
        "dotty-dict": "from dotty_dict import Dotty, dotty",
        "loguru": "from loguru import logger",
        "pip-requirements-parser": "from pip_requirements_parser import RequirementsFile",  # noqa: E501
        "toml": "import toml",
    }

    exclude_deps = ["ignore_me", "ignore_me_too"]

    installed_dependencies = deps_and_imports_map.keys()
    imports = deps_and_imports_map.values()

    for dependency_name in installed_dependencies:
        _ = venv_manager.create_record(
            site_packages_path=site_packages_path,
            dependency_name=dependency_name,
            contents=[f"{dependency_name.replace('-', '_')}/__init__.py,sha256=x,1"],
        )

    source_files: list[Path] = []
    for idx, import_ in enumerate(imports):
        source_files.append(
            venv_manager.create_source_file(
                relative_filepath=f"src/file{idx}.py",
                contents=[import_],
            )
        )

    args = [
        "--venv",
        str(venv_path),
        "--venv",
        str(venv_path),  # not really testing this properly...
        "--deps-file",
        str(deps_filepath),
        "--format",
        "no-color",
    ]

    for toml_section in toml_sections:
        args.extend(["--section", toml_section])

    for source_file in source_files:
        args.extend(["--path", str(source_file)])

    for exlude_dep in exclude_deps:
        args.extend(["--exclude-dep", exlude_dep])

    num_paths = len([arg for arg in args if arg == "--path"])
    number_of_paths = 4

    # act

    exit_code = cli.main(args)
    actual_output = capsys.readouterr().err.splitlines()

    # assert

    assert num_paths == len(source_files) == number_of_paths
    assert "No unused dependencies found! ✨" in actual_output
    assert exit_code == 0


def test_ruamel(
    venv_manager: VenvManager,
    capsys: CaptureFixture[Any],  # pyright: ignore[reportExplicitAny]
) -> None:
    """Asserts that ruamel.yaml is supported."""

    # arrange

    venv_path, site_packages_path = venv_manager.create_venv()

    deps_filepath = venv_manager.create_deps_file(
        relative_filepath="pyproject.toml",
        contents=[
            "[project]",
            "dependencies = [",
            '"ruamel.yaml",',
            "]",
        ],
    )

    toml_sections = ["project.dependencies"]

    deps_and_imports_map = {
        "ruamel.yaml": "from ruamel.yaml import YAML",
    }

    installed_dependencies = deps_and_imports_map.keys()
    imports = deps_and_imports_map.values()

    if sys.platform == "win32":
        contents = [
            "ruamel.yaml-0.18.6.dist-info/INSTALLER,sha256=zuuue4knoyJ-UwPPXg8fezS7VCrXJQrAP7zeNuwvFQg,4",
            "ruamel\\yaml\\__init__.py,sha256=2t1h--HjEw1ll5f5Y90KY7zXf4_4V1z5mSIEgoDZ1-o,1920",
            "ruamel\\yaml\\__pycache__\\__init__.cpython-38.pyc,,",
            "ruamel\\yaml\\anchor.py,sha256=tuPKumHX6SstzrNylamMffqJvOwnPspP3_z2Nbaezj0,481",
        ]
    else:
        contents = [
            "ruamel.yaml-0.18.6.dist-info/INSTALLER,sha256=zuuue4knoyJ-UwPPXg8fezS7VCrXJQrAP7zeNuwvFQg,4",
            "ruamel/yaml/__init__.py,sha256=2t1h--HjEw1ll5f5Y90KY7zXf4_4V1z5mSIEgoDZ1-o,1920",
            "ruamel/yaml/__pycache__/__init__.cpython-38.pyc,,",
            "ruamel/yaml/anchor.py,sha256=tuPKumHX6SstzrNylamMffqJvOwnPspP3_z2Nbaezj0,481",
        ]

    for dependency_name in installed_dependencies:
        _ = venv_manager.create_record(
            site_packages_path=site_packages_path,
            dependency_name=dependency_name,
            contents=contents,
        )

    source_files: list[Path] = []
    for idx, import_ in enumerate(imports):
        source_files.append(
            venv_manager.create_source_file(
                relative_filepath=f"src/file{idx}.py",
                contents=[import_],
            )
        )

    args = [
        "--venv",
        str(venv_path),
        "--deps-file",
        str(deps_filepath),
        "--format",
        "no-color",
    ]

    for toml_section in toml_sections:
        args.extend(["--section", toml_section])

    for source_file in source_files:
        args.extend(["--path", str(source_file)])

    # act

    exit_code = cli.main(args)
    actual_output = capsys.readouterr().err.splitlines()

    # assert

    assert "No unused dependencies found! ✨" in actual_output
    assert exit_code == 0


def test_dependency_with_prerelease_version_found(
    venv_manager: VenvManager,
    capsys: CaptureFixture[Any],  # pyright: ignore[reportExplicitAny]
) -> None:
    """Tests that a dependency with a pre-release version is correctly found."""

    # arrange
    dependency_name = "google-cloud-storage"
    version = "3.0.0rc1"
    # Simulate common import pattern for google cloud libraries
    import_name_parts = ["google", "cloud", "storage"]
    import_name = ".".join(import_name_parts)

    venv_path, site_packages_path = venv_manager.create_venv()

    deps_filepath = venv_manager.create_deps_file(
        relative_filepath="pyproject.toml",
        contents=[
            "[project]",
            "dependencies = [",
            # Define the dependency in the project file
            f'"{dependency_name}>=3.0.0rc0",',
            "]",
        ],
    )

    # Create the dist-info with the specific pre-release version
    _ = venv_manager.create_record(
        site_packages_path=site_packages_path,
        dependency_name=dependency_name,
        contents=[f"{'/'.join(import_name_parts)}/__init__.py,sha256=x,1"],
        version=version,  # Pass the specific version
    )

    source_file = venv_manager.create_source_file(
        relative_filepath="src/main.py",
        contents=[
            f"import {import_name}",  # Import the library
            f"print({import_name})",  # Use the import to avoid unused warnings
        ],
    )

    args = [
        "--venv",
        str(venv_path),
        "--path",
        str(source_file),
        "--deps-file",
        str(deps_filepath),
        "--section",
        "project.dependencies",
        "--format",
        "no-color",
    ]

    # act
    exit_code = cli.main(args)
    actual_output = capsys.readouterr().err.splitlines()

    # assert
    assert actual_output == [
        f"Found dependencies in {deps_filepath}: {dependency_name}",
        "No unused dependencies found! ✨",
    ]
    assert exit_code == 0


@pytest.mark.parametrize(
    ["with_top_level_txt"],
    [
        pytest.param(True, id="with top_level.txt"),
        pytest.param(False, id="RECORD only"),
    ],
)
def test_namespace_packages_sharing_a_namespace(
    venv_manager: VenvManager,
    capsys: CaptureFixture[Any],  # pyright: ignore[reportExplicitAny]
    with_top_level_txt: bool,
) -> None:
    """Tests that PEP 420 namespace portions are attributed to the right dep."""

    # arrange
    venv_path, site_packages_path = venv_manager.create_venv()
    for dependency_name, package in [
        ("google-cloud-storage", "storage"),
        ("google-cloud-bigquery", "bigquery"),
    ]:
        if with_top_level_txt:
            _ = venv_manager.create_top_level_txt(
                site_packages_path=site_packages_path,
                dependency_name=dependency_name,
                contents=["google"],
            )
        _ = venv_manager.create_record(
            site_packages_path=site_packages_path,
            dependency_name=dependency_name,
            contents=[
                f"google/cloud/{package}/__init__.py,sha256=x,1",
                f"google/cloud/{package}/client.py,sha256=x,1",
            ],
        )
    deps_filepath = venv_manager.create_deps_file(
        relative_filepath="pyproject.toml",
        contents=[
            "[project]",
            "dependencies = [",
            '"google-cloud-storage",',
            '"google-cloud-bigquery",',
            "]",
        ],
    )
    source_file = venv_manager.create_source_file(
        relative_filepath="src/main.py",
        contents=["from google.cloud import storage"],
    )
    args = [
        "--venv",
        str(venv_path),
        "--path",
        str(source_file),
        "--deps-file",
        str(deps_filepath),
        "--section",
        "project.dependencies",
        "--format",
        "no-color",
    ]

    # act
    exit_code = cli.main(args)
    actual_output = capsys.readouterr().err.splitlines()

    # assert
    assert actual_output == [
        f"Found dependencies in {deps_filepath}: "
        + "google-cloud-bigquery, google-cloud-storage",
        "Oh no, bloated venv! 🤢 🪣",
        "Unused dependencies found: google-cloud-bigquery",
    ]
    assert exit_code == 1


def test_top_level_module_named_unlike_dependency(
    venv_manager: VenvManager,
    capsys: CaptureFixture[Any],  # pyright: ignore[reportExplicitAny]
) -> None:
    """Tests that a top-level module in RECORD is used as import name."""

    # arrange
    venv_path, site_packages_path = venv_manager.create_venv()
    _ = venv_manager.create_record(
        site_packages_path=site_packages_path,
        dependency_name="lru_dict",
        contents=[
            f"lru{EXTENSION_SUFFIXES[0]},sha256=x,1",
            "lru_dict-1.2.3.dist-info/RECORD,,",
        ],
    )
    deps_filepath = venv_manager.create_deps_file(
        relative_filepath="pyproject.toml",
        contents=[
            "[project]",
            'dependencies = ["lru-dict"]',
        ],
    )
    source_file = venv_manager.create_source_file(
        relative_filepath="src/main.py",
        contents=["from lru import LRU"],
    )
    args = [
        "--venv",
        str(venv_path),
        "--path",
        str(source_file),
        "--deps-file",
        str(deps_filepath),
        "--section",
        "project.dependencies",
        "--format",
        "no-color",
    ]

    # act
    exit_code = cli.main(args)
    actual_output = capsys.readouterr().err.splitlines()

    # assert
    assert actual_output == [
        f"Found dependencies in {deps_filepath}: lru-dict",
        "No unused dependencies found! ✨",
    ]
    assert exit_code == 0


@pytest.mark.parametrize(
    "source",
    [
        pytest.param("import win32api", id="module in win32"),
        pytest.param("import pywintypes", id="module in win32/lib"),
    ],
)
def test_modules_in_pth_dirs(
    venv_manager: VenvManager,
    capsys: CaptureFixture[Any],  # pyright: ignore[reportExplicitAny]
    source: str,
) -> None:
    """Tests that modules in dirs a .pth file adds to sys.path are found."""

    # arrange
    venv_path, site_packages_path = venv_manager.create_venv()
    _ = venv_manager.create_record(
        site_packages_path=site_packages_path,
        dependency_name="pywin32",
        contents=[
            "pywin32.pth,sha256=x,1",
            "pywin32-1.2.3.dist-info/RECORD,,",
            "win32/lib/pywintypes.py,sha256=x,1",
            "win32/lib/pywin32_bootstrap.py,sha256=x,1",
            f"win32/win32api{EXTENSION_SUFFIXES[0]},sha256=x,1",
        ],
    )
    _ = (site_packages_path / "pywin32.pth").write_text(
        "\n".join(
            ["# comment", "win32", f"win32{os.sep}lib", "import pywin32_bootstrap"]
        )
    )
    deps_filepath = venv_manager.create_deps_file(
        relative_filepath="pyproject.toml",
        contents=[
            "[project]",
            'dependencies = ["pywin32"]',
        ],
    )
    source_file = venv_manager.create_source_file(
        relative_filepath="src/main.py",
        contents=[source],
    )
    args = [
        "--venv",
        str(venv_path),
        "--path",
        str(source_file),
        "--deps-file",
        str(deps_filepath),
        "--section",
        "project.dependencies",
        "--format",
        "no-color",
    ]

    # act
    exit_code = cli.main(args)
    actual_output = capsys.readouterr().err.splitlines()

    # assert
    assert actual_output == [
        f"Found dependencies in {deps_filepath}: pywin32",
        "No unused dependencies found! ✨",
    ]
    assert exit_code == 0


@pytest.mark.parametrize(
    (
        "local_files",
        "source",
        "dependency_name",
        "record",
        "expected_tail",
        "expected_exit_code",
    ),
    [
        pytest.param(
            ["tests/__init__.py", "tests/conftest.py"],
            ("tests/test_app.py", "from tests.conftest import fixture"),
            "e3nn-jax",
            ["e3nn_jax/__init__.py,sha256=x,1", "tests/conftest.py,sha256=x,1"],
            ["Oh no, bloated venv! 🤢 🪣", "Unused dependencies found: e3nn-jax"],
            1,
            id="local package",
        ),
        pytest.param(
            ["yaml.py"],
            ("app.py", "import yaml"),
            "pyyaml",
            ["yaml/__init__.py,sha256=x,1"],
            ["Oh no, bloated venv! 🤢 🪣", "Unused dependencies found: pyyaml"],
            1,
            id="local module",
        ),
        pytest.param(
            ["google/genai/__init__.py"],
            ("google/genai/client.py", "import google.auth"),
            "google-auth",
            ["google/auth/__init__.py,sha256=x,1"],
            ["No unused dependencies found! ✨"],
            0,
            id="local namespace package",
        ),
        pytest.param(
            ["celery/app.py"],
            ("worker.py", "from celery import app"),
            "celery",
            ["celery/__init__.py,sha256=x,1", "celery/app.py,sha256=x,1"],
            ["No unused dependencies found! ✨"],
            0,
            id="local directory without __init__.py",
        ),
        pytest.param(
            ["src/yaml/__init__.py"],
            ("src/app.py", "import yaml"),
            "pyyaml",
            ["yaml/__init__.py,sha256=x,1"],
            ["No unused dependencies found! ✨"],
            0,
            id="package in src layout",
        ),
    ],
)
def test_local_modules_shadow_dependencies(  # noqa: PLR0913
    venv_manager: VenvManager,
    capsys: CaptureFixture[Any],  # pyright: ignore[reportExplicitAny]
    local_files: list[str],
    source: tuple[str, str],
    dependency_name: str,
    record: list[str],
    expected_tail: list[str],
    expected_exit_code: int,
) -> None:
    """Tests that imports of the project's own modules credit no dependency."""

    # arrange
    venv_path, site_packages_path = venv_manager.create_venv()
    _ = venv_manager.create_record(
        site_packages_path=site_packages_path,
        dependency_name=dependency_name,
        contents=record,
    )
    deps_filepath = venv_manager.create_deps_file(
        relative_filepath="pyproject.toml",
        contents=["[project]", f'dependencies = ["{dependency_name}"]'],
    )
    for local_file in local_files:
        _ = venv_manager.create_source_file(relative_filepath=local_file, contents=[])
    source_file = venv_manager.create_source_file(
        relative_filepath=source[0], contents=[source[1]]
    )
    args = [
        "--venv",
        str(venv_path),
        "--path",
        str(source_file),
        "--deps-file",
        str(deps_filepath),
        "--format",
        "no-color",
    ]

    # act
    exit_code = cli.main(args)
    actual_output = capsys.readouterr().err.splitlines()

    # assert
    assert actual_output == [
        f"Found dependencies in {deps_filepath}: {dependency_name}",
        *expected_tail,
    ]
    assert exit_code == expected_exit_code


@pytest.mark.parametrize(
    (
        "dependency_name",
        "record",
        "top_level",
        "source",
        "expected_tail",
        "expected_exit_code",
    ),
    [
        pytest.param(
            "bc-python-hcl2",
            ["hcl2/__init__.py,sha256=x,1", "test/__init__.py,sha256=x,1"],
            None,
            "from test.support import os_helper",
            ["Oh no, bloated venv! 🤢 🪣", "Unused dependencies found: bc-python-hcl2"],
            1,
            id="stray test package",
        ),
        pytest.param(
            "foo",
            ["foo/__init__.py,sha256=x,1", "json/__init__.py,sha256=x,1"],
            None,
            "import json",
            ["Oh no, bloated venv! 🤢 🪣", "Unused dependencies found: foo"],
            1,
            id="stray stdlib name",
        ),
        pytest.param(
            "foo",
            ["logging/__init__.py,sha256=x,1"],
            None,
            "import logging",
            ["No unused dependencies found! ✨"],
            0,
            id="only stdlib names",
        ),
        pytest.param(
            "foo",
            [],
            ["logging", ""],
            "import logging",
            ["No unused dependencies found! ✨"],
            0,
            id="only stdlib names, blank line in top_level.txt",
        ),
    ],
)
def test_stdlib_names_of_dependencies(  # noqa: PLR0913
    venv_manager: VenvManager,
    capsys: CaptureFixture[Any],  # pyright: ignore[reportExplicitAny]
    dependency_name: str,
    record: list[str],
    top_level: list[str] | None,
    source: str,
    expected_tail: list[str],
    expected_exit_code: int,
) -> None:
    """Tests that a stdlib name next to other import names matches no import."""

    # arrange
    venv_path, site_packages_path = venv_manager.create_venv()
    _ = venv_manager.create_record(
        site_packages_path=site_packages_path,
        dependency_name=dependency_name,
        contents=record,
    )
    if top_level is not None:
        _ = venv_manager.create_top_level_txt(
            site_packages_path=site_packages_path,
            dependency_name=dependency_name,
            contents=top_level,
        )
    deps_filepath = venv_manager.create_deps_file(
        relative_filepath="pyproject.toml",
        contents=["[project]", f'dependencies = ["{dependency_name}"]'],
    )
    source_file = venv_manager.create_source_file(
        relative_filepath="src/main.py", contents=[source]
    )
    args = [
        "--venv",
        str(venv_path),
        "--path",
        str(source_file),
        "--deps-file",
        str(deps_filepath),
        "--format",
        "no-color",
    ]

    # act
    exit_code = cli.main(args)
    actual_output = capsys.readouterr().err.splitlines()

    # assert
    assert actual_output == [
        f"Found dependencies in {deps_filepath}: {dependency_name}",
        *expected_tail,
    ]
    assert exit_code == expected_exit_code


@pytest.mark.parametrize("use_django_settings_arg", [True, False])
def test_django_feature_finds_no_unused_deps(
    venv_manager: VenvManager,
    capsys: CaptureFixture[Any],  # pyright: ignore[reportExplicitAny]
    use_django_settings_arg: bool,
) -> None:
    """Test that dependencies in INSTALLED_APPS are not marked as unused."""

    # arrange
    venv_path, site_packages_path = venv_manager.create_venv()

    deps_filepath = venv_manager.create_deps_file(
        relative_filepath="pyproject.toml",
        contents=[
            "[project]",
            "dependencies = [",
            '"django-debug-toolbar",',
            '"loguru",',
            "]",
        ],
    )

    settings_filepath = venv_manager.create_source_file(
        relative_filepath="myproject/settings.py",
        contents=[
            "INSTALLED_APPS = [",
            '    "debug_toolbar",',
            "]",
        ],
    )

    source_file = venv_manager.create_source_file(
        relative_filepath="src/main.py",
        contents=[
            "import loguru",
            # Note: no direct import of debug_toolbar
        ],
    )

    # Simulate installed packages
    _ = venv_manager.create_record(
        site_packages_path=site_packages_path,
        dependency_name="django-debug-toolbar",
        contents=["debug_toolbar/__init__.py,sha256=x,1"],
    )
    _ = venv_manager.create_record(
        site_packages_path=site_packages_path,
        dependency_name="loguru",
        contents=["loguru/__init__.py,sha256=x,1"],
    )

    args = [
        "--venv",
        str(venv_path),
        "--path",
        str(source_file),
        "--deps-file",
        str(deps_filepath),
        "--section",
        "project.dependencies",
        "--format",
        "no-color",
    ]

    if use_django_settings_arg:
        args.extend(["--django-settings", str(settings_filepath)])

    # act
    exit_code = cli.main(args)
    actual_output = capsys.readouterr().err.splitlines()

    # assert
    if use_django_settings_arg:
        assert "No unused dependencies found! ✨" in actual_output
        assert exit_code == 0
    else:
        assert "Unused dependencies found: django-debug-toolbar" in actual_output
        assert exit_code == 1


def test_django_settings_syntax_error(
    venv_manager: VenvManager,
    capsys: CaptureFixture[Any],  # pyright: ignore[reportExplicitAny]
) -> None:
    """Test a Django settings file that cannot be parsed."""

    # arrange
    venv_path, _ = venv_manager.create_venv()
    deps_filepath = venv_manager.create_deps_file(
        relative_filepath="pyproject.toml",
        contents=["[project]", "dependencies = []"],
    )
    settings_filepath = venv_manager.create_source_file(
        relative_filepath="myproject/settings.py",
        contents=["INSTALLED_APPS = ["],
    )
    source_file = venv_manager.create_source_file(
        relative_filepath="src/main.py",
        contents=["import loguru"],
    )
    args = [
        "--venv",
        str(venv_path),
        "--path",
        str(source_file),
        "--deps-file",
        str(deps_filepath),
        "--django-settings",
        str(settings_filepath),
        "--format",
        "no-color",
    ]

    # act
    exit_code = cli.main(args)
    actual_output = capsys.readouterr().err.splitlines()

    # assert
    assert (exit_code, actual_output) == (
        0,
        [
            f"Syntax error, cannot AST-parse {settings_filepath}: "
            + "'[' was never closed (settings.py, line 1)",
            "No dependencies found in section project.dependencies",
            f"Found dependencies in {deps_filepath}: ",
            "No unused dependencies found! ✨",
        ],
    )


@pytest.mark.parametrize(
    argnames=["dep_in_spec", "has_import", "dep_installed", "want_warning"],
    argvalues=[
        pytest.param(
            True,
            True,
            True,
            "Redundant exclusion 'yolo': import detected in source code",
            id="excluded dep has import detected — would have been found as used",
        ),
        pytest.param(
            False,
            False,
            True,
            "Redundant exclusion 'yolo': not found in {deps_filepath} "
            + "(transitive dependency or typo)",
            id="excluded dep is not in the dep spec — transitive dependency",
        ),
        pytest.param(
            False,
            False,
            False,
            "Redundant exclusion 'yolo': not found in {deps_filepath} "
            + "(transitive dependency or typo)",
            id="excluded dep is not in the dep spec and not installed",
        ),
        pytest.param(
            True,
            False,
            True,
            None,
            id="excluded dep is in the dep spec and unused — not redundant",
        ),
    ],
)
@pytest.mark.parametrize("suppress_warnings", [True, False])
@pytest.mark.parametrize(["use_feature"], [[True], [False]])
def test_fail_redundant_excludes(  # noqa: PLR0913
    venv_manager: VenvManager,
    capsys: CaptureFixture[Any],  # pyright: ignore[reportExplicitAny]
    dep_in_spec: bool,
    has_import: bool,
    dep_installed: bool,
    want_warning: str | None,
    use_feature: bool,
    suppress_warnings: bool,
) -> None:
    """Test the fail-redundant-excludes feature.

    Covers two cases of a redundant exclusion:
      - the excluded dep has an import in source, so it would have been
        found as used regardless.
      - the excluded dep is not in the dependency spec at all (e.g. a
        transitive dep), so excluding it is pointless.

    In both cases a warning is emitted by default.  Exit code is 1 only when the
    feature flag is enabled. Excluding an unused dep in the spec is not
    redundant: no warning, exit code 0.
    """

    # arrange

    venv_path, site_packages_path = venv_manager.create_venv()

    spec_deps = ['"loguru>=0.6.0,<0.8"']
    if dep_in_spec:
        spec_deps.append('"yolo>=1.0"')

    deps_filepath = venv_manager.create_deps_file(
        relative_filepath="pyproject.toml",
        contents=[
            "[project]",
            "dependencies = [",
            *[f"  {d}," for d in spec_deps],
            "]",
        ],
    )

    installed_dependencies = ["loguru"]
    if dep_installed:
        installed_dependencies.append("yolo")
    for dependency_name in installed_dependencies:
        _ = venv_manager.create_record(
            site_packages_path=site_packages_path,
            dependency_name=dependency_name,
            contents=[
                f"{dependency_name}/__init__.py,sha256=4skFj_sdo33SWqTefV1JBAvZiT4MY_pB5yaRL5DMNVs,240"
            ],
        )

    source_contents = ["import loguru"]
    if has_import:
        source_contents.append("import yolo")

    source_file = venv_manager.create_source_file(
        relative_filepath="src/foo.py",
        contents=source_contents,
    )

    args = [
        "--venv",
        str(venv_path),
        "--path",
        str(source_file),
        "--deps-file",
        str(deps_filepath),
        "--section",
        "project.dependencies",
        "--exclude-dep",
        "yolo",
        "--format",
        "no-color",
    ]

    if suppress_warnings:
        args.append("--suppress-exclude-warnings")
    if use_feature:
        args.extend(["--use-feature", "fail-redundant-excludes"])

    # act

    exit_code = cli.main(args)
    actual_output = capsys.readouterr().err.splitlines()

    # assert

    assert actual_output == [
        *(["Feature(s) enabled: fail-redundant-excludes"] if use_feature else []),
        f"Found dependencies in {deps_filepath}: loguru",
        *(
            []
            if dep_installed or suppress_warnings
            else [
                "Excluded dependencies not found in virtual environment "
                + f"'{venv_path}': yolo"
            ]
        ),
        *(
            [want_warning.format(deps_filepath=deps_filepath)]
            if want_warning and (not suppress_warnings or use_feature)
            else []
        ),
        "No unused dependencies found! ✨",
        *(
            ["Failing due to fail-redundant-excludes: redundant exclusions found"]
            if use_feature and want_warning
            else []
        ),
    ]
    assert exit_code == (1 if use_feature and want_warning else 0)


def test_suppressed_exclude_warnings_shown_with_verbose(
    venv_manager: VenvManager,
    capsys: CaptureFixture[Any],  # pyright: ignore[reportExplicitAny]
) -> None:
    """Suppressed exclusion warnings are logged at debug level."""

    # arrange

    venv_path, site_packages_path = venv_manager.create_venv()

    deps_filepath = venv_manager.create_deps_file(
        relative_filepath="pyproject.toml",
        contents=[
            "[project]",
            "dependencies = [",
            '  "loguru>=0.6.0,<0.8",',
            '  "yolo>=1.0",',
            "]",
        ],
    )

    _ = venv_manager.create_record(
        site_packages_path=site_packages_path,
        dependency_name="loguru",
        contents=[
            "loguru/__init__.py,sha256=4skFj_sdo33SWqTefV1JBAvZiT4MY_pB5yaRL5DMNVs,240"
        ],
    )

    source_file = venv_manager.create_source_file(
        relative_filepath="src/foo.py",
        contents=["import loguru"],
    )

    args = [
        "--venv",
        str(venv_path),
        "--path",
        str(source_file),
        "--deps-file",
        str(deps_filepath),
        "--exclude-dep",
        "loguru",
        "--exclude-dep",
        "yolo",
        "--format",
        "no-color",
        "--suppress-exclude-warnings",
        "--verbose",
    ]

    # act

    exit_code = cli.main(args)
    actual_output = capsys.readouterr().err.splitlines()

    # assert

    assert (
        f"Excluded dependencies not found in virtual environment '{venv_path}': yolo"
        in actual_output
    )
    assert "Redundant exclusion 'loguru': import detected in source code" in (
        actual_output
    )
    assert exit_code == 0


@pytest.mark.parametrize("suppress_warnings", [True, False])
@pytest.mark.parametrize("use_feature", [True, False])
def test_fail_excluded_and_not_installed(
    venv_manager: VenvManager,
    capsys: CaptureFixture[Any],  # pyright: ignore[reportExplicitAny]
    use_feature: bool,
    suppress_warnings: bool,
) -> None:
    """Test the fail-excluded-and-not-installed feature.

    The not installed warning is suppressed unless the feature is enabled.
    Exit code is 1 only when the feature is enabled.
    """

    # arrange

    venv_path, site_packages_path = venv_manager.create_venv()

    deps_filepath = venv_manager.create_deps_file(
        relative_filepath="pyproject.toml",
        contents=[
            "[project]",
            "dependencies = [",
            '  "loguru>=0.6.0,<0.8",',
            '  "yolo>=1.0",',
            "]",
        ],
    )

    _ = venv_manager.create_record(
        site_packages_path=site_packages_path,
        dependency_name="loguru",
        contents=[
            "loguru/__init__.py,sha256=4skFj_sdo33SWqTefV1JBAvZiT4MY_pB5yaRL5DMNVs,240"
        ],
    )

    source_file = venv_manager.create_source_file(
        relative_filepath="src/foo.py",
        contents=["import loguru"],
    )

    args = [
        "--venv",
        str(venv_path),
        "--path",
        str(source_file),
        "--deps-file",
        str(deps_filepath),
        "--exclude-dep",
        "yolo",
        "--format",
        "no-color",
    ]

    if suppress_warnings:
        args.append("--suppress-exclude-warnings")
    if use_feature:
        args.extend(["--use-feature", "fail-excluded-and-not-installed"])

    # act

    exit_code = cli.main(args)
    actual_output = capsys.readouterr().err.splitlines()

    # assert

    assert actual_output == [
        *(
            ["Feature(s) enabled: fail-excluded-and-not-installed"]
            if use_feature
            else []
        ),
        f"Found dependencies in {deps_filepath}: loguru",
        *(
            [
                "Excluded dependencies not found in virtual environment "
                + f"'{venv_path}': yolo"
            ]
            if not suppress_warnings or use_feature
            else []
        ),
        "No unused dependencies found! ✨",
        *(
            [
                "Failing due to fail-excluded-and-not-installed: "
                + "excluded dependencies not installed"
            ]
            if use_feature
            else []
        ),
    ]
    assert exit_code == (1 if use_feature else 0)


@pytest.mark.parametrize(
    "exclude_dep", ["Python-Dateutil", "python_dateutil", "Python.Dateutil"]
)
@pytest.mark.parametrize(
    ["imported", "want_tail", "want_exit_code"],
    [
        pytest.param(
            True,
            [
                "Redundant exclusion '{exclude_dep}': import detected in source code",
                "No unused dependencies found! ✨",
                "Failing due to fail-redundant-excludes: redundant exclusions found",
            ],
            1,
            id="used",
        ),
        pytest.param(False, ["No unused dependencies found! ✨"], 0, id="unused"),
    ],
)
def test_exclude_dep_with_different_spelling(  # noqa: PLR0913
    venv_manager: VenvManager,
    capsys: CaptureFixture[Any],  # pyright: ignore[reportExplicitAny]
    exclude_dep: str,
    imported: bool,
    want_tail: list[str],
    want_exit_code: int,
) -> None:
    """An exclusion matches a dependency spelled with other case, - _ or ."""

    # arrange
    venv_path, site_packages_path = venv_manager.create_venv()
    deps_filepath = venv_manager.create_deps_file(
        relative_filepath="pyproject.toml",
        contents=[
            "[project]",
            'dependencies = ["loguru", "python-dateutil"]',
        ],
    )
    for dependency_name, record_line in [
        ("loguru", "loguru/__init__.py,sha256=x,1"),
        ("python-dateutil", "dateutil/__init__.py,sha256=x,1"),
    ]:
        _ = venv_manager.create_record(
            site_packages_path=site_packages_path,
            dependency_name=dependency_name,
            contents=[record_line],
        )
    source_file = venv_manager.create_source_file(
        relative_filepath="src/foo.py",
        contents=["import loguru", *(["import dateutil"] if imported else [])],
    )
    args = [
        "--venv",
        str(venv_path),
        "--path",
        str(source_file),
        "--deps-file",
        str(deps_filepath),
        "--exclude-dep",
        exclude_dep,
        "--format",
        "no-color",
        "--use-feature",
        "fail-excluded-and-not-installed",
        "--use-feature",
        "fail-redundant-excludes",
    ]

    # act
    exit_code = cli.main(args)
    actual_output = capsys.readouterr().err.splitlines()

    # assert
    assert actual_output == [
        "Feature(s) enabled: fail-excluded-and-not-installed, fail-redundant-excludes",
        f"Found dependencies in {deps_filepath}: loguru",
        *[line.format(exclude_dep=exclude_dep) for line in want_tail],
    ]
    assert exit_code == want_exit_code


@pytest.mark.parametrize(
    ["installs", "venvs", "want_tail", "want_exit_code"],
    [
        pytest.param(
            {"venv1": ["loguru"], "venv2": ["markdown-it-py"]},
            ["venv1"],
            [
                "Oh no, bloated venv! 🤢 🪣",
                "Unused dependencies found: markdown-it-py",
            ],
            1,
            id="dep only in a venv not given",
        ),
        pytest.param(
            {"venv1": ["loguru"], "venv2": ["markdown-it-py"]},
            ["venv1", "venv2"],
            ["No unused dependencies found! ✨"],
            0,
            id="deps spread over the venvs given",
        ),
        pytest.param(
            {
                "venv1": ["loguru", "markdown-it-py"],
                "venv2": ["loguru", "markdown-it-py"],
            },
            ["venv1", "venv2"],
            ["No unused dependencies found! ✨"],
            0,
            id="deps in all venvs given",
        ),
    ],
)
def test_multiple_venvs(  # noqa: PLR0913
    venv_manager: VenvManager,
    capsys: CaptureFixture[Any],  # pyright: ignore[reportExplicitAny]
    installs: dict[str, list[str]],
    venvs: list[str],
    want_tail: list[str],
    want_exit_code: int,
) -> None:
    """Dependencies are looked up in all venvs given, and only those."""

    # arrange
    record_lines = {
        "loguru": "loguru/__init__.py,sha256=x,1",
        "markdown-it-py": "markdown_it/__init__.py,sha256=x,1",
    }
    venv_paths: dict[str, Path] = {}
    for venv, dependency_names in installs.items():
        venv_paths[venv], site_packages_path = venv_manager.create_venv(name=venv)
        for dependency_name in dependency_names:
            _ = venv_manager.create_record(
                site_packages_path=site_packages_path,
                dependency_name=dependency_name,
                contents=[record_lines[dependency_name]],
            )
    deps_filepath = venv_manager.create_deps_file(
        relative_filepath="pyproject.toml",
        contents=[
            "[project]",
            'dependencies = ["loguru", "markdown-it-py"]',
        ],
    )
    source_file = venv_manager.create_source_file(
        relative_filepath="src/foo.py",
        contents=["import loguru", "import markdown_it"],
    )
    args = [
        *[arg for venv in venvs for arg in ["--venv", str(venv_paths[venv])]],
        "--path",
        str(source_file),
        "--deps-file",
        str(deps_filepath),
        "--format",
        "no-color",
    ]

    # act
    exit_code = cli.main(args)
    actual_output = capsys.readouterr().err.splitlines()

    # assert
    assert actual_output == [
        f"Found dependencies in {deps_filepath}: loguru, markdown-it-py",
        *want_tail,
    ]
    assert exit_code == want_exit_code


@pytest.mark.parametrize("appnope_installed", [False, True])
@pytest.mark.parametrize("exclude", [False, True])
def test_dependencies_with_marker_not_installed(
    venv_manager: VenvManager,
    capsys: CaptureFixture[Any],  # pyright: ignore[reportExplicitAny]
    appnope_installed: bool,
    exclude: bool,
) -> None:
    """Test that dependencies with a marker that aren't installed are skipped.

    Their excludes are neither redundant nor excluded and not installed. An
    installed dependency is scanned, whatever its marker.
    """

    # arrange

    venv_path, site_packages_path = venv_manager.create_venv()

    deps_filepath = venv_manager.create_deps_file(
        relative_filepath="pyproject.toml",
        contents=[
            "[project]",
            "dependencies = [",
            "  \"appnope; sys_platform == 'plan9'\",",
            '  "loguru",',
            "  \"pyobjc-core; sys_platform == 'plan9'\",",
            "  \"tomli; python_version < '3.11'\",",
            "]",
        ],
    )

    for dependency_name in ["loguru", *(["appnope"] if appnope_installed else [])]:
        _ = venv_manager.create_record(
            site_packages_path=site_packages_path,
            dependency_name=dependency_name,
            contents=[f"{dependency_name}/__init__.py,sha256=x,1"],
        )

    source_file = venv_manager.create_source_file(
        relative_filepath="src/foo.py",
        contents=["import loguru"],
    )

    args = [
        "--venv",
        str(venv_path),
        "--path",
        str(source_file),
        "--deps-file",
        str(deps_filepath),
        "--format",
        "no-color",
    ]
    if exclude:
        args.extend(
            [
                "--exclude-dep",
                "pyobjc-core",
                "--exclude-dep",
                "tomli",
                "--use-feature",
                "fail-excluded-and-not-installed",
                "--use-feature",
                "fail-redundant-excludes",
            ]
        )

    # act

    exit_code = cli.main(args)
    actual_output = capsys.readouterr().err.splitlines()

    # assert

    assert (exit_code, actual_output) == (
        1 if appnope_installed else 0,
        [
            *(
                [
                    "Feature(s) enabled: fail-excluded-and-not-installed, "
                    + "fail-redundant-excludes"
                ]
                if exclude
                else []
            ),
            f"Found dependencies in {deps_filepath}: appnope, loguru"
            + ("" if exclude else ", pyobjc-core, tomli"),
            *(
                []
                if appnope_installed
                else ["Skipping appnope: declared with a marker, not installed"]
            ),
            "Skipping pyobjc-core: declared with a marker, not installed",
            "Skipping tomli: declared with a marker, not installed",
            *(
                ["Oh no, bloated venv! 🤢 🪣", "Unused dependencies found: appnope"]
                if appnope_installed
                else ["No unused dependencies found! ✨"]
            ),
        ],
    )


def test_excluded_dependency_with_marker_not_installed(
    venv_manager: VenvManager,
    capsys: CaptureFixture[Any],  # pyright: ignore[reportExplicitAny]
) -> None:
    """Test that an excluded dependency, skipped for its marker, is not scanned."""

    # arrange

    venv_path, site_packages_path = venv_manager.create_venv()
    _ = venv_manager.create_record(
        site_packages_path=site_packages_path,
        dependency_name="loguru",
        contents=["loguru/__init__.py,sha256=abc,240"],
    )
    deps_filepath = venv_manager.create_deps_file(
        relative_filepath="pyproject.toml",
        contents=[
            "[project]",
            "dependencies = [",
            '"loguru",',
            "\"appnope; sys_platform == 'plan9'\",",
            "]",
        ],
    )
    source_file = venv_manager.create_source_file(
        relative_filepath="src/foo.py",
        contents=["import loguru"],
    )
    args = [
        "--venv",
        str(venv_path),
        "--path",
        str(source_file),
        "--deps-file",
        str(deps_filepath),
        "--exclude-dep",
        "appnope",
        "--format",
        "json",
    ]

    # act

    exit_code = cli.main(args)
    captured = capsys.readouterr()

    # assert

    assert (exit_code, json.loads(captured.out), captured.err) == (
        0,
        {
            "config": {
                "verbose": False,
                "format": "json",
                "paths": [str(source_file)],
                "sections": ["project.dependencies"],
                "exclude_deps": ["appnope"],
                "deps_file": str(deps_filepath),
                "venvs": [str(venv_path)],
                "features": [],
                "django_settings": None,
                "suppress_exclude_warnings": False,
            },
            "dependencies": [
                {
                    "name": {"given": "loguru", "normalized": "loguru"},
                    "top_level_import_names": None,
                    "record_import_names": ["loguru"],
                    "associated_imports": [
                        {"module": [], "name": ["loguru"], "alias": None}
                    ],
                },
            ],
            "unparsable_sources": [],
            "skipped": ["appnope"],
            "excluded_and_not_installed": [],
            "redundant_excludes": [],
            "unused": [],
            "failed_features": [],
            "exit_code": 0,
        },
        "",
    )


def test_format_json(
    venv_manager: VenvManager,
    capsys: CaptureFixture[Any],  # pyright: ignore[reportExplicitAny]
) -> None:
    """Print the run as JSON on stdout, and only warnings on stderr."""

    # arrange

    venv_path, site_packages_path = venv_manager.create_venv()
    _ = venv_manager.create_record(
        site_packages_path=site_packages_path,
        dependency_name="loguru",
        contents=["loguru/__init__.py,sha256=abc,240"],
    )
    venv_manager.create_editable(
        site_packages_path=site_packages_path,
        dependency_name="dotty_dict",
        import_name="dotty_dict",
    )
    _ = venv_manager.create_record(
        site_packages_path=site_packages_path,
        dependency_name="yolo",
        contents=["yolo/__init__.py,sha256=abc,240"],
    )
    deps_filepath = venv_manager.create_deps_file(
        relative_filepath="pyproject.toml",
        contents=[
            "[project]",
            "dependencies = [",
            '"loguru",',
            '"Dotty-Dict",',
            '"toml",',
            '"yolo",',
            "\"appnope; sys_platform == 'darwin'\",",
            "]",
        ],
    )
    source_file = venv_manager.create_source_file(
        relative_filepath="src/foo.py",
        contents=[
            "from loguru import logger",
            "import dotty_dict as dd",
            "import toml",
        ],
    )
    args = [
        "--venv",
        str(venv_path),
        "--path",
        str(source_file),
        "--deps-file",
        str(deps_filepath),
        "--exclude-dep",
        "foo",
        "--exclude-dep",
        "toml",
        "--format",
        "json",
    ]

    # act

    exit_code = cli.main(args)
    captured = capsys.readouterr()

    # assert

    assert (exit_code, json.loads(captured.out), captured.err) == (
        1,
        {
            "config": {
                "verbose": False,
                "format": "json",
                "paths": [str(source_file)],
                "sections": ["project.dependencies"],
                "exclude_deps": ["foo", "toml"],
                "deps_file": str(deps_filepath),
                "venvs": [str(venv_path)],
                "features": [],
                "django_settings": None,
                "suppress_exclude_warnings": False,
            },
            "dependencies": [
                {
                    "name": {"given": "Dotty-Dict", "normalized": "dotty-dict"},
                    "top_level_import_names": ["dotty_dict"],
                    "record_import_names": None,
                    "associated_imports": [
                        {"module": [], "name": ["dotty_dict"], "alias": "dd"}
                    ],
                },
                {
                    "name": {"given": "loguru", "normalized": "loguru"},
                    "top_level_import_names": None,
                    "record_import_names": ["loguru"],
                    "associated_imports": [
                        {"module": ["loguru"], "name": ["logger"], "alias": None}
                    ],
                },
                {
                    "name": {"given": "toml", "normalized": "toml"},
                    "top_level_import_names": None,
                    "record_import_names": None,
                    "associated_imports": [
                        {"module": [], "name": ["toml"], "alias": None}
                    ],
                },
                {
                    "name": {"given": "yolo", "normalized": "yolo"},
                    "top_level_import_names": None,
                    "record_import_names": ["yolo"],
                    "associated_imports": [],
                },
            ],
            "unparsable_sources": [],
            "skipped": ["appnope"],
            "excluded_and_not_installed": ["foo", "toml"],
            "redundant_excludes": ["foo", "toml"],
            "unused": ["yolo"],
            "failed_features": [],
            "exit_code": 1,
        },
        f"Excluded dependencies not found in virtual environment '{venv_path}': "
        + "foo, toml\n"
        + f"Redundant exclusion 'foo': not found in {deps_filepath} "
        + "(transitive dependency or typo)\n"
        + "Redundant exclusion 'toml': import detected in source code\n",
    )


@pytest.mark.parametrize(
    ["source", "extra_args", "want"],
    [
        pytest.param("import loguru", [], (0, "", ""), id="nothing to report"),
        pytest.param(
            "def f(:",
            [],
            (
                1,
                "loguru\n",
                "Syntax error, cannot AST-parse {source_file}: invalid syntax "
                + "(foo.py, line 1)\n",
            ),
            id="unparsable source",
        ),
        pytest.param(
            "import loguru",
            ["--exclude-dep", "loguru", "--use-feature", "fail-redundant-excludes"],
            (
                1,
                "",
                "Redundant exclusion 'loguru': import detected in source code\n"
                + "Failing due to fail-redundant-excludes: "
                + "redundant exclusions found\n",
            ),
            id="failing feature",
        ),
    ],
)
def test_format_porcelain(
    venv_manager: VenvManager,
    capsys: CaptureFixture[Any],  # pyright: ignore[reportExplicitAny]
    source: str,
    extra_args: list[str],
    want: tuple[int, str, str],
) -> None:
    """Print unused deps on stdout, and only warnings and errors on stderr."""

    # arrange
    venv_path, site_packages_path = venv_manager.create_venv()
    _ = venv_manager.create_record(
        site_packages_path=site_packages_path,
        dependency_name="loguru",
        contents=["loguru/__init__.py,sha256=abc,240"],
    )
    deps_filepath = venv_manager.create_deps_file(
        relative_filepath="pyproject.toml",
        contents=["[project]", 'dependencies = ["loguru"]'],
    )
    source_file = venv_manager.create_source_file(
        relative_filepath="src/foo.py", contents=[source]
    )
    args = [
        "--venv",
        str(venv_path),
        "--path",
        str(source_file),
        "--deps-file",
        str(deps_filepath),
        "--format",
        "porcelain",
        *extra_args,
    ]

    # act
    exit_code = cli.main(args)
    captured = capsys.readouterr()

    # assert
    want_exit_code, want_out, want_err = want
    assert (exit_code, captured.out, captured.err) == (
        want_exit_code,
        want_out,
        want_err.format(source_file=source_file),
    )


NEW_PY_WARNING = "Syntax error, cannot AST-parse {new}: invalid syntax (new.py, line 2)"
SETTINGS_WARNING = (
    "Syntax error, cannot AST-parse {settings}: '[' was never closed "
    + "(settings.py, line 1)"
)
VENV_WARNING = (
    f"Creosote runs on Python {OWN_PYTHON}, the venv {{venv}} on 3.99: "
    + "try running Creosote on Python 3.99 or newer"
)
FOUND_IDNA = "Found dependencies in {deps}: idna"


@pytest.mark.parametrize(
    ["venv_python", "django", "want"],
    [
        pytest.param(
            "3.99",
            False,
            (
                1,
                [
                    NEW_PY_WARNING,
                    VENV_WARNING,
                    FOUND_IDNA,
                    "Oh no, bloated venv! 🤢 🪣",
                    "Unused dependencies found: idna",
                ],
            ),
            id="venv newer",
        ),
        pytest.param(
            OWN_PYTHON,
            False,
            (
                1,
                [
                    NEW_PY_WARNING,
                    FOUND_IDNA,
                    "Oh no, bloated venv! 🤢 🪣",
                    "Unused dependencies found: idna",
                ],
            ),
            id="venv same",
        ),
        pytest.param(
            "3.99",
            True,
            (
                0,
                [
                    SETTINGS_WARNING,
                    VENV_WARNING,
                    FOUND_IDNA,
                    "No unused dependencies found! ✨",
                ],
            ),
            id="venv newer, django settings",
        ),
    ],
)
def test_syntax_error_by_venv_python(
    venv_manager: VenvManager,
    capsys: CaptureFixture[Any],  # pyright: ignore[reportExplicitAny]
    venv_python: str,
    django: bool,
    want: tuple[int, list[str]],
) -> None:
    """Test a file that cannot be parsed, by the venv's Python version."""

    # arrange
    venv_path, site_packages_path = venv_manager.create_venv()
    _ = (venv_path / "pyvenv.cfg").write_text(f"version_info = {venv_python}.0\n")
    _ = venv_manager.create_record(
        site_packages_path=site_packages_path,
        dependency_name="idna",
        contents=["idna/__init__.py,sha256=x,1"],
    )
    deps_filepath = venv_manager.create_deps_file(
        relative_filepath="pyproject.toml",
        contents=["[project]", 'dependencies = ["idna"]'],
    )
    new_file = venv_manager.create_source_file(
        relative_filepath="src/new.py",
        contents=["import idna", "def f(:"],
    )
    main_file = venv_manager.create_source_file(
        relative_filepath="src/main.py",
        contents=["import idna"],
    )
    settings_filepath = venv_manager.create_source_file(
        relative_filepath="myproject/settings.py",
        contents=["INSTALLED_APPS = ["],
    )
    args = [
        "--venv",
        str(venv_path),
        "--path",
        str(main_file if django else new_file),
        "--deps-file",
        str(deps_filepath),
        "--format",
        "no-color",
        *(["--django-settings", str(settings_filepath)] if django else []),
    ]
    paths = {
        "new": new_file,
        "settings": settings_filepath,
        "venv": venv_path,
        "deps": deps_filepath,
    }

    # act
    exit_code = cli.main(args)
    actual_output = capsys.readouterr().err.splitlines()

    # assert
    assert (exit_code, actual_output) == (
        want[0],
        [line.format(**paths) for line in want[1]],
    )


def test_format_json_unparsable_sources(
    venv_manager: VenvManager,
    capsys: CaptureFixture[Any],  # pyright: ignore[reportExplicitAny]
) -> None:
    """List the sources that cannot be parsed in the JSON output."""

    # arrange
    venv_path, _ = venv_manager.create_venv()
    deps_filepath = venv_manager.create_deps_file(
        relative_filepath="pyproject.toml",
        contents=["[project]", "dependencies = []"],
    )
    source_dir = venv_manager.create_source_file(
        relative_filepath="src/new.py",
        contents=["def f(:"],
    ).parent
    settings_filepath = venv_manager.create_source_file(
        relative_filepath="myproject/settings.py",
        contents=["INSTALLED_APPS = ["],
    )
    args = [
        "--venv",
        str(venv_path),
        "--path",
        str(source_dir),
        "--deps-file",
        str(deps_filepath),
        "--django-settings",
        str(settings_filepath),
        "--format",
        "json",
    ]

    # act
    exit_code = cli.main(args)
    captured = capsys.readouterr()

    # assert
    assert (
        exit_code,
        json.loads(captured.out)["unparsable_sources"],
        captured.err,
    ) == (
        0,
        [
            {"name": str(source_dir / "new.py"), "error": "invalid syntax", "line": 1},
            {
                "name": str(settings_filepath),
                "error": "'[' was never closed",
                "line": 1,
            },
        ],
        f"Syntax error, cannot AST-parse {source_dir / 'new.py'}: invalid syntax "
        + "(new.py, line 1)\n"
        + f"Syntax error, cannot AST-parse {settings_filepath}: "
        + "'[' was never closed (settings.py, line 1)\n"
        + "No dependencies found in section project.dependencies\n",
    )
