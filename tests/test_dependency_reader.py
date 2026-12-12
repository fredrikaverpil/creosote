from pathlib import Path

import pytest

from creosote.models import DepName
from creosote.parsers import DependencyReader


@pytest.mark.parametrize(
    ["sections", "expected_dependencies"],
    [
        (
            ["project.dependencies"],
            ["dotty-dict", "loguru", "toml"],
        ),
        (
            ["project.optional-dependencies"],
            [
                "black",
                "creosote",
                "loguru-mypy",
                "mypy",
                "pytest",
                "ruff",
                "types-toml",
                "typing_extensions",
            ],
        ),
    ],
)
def test_read_toml_pep621(
    sections: list[str], expected_dependencies: list[str]
) -> None:
    reader = DependencyReader(
        deps_file="tests/deps_files/pyproject.pep621.toml",
        sections=sections,
        exclude_deps=[],
    )
    dependencies = reader.read()
    assert dependencies == expected_dependencies


@pytest.mark.parametrize(
    ["sections", "expected_dependencies"],
    [
        (
            ["dependency-groups"],
            [
                "coverage",
                "mypy",
                "pytest",
                "sphinx",
                "sphinx-rtd-theme",
                "types-requests",
                "useful-types",
            ],
        ),
        (
            ["dependency-groups.test"],
            ["coverage", "pytest"],
        ),
        (
            ["dependency-groups.typing-test"],
            ["useful-types"],
        ),
    ],
)
def test_read_toml_pep735(
    sections: list[str], expected_dependencies: list[str]
) -> None:
    reader = DependencyReader(
        deps_file="tests/deps_files/pyproject.pep735.toml",
        sections=sections,
        exclude_deps=[],
    )
    dependencies = reader.read()
    assert dependencies == expected_dependencies


@pytest.mark.parametrize(
    ["sections", "expected_dependencies"],
    [
        (
            ["tool.poetry.dependencies"],
            ["dotty-dict", "loguru", "toml"],
        ),
        (
            ["tool.poetry.group.dev.dependencies"],
            ["black", "loguru-mypy", "mypy", "pytest", "ruff", "types-toml"],
        ),
        (
            ["tool.poetry.group.directrefs.dependencies"],
            ["typing_extensions"],
        ),
    ],
)
def test_read_toml_poetry(
    sections: list[str], expected_dependencies: list[str]
) -> None:
    reader = DependencyReader(
        deps_file="tests/deps_files/pyproject.poetry.toml",
        sections=sections,
        exclude_deps=[],
    )
    dependencies = reader.read()
    assert dependencies == expected_dependencies


@pytest.mark.parametrize(
    ["sections", "expected_dependencies"],
    [
        (["packages"], ["dotty-dict", "loguru", "toml"]),
        (["dev-packages"], ["pytest"]),
    ],
)
def test_read_toml_pipfile(
    sections: list[str], expected_dependencies: list[str]
) -> None:
    reader = DependencyReader(
        deps_file="tests/deps_files/Pipfile",
        sections=sections,
        exclude_deps=[],
    )
    dependencies = reader.read()
    assert dependencies == expected_dependencies


@pytest.mark.parametrize(
    ["dependency_string", "expected_package"],
    [
        ("requests", "requests"),
        ("requests==1.0.0", "requests"),
        ("requests>=1.0.0", "requests"),
        ("requests<=1.0.0", "requests"),
        ("requests~=1.0.0", "requests"),
        ("requests!=1.0.0", "requests"),
        ("requests >= 1.0.0, < 2", "requests"),
        ("Qt.py==1.0.0", "Qt.py"),
        ("Qt_py==1.0.0", "Qt_py"),
        ("requests[socks]>=2.0", "requests"),
        ("numpy; python_version >= '3.14'", "numpy"),
        ("requests[socks]>=2.0; python_version < '3.11'", "requests"),
        ("pip @ file:///localbuilds/pip-1.3.1.zip", "pip"),
        ("pip @ https://github.com/pypa/pip.git", "pip"),
        ("pip @ git+https://github.com/pypa/pip.git", "pip"),
        ("pip @ git+ssh://git@github.com/pypa/pip.git", "pip"),
        ("pip@https://github.com/pypa/pip.git", "pip"),
        # BUG: should be "pip"
        ("pip[ext] @ https://github.com/pypa/pip.git", None),
        # BUG: should be "requests"
        (" requests", ""),
        # BUG: should be None (invalid PEP 508)
        ("bad thing", "bad"),
        # BUG: should be None (invalid PEP 508)
        ("-e .", "-e"),
        # BUG: should be None (invalid PEP 508)
        ("", ""),
    ],
)
def test_parse_dep_string(dependency_string: str, expected_package: str | None) -> None:
    assert DependencyReader.parse_dep_string(dependency_string) == expected_package


def test_non_existing_sections_are_ignored() -> None:
    """Test that non-existing sections are ignored gracefully."""
    reader = DependencyReader(
        deps_file="tests/deps_files/pyproject.pep621.toml",
        sections=["project.dependencies", "project.optional-dependencies.doesnotexist"],
        exclude_deps=[],
    )

    dependencies = reader.read()

    # Should only get dependencies from existing section
    assert dependencies == ["dotty-dict", "loguru", "toml"]


def test_all_non_existing_sections_returns_empty_list() -> None:
    """Test that when all sections are non-existing, an empty list is returned."""
    reader = DependencyReader(
        deps_file="tests/deps_files/pyproject.pep621.toml",
        sections=[
            "project.optional-dependencies.doesnotexist",
            "project.dependencies.another",
        ],
        exclude_deps=[],
    )

    dependencies = reader.read()

    # Should return empty list when no sections exist
    assert dependencies == []


@pytest.mark.parametrize(
    ["exclude_deps", "want"],
    [
        pytest.param(
            ["PyYAML", "typing-extensions"],
            ["loguru"],
            id="same spelling",
        ),
        pytest.param(
            ["pyyaml", "typing_extensions"],
            ["loguru"],
            id="different case and separators",
        ),
    ],
)
def test_read_with_exclude_deps(
    tmp_path: Path, exclude_deps: list[str], want: list[str]
) -> None:
    # arrange
    deps_file = tmp_path / "pyproject.toml"
    _ = deps_file.write_text(
        '[project]\ndependencies = ["PyYAML", "loguru", "typing-extensions"]\n'
    )
    reader = DependencyReader(
        deps_file=str(deps_file),
        sections=["project.dependencies"],
        exclude_deps=[DepName(d) for d in exclude_deps],
    )

    # act
    got = reader.read()

    # assert
    assert got == want


def test_read_all_parses_once(tmp_path: Path) -> None:
    # arrange
    deps_file = tmp_path / "pyproject.toml"
    _ = deps_file.write_text('[project]\ndependencies = ["loguru"]\n')
    reader = DependencyReader(
        deps_file=str(deps_file),
        sections=["project.dependencies"],
        exclude_deps=[],
    )
    _ = reader.read()
    _ = deps_file.write_text('[project]\ndependencies = ["requests"]\n')

    # act
    got = reader.read_all()

    # assert
    assert got == ["loguru"]
