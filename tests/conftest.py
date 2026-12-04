"""Ortak test ayarları (pytest bu dosyayı otomatik yükler).

Testler çok sayıda DesktopCat (her biri kendi Tk kökü) kurup kapatır. Kapanan
uygulamaların Tk nesneleri çöp toplayıcıyı bekler; toplama bir arka plan iş
parçacığında tetiklenirse tkinter Variable.__del__ Tcl'i yanlış iş parçacığından
çağırır: uyarı, kilitlenme ya da erişim ihlaliyle çökme (ara sıra).
Bu yüzden testlerde etkinlik örneklemesi iş parçacığı açmaz, gerçek PowerShell
medya süreci başlatılmaz ve çöp her testten sonra ana iş parçacığında toplanır.
"""
import gc
import os
import threading
from types import SimpleNamespace

import pytest

import activity_reactions


# Aynı test içinde Kömür'ü kapatıp yeniden açan bu dosya, ana süreçte ara sıra
# balon penceresi yok edilirken Tk içinde erişim ihlaliyle çöker. Kendi sürecinde
# çökmüyor; test_isolated.py onu ayrı bir pytest süreciyle çalıştırır.
ISOLATED_FILES = {"test_v3_integration.py"}
ISOLATED_ENV = "KOMUR_ISOLATED_CHILD"


def pytest_ignore_collect(collection_path, config):
    if collection_path.name in ISOLATED_FILES and os.environ.get(ISOLATED_ENV) != "1":
        return True
    return None


class _InlineThread:
    """Etkinlik örneklemesi (_sample) için: hedefi start() içinde, çağıran iş parçacığında çalıştırır."""

    def __init__(self, target=None, args=(), kwargs=None, daemon=None, **_):
        self._target, self._args, self._kwargs = target, args, kwargs or {}

    def start(self):
        if self._target is not None:
            self._target(*self._args, **self._kwargs)

    def is_alive(self):
        return False

    def join(self, timeout=None):
        return None


def _thread_factory(*args, **kwargs):
    target = kwargs.get("target")
    if getattr(target, "__name__", "") == "_sample":
        return _InlineThread(*args, **kwargs)
    return threading.Thread(*args, **kwargs)


def _no_media_process():
    raise OSError("testlerde medya oturumu süreci başlatılmaz")


@pytest.fixture(autouse=True)
def _no_background_activity_threads(monkeypatch):
    # Yalnız bu modülün gördüğü "threading" adı değişir; ortak threading modülüne dokunulmaz.
    monkeypatch.setattr(activity_reactions, "threading", SimpleNamespace(Thread=_thread_factory))
    monkeypatch.setattr(activity_reactions.MediaSessionClient, "_default_popen",
                        staticmethod(_no_media_process))
    yield
    gc.collect()
