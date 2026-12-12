import logging
from pathlib import Path

import pytest
from loguru import logger

from creosote.models import DepName
from creosote.parsers import (
    get_excluded_deps_which_are_not_installed,
    get_module_names_from_code,
    get_modules_from_django_settings,
)


def test_get_module_names_from_code_dedupes_in_first_seen_order(
    tmp_path: Path,
) -> None:
    first = tmp_path / "first.py"
    first.write_text("import os\nfrom pathlib import Path\nimport os as o\nimport os\n")
    second = tmp_path / "second.py"
    second.write_text("import sys\nfrom pathlib import Path\nimport os as o\n")

    result = get_module_names_from_code([str(first), str(second)])

    assert [(i.module, i.name, i.alias) for i in result] == [
        ((), ("os",), None),
        (("pathlib",), ("Path",), None),
        ((), ("os",), "o"),
        ((), ("sys",), None),
    ]


@pytest.mark.parametrize(
    ("content", "expected_modules"),
    [
        pytest.param(
            'INSTALLED_APPS = ["django.contrib.admin", "debug_toolbar", "myapp"]',
            ["django", "debug_toolbar", "myapp"],
            id="simple_list",
        ),
        pytest.param(
            'INSTALLED_APPS = ("django.contrib.admin", "debug_toolbar", "myapp",)',
            ["django", "debug_toolbar", "myapp"],
            id="simple_tuple",
        ),
        pytest.param(
            (
                "INSTALLED_APPS = [\n"
                "    'django.contrib.admin',\n"
                "    'django.contrib.auth',\n"
                "    'debug_toolbar.apps.DebugToolbarConfig',\n"
                "]"
            ),
            ["django", "debug_toolbar"],
            id="dotted_paths",
        ),
        pytest.param(
            "INSTALLED_APPS = []",
            [],
            id="empty_list",
        ),
        pytest.param(
            "INSTALLED_APPS = get_apps()",
            [],
            id="dynamic_apps_in_func_call",
        ),
        pytest.param(
            "SECRET_KEY = '123'",
            [],
            id="no_installed_apps",
        ),
        pytest.param(
            "",
            [],
            id="empty_file",
        ),
        pytest.param(
            (
                "if True:\n"
                '    INSTALLED_APPS = ["a"]\n'
                "else:\n"
                '    INSTALLED_APPS = ["b"]\n'
            ),
            ["a", "b"],
            id="multiple_definitions",
        ),
        pytest.param(
            (
                "PREREQ_APPS = ['django.contrib.auth', 'impersonate']\n"
                "PROJECT_APPS = ['ebbs', 'events']\n"
                "INSTALLED_APPS = PREREQ_APPS + PROJECT_APPS"
            ),
            ["django", "impersonate", "ebbs", "events"],
            id="concatenated_lists",
        ),
        pytest.param(
            (
                "MIDDLEWARE = [\n"
                "    'django.middleware.security.SecurityMiddleware',\n"
                "    'whitenoise.middleware.WhiteNoiseMiddleware',\n"
                "]"
            ),
            ["django", "whitenoise"],
            id="middleware_only",
        ),
        pytest.param(
            (
                "INSTALLED_APPS = ['rest_framework']\n"
                "MIDDLEWARE = [\n"
                "    'django.middleware.security.SecurityMiddleware',\n"
                "    'whitenoise.middleware.WhiteNoiseMiddleware',\n"
                "]"
            ),
            ["rest_framework", "django", "whitenoise"],
            id="installed_apps_and_middleware",
        ),
        pytest.param(
            ('A = B\nB = A\nINSTALLED_APPS = ["real_app"] + A'),
            ["real_app"],
            id="circular_reference_with_concat",
        ),
        pytest.param(
            ('A = ["real_app"] + A\nINSTALLED_APPS = A'),
            [],
            id="circular_self_reference",
        ),
        pytest.param(
            "A = B\nB = A\nINSTALLED_APPS = A",
            [],
            id="circular_reference_no_deps",
        ),
        pytest.param(
            "INSTALLED_APPS = ['a']\nINSTALLED_APPS += ['b']",
            ["a", "b"],
            id="augmented_assignment",
        ),
        pytest.param(
            "INSTALLED_APPS = ['a']\nINSTALLED_APPS.append('b')",
            ["a", "b"],
            id="append_method",
        ),
        pytest.param(
            "INSTALLED_APPS = ['a']\nINSTALLED_APPS.extend(['b'])",
            ["a", "b"],
            id="extend_method",
        ),
        pytest.param(
            ("A=['a']\nB=['b']\nC=['c']\nD=['d']\nINSTALLED_APPS=A+B+C+D"),
            ["a", "b", "c", "d"],
            id="deep_concatenation",
        ),
        pytest.param(
            (
                "PREREQ = ['prereq']\n"
                "MORE_APPS = ['more']\n"
                "INSTALLED_APPS = PREREQ + ['inline'] + MORE_APPS"
            ),
            ["prereq", "inline", "more"],
            id="mixed_concatenation",
        ),
        pytest.param(
            (
                "INSTALLED_APPS = ['django']\n"
                "INSTALLED_APPS = INSTALLED_APPS + ['debug_toolbar']"
            ),
            ["django", "debug_toolbar"],
            id="reassignment_no_duplicates",
        ),
        pytest.param(
            (
                "INSTALLED_APPS = ['django', 'rest_framework']\n"
                "INSTALLED_APPS = INSTALLED_APPS + ['debug_toolbar']\n"
                "INSTALLED_APPS += ['silk']"
            ),
            ["django", "rest_framework", "debug_toolbar", "silk"],
            id="multiple_reassignments_no_duplicates",
        ),
        # Order-independence tests: variables can be defined before or after use
        pytest.param(
            ("PREREQ_APPS = ['django']\nINSTALLED_APPS = PREREQ_APPS"),
            ["django"],
            id="variable_defined_before_use",
        ),
        pytest.param(
            ("INSTALLED_APPS = PREREQ_APPS\nPREREQ_APPS = ['django']"),
            ["django"],  # Two-pass resolution handles forward references
            id="variable_defined_after_use",
        ),
        pytest.param(
            ("INSTALLED_APPS = PREREQ_APPS + ['extra']\nPREREQ_APPS = ['django']"),
            ["django", "extra"],  # Two-pass resolution handles forward references
            id="forward_reference_with_concatenation",
        ),
        # Test augmented assignment with variable reference
        pytest.param(
            ("APPS = ['a']\nAPPS += ['b']\nINSTALLED_APPS = APPS"),
            ["a", "b"],
            id="augmented_assignment_then_reference",
        ),
        # Test method calls with variable reference
        pytest.param(
            ("APPS = ['a']\nAPPS.append('b')\nINSTALLED_APPS = APPS"),
            ["a", "b"],
            id="append_method_then_reference",
        ),
        pytest.param(
            ("APPS = ['a']\nAPPS.extend(['b'])\nINSTALLED_APPS = APPS"),
            ["a", "b"],
            id="extend_method_then_reference",
        ),
    ],
)
def test_get_modules_from_django_settings(
    tmp_path: Path,
    content: str,
    expected_modules: list[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Test parsing of a Django settings file for INSTALLED_APPS."""
    # Add caplog handler to logger to fix "I/O operation on closed file"
    # See: https://loguru.readthedocs.io/en/stable/resources/migration.html#replacing-caplog-fixture-from-pytest-for-testing-logs
    logger.remove()
    _ = logger.add(caplog.handler, format="{message}")
    caplog.set_level(logging.INFO)

    settings_file = tmp_path / "settings.py"
    _ = settings_file.write_text(content, encoding="utf-8")

    modules = get_modules_from_django_settings(settings_file)

    assert sorted(modules) == sorted(expected_modules)


def test_get_modules_from_django_settings_file_not_found(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Test parsing a non-existent Django settings file."""
    logger.remove()
    _ = logger.add(caplog.handler, format="{message}")
    non_existent_file = Path("non_existent_settings.py")

    modules = get_modules_from_django_settings(non_existent_file)

    assert modules == []
    assert f"Django settings file not found: {non_existent_file}" in caplog.text


def test_get_modules_from_django_settings_no_apps_found_warning(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Test that a warning is logged if INSTALLED_APPS is not found."""
    logger.remove()
    _ = logger.add(caplog.handler, format="{message}")
    settings_file = tmp_path / "settings.py"
    _ = settings_file.write_text("SECRET_KEY = '123'", encoding="utf-8")

    _ = get_modules_from_django_settings(settings_file)

    assert (
        f"Could not find INSTALLED_APPS or MIDDLEWARE in {settings_file}."
        in caplog.text
    )


def test_get_modules_from_django_settings_not_a_list_warning(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Test that a warning is logged if INSTALLED_APPS is not a list/tuple."""
    logger.remove()
    _ = logger.add(caplog.handler, format="{message}")
    settings_file = tmp_path / "settings.py"
    _ = settings_file.write_text("INSTALLED_APPS = 'not-a-list'", encoding="utf-8")

    _ = get_modules_from_django_settings(settings_file)

    assert (
        f"Could not find INSTALLED_APPS or MIDDLEWARE in {settings_file}."
        in caplog.text
    )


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
        excluded_deps=[DepName(d) for d in excluded_deps], venvs=venvs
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
            venvs=[str(venv1), str(venv2)],
        )
    finally:
        logger.remove(sink_id)

    # assert
    assert (got, warnings) == (
        ["loguru", "yolo"],
        [
            # BUG: should name the venvs lacking each dep:
            # "Excluded dependencies not found in virtual environment:\n"
            # f"  loguru ({venv2})\n"
            # f"  yolo ({venv1}, {venv2})"
            "Excluded dependencies not found in virtual environment: loguru, yolo"
        ],
    )
