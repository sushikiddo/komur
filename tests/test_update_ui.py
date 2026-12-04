import time

import update_ui
import updater


class FakeSettings(dict):
    def set(self, key, value):
        self[key] = value


class FakeApp:
    def __init__(self, **settings):
        self.settings = FakeSettings(settings)
        self.said, self.closed = [], False

    def say(self, text, seconds):
        self.said.append(text)

    def close(self):
        self.closed = True


INFO = updater.UpdateInfo("9.9.9", "notlar", "https://github.com/x.exe", "https://github.com/x.exe.sha256", 1024)


def drain(flow, seconds=2):
    deadline = time.monotonic() + seconds
    while flow.busy and time.monotonic() < deadline:
        time.sleep(.01)
    flow.poll(now=0)


def test_manual_check_announces_new_version(monkeypatch):
    monkeypatch.setattr(updater, "check_latest", lambda: INFO)
    app = FakeApp()
    flow = update_ui.UpdateFlow(app, started=0)
    flow.check()
    drain(flow)
    assert flow.info is INFO and "9.9.9" in app.said[-1] and "9.9.9" in flow.status
    assert app.settings["update_last_check"] > 0  # set only after success


def test_silent_startup_check_respects_setting_and_daily_limit(monkeypatch):
    calls = []
    monkeypatch.setattr(updater, "check_latest", lambda: calls.append(1))
    flow = update_ui.UpdateFlow(FakeApp(update_check=False), started=0)
    flow.poll(now=update_ui.STARTUP_DELAY + 1)
    assert not calls and not flow.busy
    flow = update_ui.UpdateFlow(FakeApp(update_last_check=time.time()), started=0)
    flow.poll(now=update_ui.STARTUP_DELAY + 1)
    assert not calls


def test_silent_failure_stays_quiet(monkeypatch):
    def boom():
        raise OSError("offline")
    monkeypatch.setattr(updater, "check_latest", boom)
    app = FakeApp()
    flow = update_ui.UpdateFlow(app, started=0)
    flow.check(silent=True)
    drain(flow)
    assert not app.said and "hatası" in flow.status


def test_install_requires_confirmation_then_swaps_and_closes(monkeypatch, tmp_path):
    exe = tmp_path / "Komur-1.0.0-Windows-x64.exe"
    applied, dests = [], []
    monkeypatch.setattr(update_ui, "_is_frozen_windows", lambda: True)
    monkeypatch.setattr(update_ui.sys, "executable", str(exe))
    monkeypatch.setattr(updater, "download_verified",
                        lambda info, dest: dests.append(dest) or tmp_path / "new.exe")
    monkeypatch.setattr(updater, "apply_portable_update", lambda new, cur: applied.append((new, cur)))
    app = FakeApp()
    flow = update_ui.UpdateFlow(app, started=0)
    flow.info = INFO
    monkeypatch.setattr(update_ui.messagebox, "askyesno", lambda *a: False)
    flow.install()
    assert not flow.busy and not applied
    monkeypatch.setattr(update_ui.messagebox, "askyesno", lambda *a: True)
    flow.install()
    drain(flow)
    assert dests == [tmp_path] and applied == [(tmp_path / "new.exe", str(exe))] and app.closed


def test_failed_swap_reports_and_keeps_running(monkeypatch, tmp_path):
    def fail(new, cur):
        raise updater.UpdateError("yerlestirilemedi")
    monkeypatch.setattr(update_ui, "_is_frozen_windows", lambda: True)
    monkeypatch.setattr(update_ui.sys, "executable", str(tmp_path / "Komur.exe"))
    monkeypatch.setattr(updater, "download_verified", lambda info, dest: tmp_path / "new.exe")
    monkeypatch.setattr(updater, "apply_portable_update", fail)
    monkeypatch.setattr(update_ui.messagebox, "askyesno", lambda *a: True)
    app = FakeApp()
    flow = update_ui.UpdateFlow(app, started=0)
    flow.info = INFO
    flow.install()
    drain(flow)
    assert not app.closed and "yerlestirilemedi" in app.said[-1]


def test_install_outside_frozen_windows_opens_release_page(monkeypatch):
    opened, asked = [], []
    monkeypatch.setattr(update_ui, "_is_frozen_windows", lambda: False)
    monkeypatch.setattr(update_ui.webbrowser, "open", opened.append)
    monkeypatch.setattr(update_ui.messagebox, "askyesno", lambda *a: asked.append(a))
    app = FakeApp()
    flow = update_ui.UpdateFlow(app, started=0)
    flow.info = updater.UpdateInfo("9.9.9", "", "", "", 0,
                                   page_url="https://github.com/sushikiddo/komur/releases/tag/v9.9.9")
    flow.install()
    assert opened == ["https://github.com/sushikiddo/komur/releases/tag/v9.9.9"]
    assert not asked and not flow.busy and not app.closed


def test_failed_check_does_not_suppress_next_days_check(monkeypatch):
    def boom():
        raise OSError("offline")
    monkeypatch.setattr(updater, "check_latest", boom)
    app = FakeApp()
    flow = update_ui.UpdateFlow(app, started=0)
    flow.check(silent=True)
    drain(flow)
    assert "update_last_check" not in app.settings
