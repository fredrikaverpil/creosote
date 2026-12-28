import re
from pathlib import Path

import pytest
from loguru import logger

from creosote.dependencies import (
    find_toml_format,
    get_dotted,
    parse_dep_string,
    read_dependencies,
)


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
        (
            ["project.optional-dependencies.directrefs"],
            ["typing_extensions"],
        ),
    ],
)
def test_read_toml_pep621(
    sections: list[str], expected_dependencies: list[str]
) -> None:
    declared_deps = read_dependencies(
        deps_file=Path("tests/deps_files/pyproject.pep621.toml"),
        sections=sections,
    )
    dependencies = [d.name.given for d in declared_deps]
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
            ["coverage", "mypy", "pytest", "types-requests", "useful-types"],
        ),
    ],
)
def test_read_toml_pep735(
    sections: list[str], expected_dependencies: list[str]
) -> None:
    declared_deps = read_dependencies(
        deps_file=Path("tests/deps_files/pyproject.pep735.toml"),
        sections=sections,
    )
    dependencies = [d.name.given for d in declared_deps]
    assert dependencies == expected_dependencies


@pytest.mark.parametrize(
    ["contents", "want"],
    [
        pytest.param(
            "dev = ['a', {include-group = 'test'}]\n"
            + "test = ['b', {include-group = 'lint'}]\n"
            + "lint = ['c']\n",
            (["a", "b", "c"], []),
            id="nested includes",
        ),
        pytest.param(
            "dev = ['a', {include-group = 'Test_Group'}]\ntest-group = ['b']\n",
            (["a", "b"], []),
            id="include with unnormalized name",
        ),
        pytest.param(
            "dev = ['a', {include-group = 'missing'}]\n",
            (["a"], []),
            id="include of a missing group",
        ),
        pytest.param(
            "dev = ['a', {include-group = 'test'}]\n"
            + "test = ['b', {include-group = 'dev'}]\n",
            (["a", "b"], []),
            id="cyclic includes",
        ),
        pytest.param(
            "dev = ['a', {foo = 'bar'}, {include-group = 'test'}]\ntest = ['b']\n",
            (["a", "b"], []),
            id="unknown entry",
        ),
        pytest.param(
            "dev = ['a', {include-group = 'test'}]\ntest = 'b'\n",
            (["a"], []),
            id="included group not a list",
        ),
        pytest.param(
            "dev = 'a'\n",
            ([], ["No dependencies found in section dependency-groups.dev"]),
            id="requested group not a list",
        ),
        pytest.param(
            "dev = ['a', 'b!!']\n",
            (["a"], ["Could not parse dependency string: b!!"]),
            id="invalid requirement without includes",
        ),
        pytest.param(
            "dev = ['a', 'b!!', {include-group = 'test'}]\ntest = ['c']\n",
            (["a", "c"], ["Could not parse dependency string: b!!"]),
            id="invalid requirement with includes",
        ),
        pytest.param(
            "dev = ['a', {include-group = 'test'}]\ntest = ['b!!', 'c']\n",
            (["a", "c"], ["Could not parse dependency string: b!!"]),
            id="invalid requirement in included group",
        ),
    ],
)
def test_read_toml_pep735_includes(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    contents: str,
    want: tuple[list[str], list[str]],
) -> None:
    # arrange
    logger.remove()
    _ = logger.add(caplog.handler, level="WARNING", format="{message}")
    deps_file = tmp_path / "pyproject.toml"
    _ = deps_file.write_text("[dependency-groups]\n" + contents)

    # act
    declared_deps = read_dependencies(
        deps_file=deps_file,
        sections=["dependency-groups.dev"],
    )
    dependencies = [d.name.given for d in declared_deps]

    # assert
    assert (dependencies, caplog.messages) == want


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
    declared_deps = read_dependencies(
        deps_file=Path("tests/deps_files/pyproject.poetry.toml"),
        sections=sections,
    )
    dependencies = [d.name.given for d in declared_deps]
    assert dependencies == expected_dependencies


@pytest.mark.parametrize(
    ["section", "contents", "want"],
    [
        pytest.param(
            "tool.poetry.group.dev",
            "[tool.poetry.group.dev]\noptional = true\n\n"
            + "[tool.poetry.group.dev.dependencies]\ntox = '*'\n",
            (["tox"], []),
            id="group table",
        ),
        pytest.param(
            "tool.poetry.group",
            "[tool.poetry.group.dev]\noptional = true\n\n"
            + "[tool.poetry.group.dev.dependencies]\ntox = '*'\n\n"
            + "[tool.poetry.group.test.dependencies]\npytest = '*'\n",
            (["pytest", "tox"], []),
            id="all groups",
        ),
        pytest.param(
            "tool.poetry.group.dev",
            "[tool.poetry.group.dev]\ninclude-groups = ['test']\n\n"
            + "[tool.poetry.group.dev.dependencies]\ntox = '*'\n\n"
            + "[tool.poetry.group.test]\ninclude-groups = ['lint']\n\n"
            + "[tool.poetry.group.test.dependencies]\npytest = '*'\n\n"
            + "[tool.poetry.group.lint.dependencies]\nruff = '*'\n",
            (["pytest", "ruff", "tox"], []),
            id="nested includes",
        ),
        pytest.param(
            "tool.poetry.group.dev",
            "[tool.poetry.group.dev]\ninclude-groups = ['test', 'lint']\n\n"
            + "[tool.poetry.group.test.dependencies]\npytest = '*'\n\n"
            + "[tool.poetry.group.lint.dependencies]\nruff = '*'\n",
            (["pytest", "ruff"], []),
            id="group with includes only",
        ),
        pytest.param(
            "tool.poetry.group.dev.dependencies",
            "[tool.poetry.group.dev]\ninclude-groups = ['test']\n\n"
            + "[tool.poetry.group.dev.dependencies]\ntox = '*'\n\n"
            + "[tool.poetry.group.test.dependencies]\npytest = '*'\n",
            (["tox"], []),
            id="dependencies table without includes",
        ),
        pytest.param(
            "tool.poetry.group.dev",
            "[tool.poetry.group.dev]\ninclude-groups = ['test', 'lint']\n\n"
            + "[tool.poetry.group.test]\ninclude-groups = ['base']\n\n"
            + "[tool.poetry.group.lint]\ninclude-groups = ['base']\n\n"
            + "[tool.poetry.group.base.dependencies]\nruff = '*'\n",
            (["ruff"], []),
            id="groups that include the same group",
        ),
        pytest.param(
            "tool.poetry.group.dev",
            "[tool.poetry.group.dev]\ninclude-groups = ['Test_Group']\n\n"
            + "[tool.poetry.group.test-group.dependencies]\npytest = '*'\n",
            (["pytest"], []),
            id="include with unnormalized name",
        ),
        pytest.param(
            "tool.poetry.group.dev",
            "[tool.poetry.group.dev]\ninclude-groups = ['test']\n\n"
            + "[tool.poetry.group.docs.dependencies]\nsphinx = '*'\n\n"
            + "[dependency-groups]\n"
            + "test = ['pytest', {include-group = 'docs'}, 'b!!']\n",
            (["pytest", "sphinx"], ["Could not parse dependency string: b!!"]),
            id="include of a dependency group",
        ),
        pytest.param(
            "tool.poetry.group.dev",
            "[tool.poetry.group.dev]\ninclude-groups = ['test']\n\n"
            + "[tool.poetry.group.test.dependencies]\npytest = '*'\n\n"
            + "[dependency-groups]\ntest = ['coverage']\ndev = ['black']\n",
            (["black", "coverage", "pytest"], []),
            id="groups in both sections",
        ),
        pytest.param(
            "tool.poetry.group.dev",
            "[tool.poetry.group.dev]\noptional = true\n\n"
            + "[tool.poetry.group.test.dependencies]\npytest = '*'\n\n"
            + "[dependency-groups]\n"
            + "dev = ['black', {include-group = 'test'}]\n",
            (["black", "pytest"], []),
            id="group with dependencies in dependency-groups",
        ),
        pytest.param(
            "tool.poetry.group",
            "[tool.poetry.group.dev]\ninclude-groups = ['lint']\n\n"
            + "[tool.poetry.group.test.dependencies]\npytest = '*'\n\n"
            + "[dependency-groups]\nlint = ['ruff']\n",
            (["pytest", "ruff"], []),
            id="all groups with includes",
        ),
        pytest.param(
            "tool.poetry.group.dev",
            "[tool.poetry.group.dev]\ninclude-groups = ['missing']\n\n"
            + "[tool.poetry.group.dev.dependencies]\ntox = '*'\n",
            (["tox"], []),
            id="include of a missing group",
        ),
        pytest.param(
            "tool.poetry.group.dev",
            "[tool.poetry.group.dev]\ninclude-groups = ['test']\n\n"
            + "[tool.poetry.group.dev.dependencies]\ntox = '*'\n\n"
            + "[tool.poetry.group.test]\ninclude-groups = ['dev']\n\n"
            + "[tool.poetry.group.test.dependencies]\npytest = '*'\n",
            (["pytest", "tox"], []),
            id="cyclic includes",
        ),
        pytest.param(
            "dependency-groups.dev",
            "[tool.poetry.group.dev]\ninclude-groups = ['test']\n\n"
            + "[tool.poetry.group.test.dependencies]\npytest = '*'\n\n"
            + "[dependency-groups]\ndev = ['black']\n",
            (["black", "pytest"], []),
            id="dependency group of a Poetry project",
        ),
        pytest.param(
            "dependency-groups",
            "[tool.poetry.group.dev.dependencies]\ntox = '*'\n\n"
            + "[dependency-groups]\ndev = ['black']\n",
            (["black", "tox"], []),
            id="dependency groups of a Poetry project",
        ),
        pytest.param(
            "dependency-groups.dev",
            "[tool.poetry.group.test.dependencies]\npytest = '*'\n\n"
            + "[dependency-groups]\ndev = ['black', {include-group = 'test'}]\n",
            (["black", "pytest"], []),
            id="dependency group that includes a Poetry group",
        ),
    ],
)
def test_read_toml_poetry_group(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    section: str,
    contents: str,
    want: tuple[list[str], list[str]],
) -> None:
    # arrange
    logger.remove()
    _ = logger.add(caplog.handler, level="WARNING", format="{message}")
    deps_file = tmp_path / "pyproject.toml"
    _ = deps_file.write_text(contents)

    # act
    declared_deps = read_dependencies(
        deps_file=deps_file,
        sections=[section],
    )
    dependencies = [d.name.given for d in declared_deps]

    # assert
    assert (dependencies, caplog.messages) == want


@pytest.mark.parametrize(
    ["section", "contents", "want"],
    [
        pytest.param(
            "tool.pdm.dev-dependencies.test",
            "[tool.pdm.dev-dependencies]\n"
            + 'test = ["pytest", "tox"]\n'
            + 'lint = ["ruff"]\n',
            ["pytest", "tox"],
            id="one pdm group",
        ),
        pytest.param(
            "tool.poetry.dev-dependencies",
            "[tool.poetry.dependencies]\nloguru = '*'\n\n"
            + "[tool.poetry.dev-dependencies]\npytest = '*'\ntox = '*'\n",
            ["pytest", "tox"],
            id="legacy poetry",
        ),
    ],
)
def test_read_toml_dev_dependencies(
    tmp_path: Path, section: str, contents: str, want: list[str]
) -> None:
    # arrange
    deps_file = tmp_path / "pyproject.toml"
    _ = deps_file.write_text(contents)

    # act
    declared_deps = read_dependencies(deps_file=deps_file, sections=[section])
    got = [d.name.given for d in declared_deps]

    # assert
    assert got == want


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
    declared_deps = read_dependencies(
        deps_file=Path("tests/deps_files/Pipfile"),
        sections=sections,
    )
    dependencies = [d.name.given for d in declared_deps]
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
    got = parse_dep_string(dependency_string)
    assert (got.name if got else None) == expected_package


TABLE: dict[str, object] = {
    "project": {"dependencies": ["a"], "optional-dependencies": {"x": ["b"]}},
}


@pytest.mark.parametrize(
    ("dotted_key", "want"),
    [
        pytest.param("project.dependencies", ["a"], id="nested key"),
        pytest.param("project.optional-dependencies.x", ["b"], id="three levels deep"),
        pytest.param("project", TABLE["project"], id="single key"),
    ],
)
def test_get_dotted(dotted_key: str, want: object) -> None:
    # act
    got = get_dotted(TABLE, dotted_key)

    # assert
    assert got == want


@pytest.mark.parametrize(
    ["section", "want"],
    [
        ("project.dependencies", "PEP-621"),
        ("project.optional-dependencies", "PEP-621"),
        ("project.optional-dependencies.dev", "PEP-621"),
        ("dependency-groups", "PEP-735"),
        ("dependency-groups.dev", "PEP-735"),
        ("tool.pdm.dev-dependencies", "PDM"),
        ("tool.pdm.dev-dependencies.dev", "PDM"),
        ("tool.uv.dev-dependencies", "uv"),
        ("tool.poetry.dependencies", "Poetry"),
        ("tool.poetry.dev-dependencies", "Poetry"),
        ("tool.poetry.group", "Poetry"),
        ("tool.poetry.group.dev", "Poetry"),
        ("tool.poetry.group.dev.dependencies", "Poetry"),
        ("packages", "pipenv/Pipfile"),
        ("dev-packages", "pipenv/Pipfile"),
        ("project", None),
        ("project.urls", None),
        ("project.dependencies.dev", None),
        ("dependency-groups.dev.foo", None),
        ("tool.pdm", None),
        ("tool.uv", None),
        ("tool.uv.dev-dependencies.dev", None),
        ("tool.poetry", None),
        ("tool.poetry.scripts", None),
        ("tool.poetry.group.dev.foo", None),
        ("packages.foo", None),
    ],
)
def test_find_toml_format(section: str, want: str | None) -> None:
    # act
    got = find_toml_format(section)

    # assert
    assert got == want


@pytest.mark.parametrize(
    "dotted_key",
    [
        pytest.param("tool.poetry", id="missing key"),
        pytest.param("project.scripts", id="missing nested key"),
        pytest.param("project.dependencies.a", id="key below a list"),
    ],
)
def test_get_dotted_missing(dotted_key: str) -> None:
    # act, assert
    with pytest.raises(KeyError, match=re.escape(dotted_key)):
        _ = get_dotted(TABLE, dotted_key)


def test_non_existing_sections_are_ignored() -> None:
    """Test that non-existing sections are ignored gracefully."""
    declared_deps = read_dependencies(
        deps_file=Path("tests/deps_files/pyproject.pep621.toml"),
        sections=["project.dependencies", "project.optional-dependencies.doesnotexist"],
    )

    dependencies = [d.name.given for d in declared_deps]

    # Should only get dependencies from existing section
    assert dependencies == ["dotty-dict", "loguru", "toml"]


def test_all_non_existing_sections_returns_empty_list() -> None:
    """Test that when all sections are non-existing, an empty list is returned."""
    declared_deps = read_dependencies(
        deps_file=Path("tests/deps_files/pyproject.pep621.toml"),
        sections=[
            "project.optional-dependencies.doesnotexist",
            "project.dependencies.another",
        ],
    )

    dependencies = [d.name.given for d in declared_deps]

    # Should return empty list when no sections exist
    assert dependencies == []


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

    # act
    declared_deps = read_dependencies(deps_file=deps_file, sections=sections)
    got = [d.name.given for d in declared_deps]

    # assert
    assert got == want


@pytest.mark.parametrize(
    ["filename", "contents", "sections", "want"],
    [
        pytest.param(
            "pyproject.toml",
            "[project]\ndependencies = [\n"
            + "  \"a; sys_platform == 'win32'\",\n"
            + '  "b",\n'
            + "  \"numpy; python_version < '3.14'\",\n"
            + "  \"numpy; python_version >= '3.14'\",\n"
            + "  \"c; sys_platform == 'win32'\",\n"
            + '  "C",\n'
            + "]\n",
            ["project.dependencies"],
            ["a", "numpy"],
            id="pep 621",
        ),
        pytest.param(
            "pyproject.toml",
            "[dependency-groups]\n"
            + "dev = [\"a; sys_platform == 'win32'\", \"b\", {include-group = 'x'}]\n",
            ["dependency-groups"],
            ["a"],
            id="pep 735",
        ),
        pytest.param(
            "pyproject.toml",
            "[tool.pdm.dev-dependencies]\n"
            + 'dev = ["a; sys_platform == \'win32\'", "b"]\n',
            ["tool.pdm.dev-dependencies"],
            ["a"],
            id="pdm",
        ),
        pytest.param(
            "pyproject.toml",
            "[tool.uv]\n"
            + 'dev-dependencies = ["a; sys_platform == \'win32\'", "b"]\n'
            + "[dependency-groups]\n"
            + "dev = [\"c; sys_platform == 'win32'\"]\n",
            ["tool.uv.dev-dependencies"],
            ["a"],
            id="uv, without the dev group",
        ),
        pytest.param(
            "requirements.txt",
            "a; sys_platform == 'win32'\nb\n",
            [],
            ["a"],
            id="requirements file",
        ),
        pytest.param(
            "pyproject.toml",
            "[tool.poetry.dependencies]\n"
            + "python = '^3.11'\n"
            + "a = { version = '*', markers = \"sys_platform == 'win32'\" }\n"
            + "b = '*'\n"
            + "c = { version = '*', python = '<3.12' }\n"
            + "d = { version = '*', platform = 'darwin' }\n"
            + "e = [\n"
            + "  { version = '<2', python = '<3.12' },\n"
            + "  { version = '>=2', python = '>=3.12' },\n"
            + "]\n"
            + "f = [{ version = '<2', python = '<3.12' }, { version = '>=2' }]\n"
            + "g = { version = '*', optional = true }\n",
            ["tool.poetry.dependencies"],
            ["a", "c", "d", "e"],
            id="poetry",
        ),
        pytest.param(
            "Pipfile",
            "[packages]\n"
            + "a = { version = '*', markers = \"sys_platform == 'win32'\" }\n"
            + "b = '*'\n"
            + "c = { version = '*', sys_platform = \"== 'win32'\" }\n"
            + "d = { version = '*', index = 'pypi' }\n",
            ["packages"],
            ["a", "c"],
            id="pipfile",
        ),
    ],
)
def test_read_marked(
    tmp_path: Path, filename: str, contents: str, sections: list[str], want: list[str]
) -> None:
    # arrange
    deps_file = tmp_path / filename
    _ = deps_file.write_text(contents)

    # act
    declared_deps = read_dependencies(deps_file=deps_file, sections=sections)
    got = [d.name.given for d in declared_deps if d.marked]

    # assert
    assert got == want
