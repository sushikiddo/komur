"""Gerçek Kömür kliplerinden (saydam VP9 WebM) uygulamanın oynattığı PNG karelerini üretir.

Kaynak: ``assets/gercek-klip/<klip>.webm`` (mavi perdesi silinmiş klipler).
Çıktı: ``assets/gercek/<boyut>/<klip>/001.png`` ve ``assets/gercek/manifest.json``
(git dışı; paketleme ``assets/gercek`` klasörünü alır).

Kareler:
- Her boyut ayarı (settings.SIZE_SCALES) için ayrı yükseklik: Tk resmi ölçekleyemez.
- Saydamlık ikili (0/255): Tk yarı saydam kenarı pencere anahtar rengiyle (Windows'ta
  eflatun) karıştırıp saçak yapar.
- Saf siyah yok: macOS'ta #000000 pencere anahtarıdır, kedinin siyahında delik açar.

Kullanım: python tools/gercek_kareler.py [klip ...]   (ffmpeg PATH'te olmalı)
"""
import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from settings import SIZE_SCALES  # noqa: E402

SRC = ROOT / "assets" / "gercek-klip"
OUT = ROOT / "assets" / "gercek"
FPS = 12
BASE_HEIGHT = 270          # 280'lik tuvalde alttan 4 birim pay bırakır
ALPHA_CUT = 128


def frame_filter(height):
    return (
        f"fps={FPS},scale=-2:{height}:flags=lanczos,format=rgba,"
        "lutrgb=r='max(val,10)':g='max(val,13)':b='max(val,19)',"
        f"geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='if(gt(alpha(X,Y),{ALPHA_CUT}),255,0)'"
    )


def extract(src, dst_dir, height):
    if dst_dir.exists():
        shutil.rmtree(dst_dir)
    dst_dir.mkdir(parents=True)
    subprocess.run(
        ["ffmpeg", "-v", "error", "-c:v", "libvpx-vp9", "-i", str(src),
         "-vf", frame_filter(height), str(dst_dir / "%03d.png")],
        check=True,
    )
    return len(list(dst_dir.glob("*.png")))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("clips", nargs="*", help="klip adları (boşsa hepsi)")
    args = ap.parse_args(argv)
    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg bulunamadı")
    names = args.clips or sorted(p.stem for p in SRC.glob("*.webm"))
    if not names:
        sys.exit(f"{SRC} içinde klip yok")

    manifest_path = OUT / "manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        manifest = {}
    manifest["fps"] = FPS
    clips = manifest.setdefault("clips", {})
    for name in names:
        src = SRC / f"{name}.webm"
        if not src.is_file():
            sys.exit(f"klip yok: {src}")
        counts = {
            size: extract(src, OUT / size / name, round(BASE_HEIGHT * scale / 2) * 2)
            for size, scale in SIZE_SCALES.items()
        }
        frames = min(counts.values())
        clips[name] = {"frames": frames}
        print(f"{name}: {frames} kare x {len(counts)} boyut")
    OUT.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
                             encoding="utf-8")


if __name__ == "__main__":
    main()
