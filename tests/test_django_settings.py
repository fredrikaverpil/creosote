import logging
from pathlib import Path

import pytest
from loguru import logger

from creosote.django_settings import parse_django_settings
from creosote.models import ParsedCode, UnparsableSource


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
        pytest.param(
            "\ufeffINSTALLED_APPS = ['a']",
            ["a"],
            id="utf8_bom",
        ),
    ],
)
def test_parse_django_settings(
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

    parsed = parse_django_settings(settings_file)

    assert ([imp.name for imp in parsed.imports], parsed.unparsable) == (
        sorted((module,) for module in expected_modules),
        [],
    )


def test_parse_django_settings_file_not_found(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Test parsing a non-existent Django settings file."""
    logger.remove()
    _ = logger.add(caplog.handler, format="{message}")
    non_existent_file = Path("non_existent_settings.py")

    parsed = parse_django_settings(non_existent_file)

    assert parsed == ParsedCode()
    assert f"Django settings file not found: {non_existent_file}" in caplog.text


def test_parse_django_settings_syntax_error(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """A Django settings file that cannot be parsed is unparsable."""
    # arrange
    logger.remove()
    _ = logger.add(caplog.handler, format="{message}")
    settings_file = tmp_path / "settings.py"
    _ = settings_file.write_text("INSTALLED_APPS = [")

    # act
    parsed = parse_django_settings(settings_file)

    # assert
    assert (parsed, caplog.messages) == (
        ParsedCode(
            unparsable=[UnparsableSource(str(settings_file), "'[' was never closed", 1)]
        ),
        [
            f"Parsing Django settings file: {settings_file}",
            f"Syntax error, cannot AST-parse {settings_file}: "
            + "'[' was never closed (settings.py, line 1)",
        ],
    )


def test_parse_django_settings_not_utf8(tmp_path: Path) -> None:
    """Parse a Django settings file in another encoding than UTF-8."""
    # arrange
    settings_file = tmp_path / "settings.py"
    _ = settings_file.write_text(
        "# -*- coding: latin-1 -*-\nCITY = 'Malmö'\nINSTALLED_APPS = ['a']\n",
        encoding="latin-1",
    )

    # act, assert
    # BUG: should read the file and find the module `a`
    with pytest.raises(UnicodeDecodeError):
        _ = parse_django_settings(settings_file)


def test_parse_django_settings_no_apps_found_warning(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Test that a warning is logged if INSTALLED_APPS is not found."""
    logger.remove()
    _ = logger.add(caplog.handler, format="{message}")
    settings_file = tmp_path / "settings.py"
    _ = settings_file.write_text("SECRET_KEY = '123'", encoding="utf-8")

    _ = parse_django_settings(settings_file)

    assert (
        f"Could not find INSTALLED_APPS or MIDDLEWARE in {settings_file}."
        in caplog.text
    )


def test_parse_django_settings_not_a_list_warning(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Test that a warning is logged if INSTALLED_APPS is not a list/tuple."""
    logger.remove()
    _ = logger.add(caplog.handler, format="{message}")
    settings_file = tmp_path / "settings.py"
    _ = settings_file.write_text("INSTALLED_APPS = 'not-a-list'", encoding="utf-8")

    _ = parse_django_settings(settings_file)

    assert (
        f"Could not find INSTALLED_APPS or MIDDLEWARE in {settings_file}."
        in caplog.text
    )
