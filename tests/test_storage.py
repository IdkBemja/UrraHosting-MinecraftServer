from pathlib import Path

import pytest

from dashboard.app.services.storage import InstanceStorage, PathTraversalError, StorageError, sanitize_filename


@pytest.fixture
def storage(tmp_path: Path) -> InstanceStorage:
    roots = {
        "server": tmp_path / "server",
        "plugins": tmp_path / "plugins",
    }
    for root in roots.values():
        root.mkdir(parents=True)
    return InstanceStorage(roots=roots, max_upload_bytes=1024 * 1024)


def test_list_dir_empty_when_missing(storage: InstanceStorage):
    assert storage.list_dir("plugins", "does-not-exist") == []


def test_list_dir_returns_entries(storage: InstanceStorage, tmp_path: Path):
    (tmp_path / "plugins" / "a.jar").write_bytes(b"hello")
    entries = storage.list_dir("plugins")
    assert len(entries) == 1
    assert entries[0].name == "a.jar"
    assert entries[0].size == 5


def test_list_dir_hides_symlinks(storage: InstanceStorage, tmp_path: Path):
    target = tmp_path / "outside.txt"
    target.write_text("secret")
    link = tmp_path / "plugins" / "link.txt"
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip("symlinks not supported in this environment")
    entries = storage.list_dir("plugins")
    assert entries == []


def test_resolve_rejects_traversal(storage: InstanceStorage):
    with pytest.raises(PathTraversalError):
        storage.resolve("plugins", "../server/secret.txt")


def test_resolve_rejects_absolute_style_traversal(storage: InstanceStorage):
    with pytest.raises(PathTraversalError):
        storage.resolve("plugins", "../../../../etc/passwd")


def test_resolve_allows_nested_relative_path(storage: InstanceStorage, tmp_path: Path):
    (tmp_path / "plugins" / "nested").mkdir()
    resolved = storage.resolve("plugins", "nested/file.txt")
    assert resolved == (tmp_path / "plugins" / "nested" / "file.txt").resolve()


def test_unknown_category_rejected(storage: InstanceStorage):
    with pytest.raises(StorageError):
        storage.resolve("uploads", "x")


def test_save_upload_writes_file(storage: InstanceStorage, tmp_path: Path):
    import io

    saved = storage.save_upload("plugins", "", "plugin.jar", io.BytesIO(b"data"), 4)
    assert saved.read_bytes() == b"data"


def test_save_upload_rejects_existing_without_overwrite(storage: InstanceStorage, tmp_path: Path):
    import io

    (tmp_path / "plugins" / "plugin.jar").write_bytes(b"old")
    with pytest.raises(StorageError):
        storage.save_upload("plugins", "", "plugin.jar", io.BytesIO(b"new"), 3)


def test_save_upload_overwrite_replaces_content(storage: InstanceStorage, tmp_path: Path):
    import io

    (tmp_path / "plugins" / "plugin.jar").write_bytes(b"old")
    storage.save_upload("plugins", "", "plugin.jar", io.BytesIO(b"newnew"), 6, overwrite=True)
    assert (tmp_path / "plugins" / "plugin.jar").read_bytes() == b"newnew"


def test_save_upload_rejects_oversized_content_length(storage: InstanceStorage):
    import io

    with pytest.raises(StorageError):
        storage.save_upload("plugins", "", "big.jar", io.BytesIO(b"x"), 2 * 1024 * 1024)


def test_save_upload_enforces_quota(tmp_path: Path):
    import io

    roots = {"plugins": tmp_path / "plugins"}
    roots["plugins"].mkdir()
    storage = InstanceStorage(roots=roots, max_upload_bytes=1024, quota_bytes=10)
    with pytest.raises(StorageError):
        storage.save_upload("plugins", "", "a.jar", io.BytesIO(b"x" * 20), 20)


def test_save_upload_path_traversal_in_dir_blocked(storage: InstanceStorage):
    import io

    with pytest.raises(PathTraversalError):
        storage.save_upload("plugins", "../server", "evil.jar", io.BytesIO(b"x"), 1)


def test_delete_removes_file(storage: InstanceStorage, tmp_path: Path):
    (tmp_path / "plugins" / "a.jar").write_bytes(b"x")
    storage.delete("plugins", "a.jar")
    assert not (tmp_path / "plugins" / "a.jar").exists()


def test_delete_refuses_symlink(storage: InstanceStorage, tmp_path: Path):
    target = tmp_path / "secret.txt"
    target.write_text("s")
    link = tmp_path / "plugins" / "link.txt"
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip("symlinks not supported in this environment")
    with pytest.raises(StorageError):
        storage.delete("plugins", "link.txt")
    assert target.exists()


def test_delete_missing_raises(storage: InstanceStorage):
    with pytest.raises(StorageError):
        storage.delete("plugins", "missing.jar")


@pytest.mark.parametrize("name", ["", ".", "..", "  "])
def test_sanitize_filename_rejects_invalid(name):
    with pytest.raises(StorageError):
        sanitize_filename(name)


def test_sanitize_filename_strips_directories():
    assert sanitize_filename("../../evil.jar") == "evil.jar"
    assert sanitize_filename("C:\\Windows\\evil.jar") == "evil.jar"


def test_usage_bytes_sums_files(storage: InstanceStorage, tmp_path: Path):
    (tmp_path / "plugins" / "a.jar").write_bytes(b"12345")
    (tmp_path / "server" / "b.jar").write_bytes(b"1234567890")
    assert storage.usage_bytes() == 15
    assert storage.usage_bytes("plugins") == 5
