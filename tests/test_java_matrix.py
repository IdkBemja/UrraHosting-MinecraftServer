import pytest

from config.java_matrix import UnsupportedJavaError, required_java_version, resolve


@pytest.mark.parametrize(
    "version,expected",
    [
        ("1.8.9", "8"),
        ("1.12.2", "8"),
        ("1.16.5", "8"),
        ("1.17", "16"),
        ("1.17.1", "16"),
        ("1.18", "17"),
        ("1.18.2", "17"),
        ("1.20.4", "17"),
        ("1.20.5", "21"),
        ("1.21.1", "21"),
        ("1.21", "21"),
    ],
)
def test_required_java_version_matrix(version, expected):
    assert required_java_version(version) == expected


def test_resolve_auto_uses_matrix():
    assert resolve("1.20.4", "auto") == ("17", None)
    assert resolve("1.20.5", "auto") == ("21", None)


def test_resolve_matching_override_ok_no_warning():
    resolved, warning = resolve("1.20.4", "17")
    assert resolved == "17"
    assert warning is None


def test_resolve_mismatched_override_is_honored_with_warning():
    resolved, warning = resolve("1.20.5", "8")
    assert resolved == "8"
    assert warning is not None
    assert "Java 21" in warning


def test_resolve_unsupported_java_version_raises():
    with pytest.raises(UnsupportedJavaError):
        resolve("1.20.5", "11")


def test_resolve_java_25_override_supported():
    resolved, warning = resolve("1.21.4", "25")
    assert resolved == "25"
    assert warning is not None
