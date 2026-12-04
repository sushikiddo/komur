import hashlib
import io
import json
import os

import pytest

import updater
from updater import UpdateError, UpdateInfo


@pytest.fixture(autouse=True)
def _installed_version(monkeypatch):
    # Fixtures below describe a v1.2.0 release; pin the "installed" version and
    # platform so tests do not depend on APP_VERSION or the host OS.
    monkeypatch.setattr(updater, "APP_VERSION", "1.1.0")
    monkeypatch.setattr(updater, "_platform", "win32")


ASSET = "Komur-1.2.0-Windows-x64.exe"
EXE = f"https://github.com/sushikiddo/komur/releases/download/v1.2.0/{ASSET}"
SHA = EXE + ".sha256"
HTML = "https://github.com/sushikiddo/komur/releases/tag/v1.2.0"


def release(tag="v1.2.0", **kw):
    d = {
        "tag_name": tag,
        "draft": False,
        "prerelease": False,
        "body": "x" * 900,
        "html_url": HTML,
        "assets": [
            {"name": ASSET, "browser_download_url": EXE, "size": 5},
            {"name": ASSET + ".sha256", "browser_download_url": SHA, "size": 90},
        ],
    }
    d.update(kw)
    return d


def fetch_of(d):
    return lambda url: json.dumps(d).encode()


def test_check_newer_and_notes_truncated():
    info = updater.check_latest(fetch_of(release()))
    assert info is not None
    assert info.version == "1.2.0"
    assert len(info.notes) == 500
    assert info.installer_url == EXE
    assert info.asset_name == ASSET
    assert info.page_url == HTML


def test_check_same_older_draft_prerelease_missing_asset():
    assert updater.check_latest(fetch_of(release("v1.1.0"))) is None
    assert updater.check_latest(fetch_of(release("v1.0.9"))) is None
    assert updater.check_latest(fetch_of(release(draft=True))) is None
    assert updater.check_latest(fetch_of(release(prerelease=True))) is None
    assert updater.check_latest(fetch_of(release(assets=release()["assets"][:1]))) is None
    assert updater.check_latest(fetch_of(release("banana"))) is None


def test_check_network_error_and_bad_host():
    def boom(url):
        raise OSError("down")
    assert updater.check_latest(boom) is None
    bad = release()
    bad["assets"][0]["browser_download_url"] = "https://evil.example/x.exe"
    assert updater.check_latest(fetch_of(bad)) is None


def test_check_mac_without_assets(monkeypatch):
    monkeypatch.setattr(updater, "_platform", "darwin")
    info = updater.check_latest(fetch_of(release(assets=[])))
    assert info is not None
    assert info.version == "1.2.0"
    assert info.installer_url == ""
    assert info.sha256_url == ""
    assert info.asset_name == ""
    assert info.page_url == HTML


def test_check_bad_html_url_falls_back_to_default():
    info = updater.check_latest(fetch_of(release(html_url="https://evil.example/komur")))
    assert info is not None
    assert info.page_url == updater.RELEASES_PAGE
    info_http = updater.check_latest(fetch_of(release(html_url="http://github.com/sushikiddo/komur")))
    assert info_http is not None
    assert info_http.page_url == updater.RELEASES_PAGE


def test_check_windows_rejects_legacy_setup_asset():
    legacy_exe = "https://github.com/sushikiddo/komur/releases/download/v1.2.0/Komur-Setup-1.2.0-x64.exe"
    legacy = release(assets=[
        {"name": "Komur-Setup-1.2.0-x64.exe", "browser_download_url": legacy_exe, "size": 5},
        {"name": "Komur-Setup-1.2.0-x64.exe.sha256", "browser_download_url": legacy_exe + ".sha256", "size": 90},
    ])
    assert updater.check_latest(fetch_of(legacy)) is None


def test_numeric_compare():
    assert updater._is_newer(updater.parse_version("1.10.0"), updater.parse_version("1.9.0"))
    assert not updater._is_newer(updater.parse_version("1.1"), updater.parse_version("1.1.0"))


def test_should_check():
    assert updater.should_check(None, 1000)
    assert not updater.should_check(1000, 1000 + 3600)
    assert updater.should_check(1000, 1000 + 86400)
    assert updater.should_check(5000, 1000)  # saat geri alindi


class Resp(io.BytesIO):
    def __init__(self, data, url, length=None):
        super().__init__(data)
        self._url = url
        self.headers = {"Content-Length": str(len(data) if length is None else length)}

    def geturl(self):
        return self._url


def make_open(payload, sha_text, exe_url=EXE, length=None):
    def op(url, headers, timeout):
        if url == SHA:
            return Resp(sha_text.encode(), SHA)
        return Resp(payload, exe_url, length)
    return op


INFO = UpdateInfo("1.2.0", "", EXE, SHA, 5, page_url=HTML, asset_name=ASSET)


def test_download_ok_uses_asset_name(tmp_path):
    data = b"hello-portable"
    h = hashlib.sha256(data).hexdigest()
    seen = []
    p = updater.download_verified(INFO, tmp_path, lambda a, b: seen.append(a),
                                  make_open(data, f"{h}  {ASSET}\n"))
    assert p == tmp_path / ASSET
    assert p.read_bytes() == data and seen and not list(tmp_path.glob("*.part"))


def test_download_hash_mismatch_deletes(tmp_path):
    with pytest.raises(UpdateError, match="dogrulanamadi"):
        updater.download_verified(INFO, tmp_path, None, make_open(b"abc", "0" * 64))
    assert list(tmp_path.iterdir()) == []


def test_download_rejects_redirect_and_http_and_size(tmp_path):
    h = hashlib.sha256(b"abc").hexdigest()
    with pytest.raises(UpdateError):
        updater.download_verified(INFO, tmp_path, None,
                                  make_open(b"abc", h, exe_url="https://evil.example/a.exe"))
    with pytest.raises(UpdateError):
        updater.download_verified(UpdateInfo("1.2.0", "", "http://github.com/a", SHA, 1, asset_name=ASSET), tmp_path)
    with pytest.raises(UpdateError):
        updater.download_verified(INFO, tmp_path, None,
                                  make_open(b"abc", h, length=updater.MAX_INSTALLER_BYTES + 1))
    assert list(tmp_path.iterdir()) == []


def test_apply_portable_update_versioned_name(tmp_path):
    cur = tmp_path / "Komur-1.1.0-Windows-x64.exe"
    cur.write_bytes(b"old-exe")
    new = tmp_path / "Komur-1.2.0-Windows-x64.exe"
    new.write_bytes(b"new-exe")
    calls = []

    target = updater.apply_portable_update(new, cur, popen=lambda *a, **k: calls.append((a, k)))

    assert target == tmp_path / "Komur-1.2.0-Windows-x64.exe"
    assert target.read_bytes() == b"new-exe"
    assert (tmp_path / "Komur-1.1.0-Windows-x64.exe.old").read_bytes() == b"old-exe"
    assert not cur.exists()
    assert calls == [(([str(target)],), {"close_fds": True})]


def test_apply_portable_update_custom_name_keeps_name(tmp_path):
    cur = tmp_path / "Komur.exe"
    cur.write_bytes(b"old-exe")
    stale_old = tmp_path / "Komur.exe.old"
    stale_old.write_bytes(b"stale")
    new = tmp_path / "Komur-1.2.0-Windows-x64.exe"
    new.write_bytes(b"new-exe")
    calls = []

    target = updater.apply_portable_update(new, cur, popen=lambda *a, **k: calls.append((a, k)))

    assert target == cur
    assert cur.read_bytes() == b"new-exe"
    assert stale_old.read_bytes() == b"old-exe"
    assert not new.exists()
    assert calls == [(([str(cur)],), {"close_fds": True})]


def test_apply_portable_update_rollback_on_replace_error(tmp_path):
    cur = tmp_path / "Komur.exe"
    cur.write_bytes(b"old-exe")
    new = tmp_path / "Komur-1.2.0-Windows-x64.exe"
    new.write_bytes(b"new-exe")
    calls = 0

    def flaky_replace(src, dst):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError("disk full")
        os.replace(src, dst)

    with pytest.raises(UpdateError):
        updater.apply_portable_update(new, cur, popen=lambda *a, **k: None, replace=flaky_replace)

    assert cur.read_bytes() == b"old-exe"
    assert not (tmp_path / "Komur.exe.old").exists()
    assert new.read_bytes() == b"new-exe"


def test_cleanup_old_exe_only_removes_matching(tmp_path):
    cur = tmp_path / "Komur-1.2.0-Windows-x64.exe"
    old_ver = tmp_path / "Komur-1.1.0-Windows-x64.exe.old"
    old_plain = tmp_path / "Komur.exe.old"
    other_old = tmp_path / "other.exe.old"
    notes = tmp_path / "Komur.txt"
    for f in (cur, old_ver, old_plain, other_old, notes):
        f.write_bytes(b"x")

    updater.cleanup_old_exe(cur)

    assert not old_ver.exists()
    assert not old_plain.exists()
    assert cur.exists()
    assert other_old.exists()
    assert notes.exists()
