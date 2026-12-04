"""Gerçek Kömür: çizim yerine gerçek kedinin saydam PNG karelerini oynatır.

Kareler ``assets/gercek/<boyut>/<klip>/001.png`` altında, ``tools/gercek_kareler.py``
mavi perde kliplerinden üretir. ``renderer.py`` özgün kalır; bu sınıf yalnız
``draw`` adımını değiştirir, gerisini (palet, efekt bağlantısı, retro anahtarı)
``CatRenderer``'dan devralır. Kare yoksa ya da okunamazsa çizim Kömür'e düşer.
"""
import json
import logging
import math
import sys
import tkinter as tk
from pathlib import Path

import skins
from renderer import CatRenderer
from settings import SIZE_SCALES

# Durum -> klip. Klip yoksa "bekle" oynar.
STATE_CLIP = {
    "yawn": "esneme",
    "stretch": "gerinme",
    "groom": "yalanma",
    "sleep": "uyuma",
    "wander": "yurume",
    "follow": "yurume",
    "play": "oyun",
    "laser_chase": "oyun",
    "roll": "oyun",
}
BASE_CLIP = "bekle"
PINGPONG = frozenset({"bekle", "uyuma"})    # ileri-geri: döngüde sıçrama olmaz
LOOP = frozenset({"yurume", "oyun"})        # ileri döngü
MIRROR = frozenset({"yurume"})              # yürürken gittiği yöne bakar
BOTTOM_MARGIN = 4.0                         # mantıksal piksel; çizim Kömür'ün zeminine yakın


def asset_dir():
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / "assets" / "gercek"


def clip_for(state, available):
    clip = STATE_CLIP.get(state, BASE_CLIP)
    return clip if clip in available else BASE_CLIP


def frame_index(clip, count, elapsed, fps, loop_from=0):
    """Klibin ``elapsed`` saniyesindeki kare sırası (0 tabanlı).

    İleri-geri kliplerde önce ``loop_from``'a kadar bir kez oynar (uyuma: yatma),
    sonra [loop_from, son] aralığında ileri-geri döner.
    """
    if count <= 1:
        return 0
    n = max(0, int(elapsed * fps + 1e-6))
    if clip in PINGPONG:
        start = max(0, min(int(loop_from), count - 1))
        if n < start:
            return n
        span = count - 1 - start
        if span <= 0:
            return start
        k = (n - start) % (2 * span)
        return start + (k if k <= span else 2 * span - k)
    if clip in LOOP:
        return n % count
    return min(n, count - 1)


def size_for(width, height):
    """Tuvale sığan en büyük kare boyutunun adı (settings.SIZE_SCALES anahtarı)."""
    scale = min(width / 260, height / 280)
    fitting = [k for k, v in SIZE_SCALES.items() if v <= scale + 1e-6]
    if not fitting:
        return min(SIZE_SCALES, key=SIZE_SCALES.get)
    return max(fitting, key=SIZE_SCALES.get)


def _load_manifest(size):
    """(fps, {klip: kare sayısı}, {klip: döngü başı}) ya da kare yoksa None."""
    base = asset_dir()
    try:
        data = json.loads((base / "manifest.json").read_text(encoding="utf-8"))
        fps = float(data.get("fps", 12))
        counts = {
            name: int(info["frames"])
            for name, info in data.get("clips", {}).items()
            if int(info.get("frames", 0)) > 0 and (base / size / name / "001.png").is_file()
        }
        loops = {name: int(data["clips"][name].get("loop_from", 0)) for name in counts}
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return None
    if BASE_CLIP not in counts or fps <= 0:
        return None
    return fps, counts, loops


def make_renderer(canvas, width, height, skin):
    """Kostüme göre çizici: gerçek Kömür (kareler varsa) ya da çizim Kömür."""
    if skin == skins.REAL_SKIN:
        size = size_for(width, height)
        found = _load_manifest(size)
        if found is not None:
            fps, counts, loops = found
            return skins.apply_skin(
                RealCatRenderer(canvas, width, height, asset_dir() / size, fps, counts, loops),
                skin)
        logging.info("Gerçek Kömür kareleri bulunamadı; çizim Kömür kullanılıyor")
    return skins.apply_skin(CatRenderer(canvas, width, height), skin)


def is_real(renderer):
    return isinstance(renderer, RealCatRenderer)


class RealCatRenderer(CatRenderer):
    def __init__(self, canvas, width, height, frames_dir, fps, counts, loops=None):
        super().__init__(canvas, width, height)
        self._dir = Path(frames_dir)
        self._fps = fps
        self._counts = dict(counts)
        self._loops = dict(loops or {})
        self._cache = {}
        self._broken = False
        self.current_clip = None
        self.current_mirrored = False
        self._clip_start = 0.0

    def _frame(self, clip, idx, mirrored):
        key = (clip, idx, mirrored)
        img = self._cache.get(key)
        if img is None:
            if mirrored:
                src = self._frame(clip, idx, False)
                img = tk.PhotoImage(master=self.canvas)
                self.canvas.tk.call(img, "copy", src, "-subsample", -1, 1)
            else:
                path = self._dir / clip / f"{idx + 1:03d}.png"
                img = tk.PhotoImage(master=self.canvas, file=str(path))
            self._cache[key] = img
        return img

    def _switch_clip(self, clip, t):
        self.current_clip = clip
        self._clip_start = t
        keep = {clip, BASE_CLIP}
        self._cache = {k: v for k, v in self._cache.items() if k[0] in keep}

    def draw(self, brain, animation_time, message="", effect_orchestrator=None,
             draw_bubble=False, accessory=None, time_of_day=None):
        if self._broken:
            return super().draw(brain, animation_time, message, effect_orchestrator,
                                draw_bubble, accessory, time_of_day)
        raw = getattr(brain, "state", "sit")
        state = str(getattr(raw, "value", raw)).lower()
        try:
            t = float(animation_time)
        except (TypeError, ValueError):
            t = 0.0
        if not math.isfinite(t):
            t = 0.0
        try:
            facing = float(getattr(brain, "facing", 1))
        except (TypeError, ValueError):
            facing = 1.0

        clip = clip_for(state, self._counts)
        if clip != self.current_clip or t < self._clip_start:
            self._switch_clip(clip, t)
        mirrored = facing < 0 and clip in MIRROR
        idx = frame_index(clip, self._counts[clip], t - self._clip_start, self._fps,
                          self._loops.get(clip, 0))
        try:
            img = self._frame(clip, idx, mirrored)
        except tk.TclError:
            logging.warning("Gerçek Kömür karesi okunamadı; çizime dönülüyor", exc_info=True)
            self._broken = True
            self._cache.clear()
            return super().draw(brain, animation_time, message, effect_orchestrator,
                                draw_bubble, accessory, time_of_day)
        self.current_mirrored = mirrored

        self.canvas.delete(self.TAG)
        self.canvas.create_image(self.width / 2, self.height - BOTTOM_MARGIN * self.scale,
                                 image=img, anchor="s", tags=self.TAG)
        if effect_orchestrator is not None:
            self.effect_orchestrator = effect_orchestrator
        if self.effect_orchestrator is not None:
            self.effect_orchestrator.draw()
