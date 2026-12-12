import pytest

from creosote.models import DepName


@pytest.mark.parametrize(
    ["given", "want"],
    [
        ("PyYAML", "pyyaml"),
        ("typing_extensions", "typing-extensions"),
        ("zope.interface", "zope-interface"),
        ("a-_.b", "a-b"),
        (" pyyaml ", "pyyaml"),
    ],
)
def test_dep_name_normalized(given: str, want: str) -> None:
    # act
    got = DepName(given).normalized

    # assert
    assert got == want


@pytest.mark.parametrize(
    ["given", "want"],
    [
        ("PyYAML", "PyYAML"),
        ("typing-extensions", "typing_extensions"),
        ("zope.interface", "zope_interface"),
        (" pyyaml ", "pyyaml"),
    ],
)
def test_dep_name_import_name(given: str, want: str) -> None:
    # act
    got = DepName(given).import_name

    # assert
    assert got == want


@pytest.mark.parametrize(
    ["a", "b", "want"],
    [
        ("PyYAML", "pyyaml", True),
        ("typing_extensions", "typing-extensions", True),
        ("zope.interface", "Zope_Interface", True),
        ("pyyaml", "pyyml", False),
        ("foo-bar", "foobar", False),
    ],
)
def test_dep_name_matching(a: str, b: str, want: bool) -> None:
    # act
    got = (DepName(a) == DepName(b), DepName(a) in {DepName(b)})

    # assert
    assert got == (want, want)


def test_dep_name_not_equal_to_str() -> None:
    # act
    got = DepName("x") == "x"

    # assert
    assert got is False
