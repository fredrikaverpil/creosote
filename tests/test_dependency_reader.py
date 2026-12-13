from pathlib import Path

import pytest
from packaging.markers import default_environment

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
        ("pip[ext] @ https://github.com/pypa/pip.git", "pip"),
        (" requests", "requests"),
        ("bad thing", None),
        ("-e .", None),
        ("", None),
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


@pytest.mark.parametrize(
    ["contents", "sections", "want"],
    [
        pytest.param(
            "[project]\ndependencies = [\n"
            + "  \"numpy; python_version < '3.14'\",\n"
            + "  \"numpy; python_version >= '3.14'\",\n"
            + "]\n",
            ["project.dependencies"],
            ["numpy"],
            id="once per marker variant",
        ),
        pytest.param(
            '[project]\ndependencies = ["PyYAML", "pyyaml"]\n',
            ["project.dependencies"],
            ["PyYAML"],
            id="different spellings",
        ),
        pytest.param(
            '[project]\ndependencies = ["loguru"]\n'
            + '[project.optional-dependencies]\ndev = ["loguru"]\n',
            ["project.dependencies", "project.optional-dependencies"],
            ["loguru"],
            id="in several sections",
        ),
    ],
)
def test_read_declared_more_than_once(
    tmp_path: Path, contents: str, sections: list[str], want: list[str]
) -> None:
    # arrange
    deps_file = tmp_path / "pyproject.toml"
    _ = deps_file.write_text(contents)
    reader = DependencyReader(
        deps_file=str(deps_file), sections=sections, exclude_deps=[]
    )

    # act
    got = reader.read()

    # assert
    assert got == want


def environment(sys_platform: str, python_full_version: str) -> dict[str, str]:
    """Return a marker environment, host values aside from the given ones."""
    host = {key: str(value) for key, value in default_environment().items()}
    major, minor, _ = python_full_version.split(".")
    return host | {
        "sys_platform": sys_platform,
        "python_version": f"{major}.{minor}",
        "python_full_version": python_full_version,
    }


LINUX_311 = environment("linux", "3.11.17")


@pytest.mark.parametrize(
    ["contents", "sections", "environments", "want"],
    [
        pytest.param(
            "[project]\ndependencies = [\"a; sys_platform == 'win32'\"]\n",
            ["project.dependencies"],
            None,
            (["a"], []),
            id="without environments",
        ),
        pytest.param(
            "[project]\ndependencies = [\n"
            + "  \"a; sys_platform == 'win32'\",\n"
            + "  \"b; sys_platform == 'linux'\",\n"
            + '  "c",\n'
            + "]\n",
            ["project.dependencies"],
            [LINUX_311],
            (["b", "c"], ["a"]),
            id="platform",
        ),
        pytest.param(
            "[project]\ndependencies = [\n"
            + "  \"a; python_version >= '3.13'\",\n"
            + "  \"b; python_version < '3.10'\",\n"
            + "]\n",
            ["project.dependencies"],
            [LINUX_311, environment("linux", "3.13.1")],
            (["a"], ["b"]),
            id="holds in any environment",
        ),
        pytest.param(
            "[project]\ndependencies = [\"a; python_full_version >= '3.11.5'\"]\n",
            ["project.dependencies"],
            [environment("linux", "3.11.0"), environment("linux", "3.11.99")],
            (["a"], []),
            id="X.Y only",
        ),
        pytest.param(
            "[project]\ndependencies = [\n"
            + "  \"numpy; python_version < '3.14'\",\n"
            + "  \"numpy; python_version >= '3.14'\",\n"
            + "]\n",
            ["project.dependencies"],
            [LINUX_311],
            (["numpy"], []),
            id="also declared with a marker that holds",
        ),
        pytest.param(
            "[project]\ndependencies = [\n"
            + "  \"a; extra == 'cli'\",\n"
            + "  \"b; extra == 'cli' and sys_platform == 'win32'\",\n"
            + "  \"c; 'cli' in extras\",\n"
            + "  \"d; 'dev' in dependency_groups\",\n"
            + "]\n",
            ["project.dependencies"],
            [LINUX_311],
            (["a", "b", "c", "d"], []),
            id="install request markers",
        ),
        pytest.param(
            "[project.optional-dependencies]\n"
            + 'cli = ["a; sys_platform == \'win32\'", "b"]\n',
            ["project.optional-dependencies"],
            [LINUX_311],
            (["b"], ["a"]),
            id="pep 621 optional dependencies",
        ),
        pytest.param(
            "[dependency-groups]\n"
            + "dev = [\"a; sys_platform == 'win32'\", \"b\", {include-group = 'x'}]\n",
            ["dependency-groups"],
            [LINUX_311],
            (["b"], ["a"]),
            id="pep 735",
        ),
        pytest.param(
            "[tool.pdm.dev-dependencies]\n"
            + 'dev = ["a; sys_platform == \'win32\'", "b"]\n',
            ["tool.pdm.dev-dependencies"],
            [LINUX_311],
            (["b"], ["a"]),
            id="pdm",
        ),
        pytest.param(
            "[tool.poetry.dependencies]\n"
            + "a = { version = '*', markers = \"sys_platform == 'win32'\" }\n",
            ["tool.poetry.dependencies"],
            [LINUX_311],
            (["a"], []),
            id="poetry markers not evaluated",
        ),
    ],
)
def test_read_with_environments(
    tmp_path: Path,
    contents: str,
    sections: list[str],
    environments: list[dict[str, str]] | None,
    want: tuple[list[str], list[str]],
) -> None:
    # arrange
    deps_file = tmp_path / "pyproject.toml"
    _ = deps_file.write_text(contents)
    reader = DependencyReader(
        deps_file=str(deps_file),
        sections=sections,
        exclude_deps=[],
        environments=environments,
    )

    # act
    got = (reader.read(), reader.read_dropped())

    # assert
    assert got == want
