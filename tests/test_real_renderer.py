"""Gerçek Kömür çizicisi: klip seçimi, kare sırası, geri düşme ve Tk çizimi."""
import json
import tkinter as tk
from types import SimpleNamespace

import pytest

import real_renderer
import skins
from renderer import CatRenderer
from real_renderer import RealCatRenderer, clip_for, frame_index, make_renderer


def _write_frames(root, size="normal", clips=(("bekle", 4),)):
    """root/assets/gercek altında 2x3 saydam kareler ve manifest yazar."""
    base = root / "gercek"
    manifest = {"fps": 12, "clips": {}}
    tkroot = tk.Tk()
    try:
        for name, count in clips:
            folder = base / size / name
            folder.mkdir(parents=True, exist_ok=True)
            for i in range(1, count + 1):
                img = tk.PhotoImage(master=tkroot, width=2, height=3)
                img.put("#202020", to=(0, 0, 2, 3))
                img.write(str(folder / f"{i:03d}.png"), format="png")
            manifest["clips"][name] = {"frames": count}
    finally:
        tkroot.destroy()
    (base / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return base


@pytest.fixture
def tkroot():
    root = tk.Tk()
    root.withdraw()
    yield root
    root.destroy()


def test_state_maps_to_classic_cat_clip():
    have = {"bekle", "esneme", "gerinme", "yalanma", "uyuma", "yurume"}
    assert clip_for("yawn", have) == "esneme"
    assert clip_for("stretch", have) == "gerinme"
    assert clip_for("groom", have) == "yalanma"
    assert clip_for("sleep", have) == "uyuma"
    assert clip_for("wander", have) == "yurume"
    assert clip_for("sit", have) == "bekle"
    assert clip_for("bilinmeyen", have) == "bekle"


def test_missing_clip_falls_back_to_bekle():
    assert clip_for("yawn", {"bekle"}) == "bekle"
    assert clip_for("wander", {"bekle"}) == "bekle"


def test_pingpong_loop_never_jumps():
    idx = [frame_index("bekle", 4, i / 12, fps=12) for i in range(10)]
    assert idx == [0, 1, 2, 3, 2, 1, 0, 1, 2, 3]


def test_sleep_lies_down_once_then_breathes_back_and_forth():
    idx = [frame_index("uyuma", 6, i / 12, fps=12, loop_from=3) for i in range(10)]
    assert idx == [0, 1, 2, 3, 4, 5, 4, 3, 4, 5]


def test_one_shot_clip_holds_last_frame():
    assert frame_index("esneme", 4, 0.0, fps=12) == 0
    assert frame_index("esneme", 4, 10.0, fps=12) == 3


def test_walk_loops_forward():
    idx = [frame_index("yurume", 3, i / 12, fps=12) for i in range(5)]
    assert idx == [0, 1, 2, 0, 1]


def test_real_skin_listed_with_label():
    assert skins.REAL_SKIN in skins.skin_order()
    assert "gerçek" in skins.label(skins.REAL_SKIN).lower()


def test_make_renderer_without_frames_draws_vector(tkroot, tmp_path, monkeypatch):
    monkeypatch.setattr(real_renderer, "asset_dir", lambda: tmp_path / "yok")
    canvas = tk.Canvas(tkroot, width=260, height=280)
    r = make_renderer(canvas, 260, 280, skins.REAL_SKIN)
    assert type(r) is CatRenderer
    r2 = make_renderer(canvas, 260, 280, "komur")
    assert type(r2) is CatRenderer


def test_real_renderer_draws_frame_and_effects(tkroot, tmp_path, monkeypatch):
    base = _write_frames(tmp_path, clips=(("bekle", 4), ("esneme", 2)))
    monkeypatch.setattr(real_renderer, "asset_dir", lambda: base)
    canvas = tk.Canvas(tkroot, width=260, height=280)
    r = make_renderer(canvas, 260, 280, skins.REAL_SKIN)
    assert isinstance(r, RealCatRenderer)

    drawn = []
    eo = SimpleNamespace(draw=lambda: drawn.append(1))
    brain = SimpleNamespace(state="sit", facing=1)
    r.draw(brain, 0.0, effect_orchestrator=eo)
    items = canvas.find_withtag(CatRenderer.TAG)
    assert len(items) == 1 and canvas.type(items[0]) == "image"
    assert drawn == [1]
    # Yeni karede eski resim silinir, tek resim kalır.
    brain.state = "yawn"
    r.draw(brain, 0.5)
    assert len(canvas.find_withtag(CatRenderer.TAG)) == 1
    assert r.current_clip == "esneme"


def test_walk_mirrors_when_facing_left(tkroot, tmp_path, monkeypatch):
    base = _write_frames(tmp_path, clips=(("bekle", 2), ("yurume", 2)))
    monkeypatch.setattr(real_renderer, "asset_dir", lambda: base)
    canvas = tk.Canvas(tkroot, width=260, height=280)
    r = make_renderer(canvas, 260, 280, skins.REAL_SKIN)
    r.draw(SimpleNamespace(state="wander", facing=-1), 0.0)
    assert r.current_mirrored is True
    r.draw(SimpleNamespace(state="sit", facing=-1), 0.1)
    assert r.current_mirrored is False
