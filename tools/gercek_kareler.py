"""Gerçek Kömür kliplerinden (mavi perde MP4) uygulamanın oynattığı PNG karelerini üretir.

Kaynak: ``assets/gercek-klip/<klip>.mp4`` (Flow'da ``ana.png`` ilk kare, #0000FF perde, 720x1280).
Çıktı: ``assets/gercek/<boyut>/<klip>/001.png`` ve ``assets/gercek/manifest.json``
(git dışı; paketleme ``assets/gercek`` klasörünü alır).

- Mavi perde silinir (komur-video ``tools/komur_clips.py`` ile aynı zincir).
- Bütün klipler aynı ölçekte: oturan Kömür (``bekle``) en çok 270 birim; en geniş/uzun
  klip (gerinmede kalkan kuyruk) de pencereye (260x280) sığacak kadar küçültülür.
- Klip, ``bekle``'deki kedinin orta çizgisine göre simetrik kırpılır: klipler arası
  geçişte kedi yana sıçramaz (yürüme kendi ortasını kullanır, kamera onu izliyor).
- Saydamlık ikili (0/255): Tk yarı saydam kenarı pencere anahtar rengiyle (Windows'ta
  eflatun) karıştırıp saçak yapar. Saf siyah yok: macOS'ta #000000 pencere anahtarı.
- Her boyut ayarı (settings.SIZE_SCALES) için ayrı kareler: Tk resmi ölçekleyemez.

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
SEATED_HEIGHT = 270        # bekle'deki kedinin en fazla boyu (260x280 tuvalde)
MAX_W, MAX_H = 256, 274    # tuvalde sığma sınırı (alttan 4 birim pay)
KEY = "chromakey=0x0000FF:0.28:0.05,despill=type=blue:mix=1:expand=0.3"
ALPHA_CUT = 128

# klip: (başlangıç sn, bitiş sn, döngü başı sn ya da None). Döngülü klipler
# real_renderer.PINGPONG/LOOP içinde; diğerleri bir kez oynar.
CLIPS = {
    "bekle": (0.0, 8.0, 0.0),
    "esneme": (0.75, 5.5, None),
    "gerinme": (0.5, 5.5, None),
    "yalanma": (0.5, 6.25, None),   # pati yalayıp yüz silme
    "uyuma": (0.5, 4.75, 3.0),       # yatar, sonra uyuduğu bölüm ileri-geri
    "yurume": (47 / FPS, 72 / FPS, None),  # sıçramasız yürüme döngüsü
    "oyun": (1.0, 6.0, None),       # pusu, kalkıp havayı patileme, oturma
}
OWN_CENTER = {"yurume"}


def _trim_args(name):
    start, end, _ = CLIPS[name]
    return ["-ss", f"{start:.3f}", "-to", f"{end:.3f}", "-i", str(SRC / f"{name}.mp4")]


BOX_STEP = 4               # kutu, 1/4 çözünürlükteki saydamlık maskesinden hesaplanır


def bbox(name):
    """Klip boyunca kedinin kapladığı en geniş kutu: (x1, y1, x2, y2) tam çözünürlükte."""
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=width,height", "-of", "csv=p=0", str(SRC / f"{name}.mp4")],
        capture_output=True, text=True, check=True,
    )
    full_w, full_h = map(int, probe.stdout.strip().split(","))
    w, h = full_w // BOX_STEP, full_h // BOX_STEP
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", *_trim_args(name), "-vf",
         f"fps={FPS},{KEY},format=yuva444p,alphaextract,scale={w}:{h}:flags=neighbor",
         "-f", "rawvideo", "-pix_fmt", "gray", "-"],
        capture_output=True, check=True,
    ).stdout
    # Her sütun/satır için: herhangi bir karede kedi var mı?
    cols, rows = bytearray(w), bytearray(h)
    for f in range(len(raw) // (w * h)):
        frame = raw[f * w * h:(f + 1) * w * h]
        for y in range(h):
            line = frame[y * w:(y + 1) * w]
            if max(line) > ALPHA_CUT:
                rows[y] = 1
                for x, a in enumerate(line):
                    if a > ALPHA_CUT:
                        cols[x] = 1
    if not any(rows):
        sys.exit(f"{name}: kedi bulunamadı")
    x1, x2 = cols.index(1), w - cols[::-1].index(1)
    y1, y2 = rows.index(1), h - rows[::-1].index(1)
    pad = 2  # kenar payı (1/4 çözünürlükte)
    return (max(0, x1 - pad) * BOX_STEP, max(0, y1 - pad) * BOX_STEP,
            min(w, x2 + pad) * BOX_STEP, min(h, y2 + pad) * BOX_STEP)


def plan_crop(box, center_x):
    """Ortası center_x olan simetrik kırpma kutusu: (x, y, w, h)."""
    x1, y1, x2, y2 = box
    half = max(center_x - x1, x2 - center_x)
    x = int(center_x - half)
    w = int(2 * half) // 2 * 2
    h = (y2 - y1) // 2 * 2
    return x, y1, w, h


def extract(name, crop, height, dst_dir):
    x, y, w, h = crop
    if dst_dir.exists():
        shutil.rmtree(dst_dir)
    dst_dir.mkdir(parents=True)
    vf = (
        f"fps={FPS},{KEY},format=rgba,"
        f"pad=w=max(iw\\,{x + w}):h=ih:x=max(0\\,{-x}):color=0x00000000,"
        f"crop={w}:{h}:{max(x, 0)}:{y},scale=-2:{height}:flags=lanczos,"
        "lutrgb=r='max(val,10)':g='max(val,13)':b='max(val,19)',"
        f"geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='if(gt(alpha(X,Y),{ALPHA_CUT}),255,0)'"
    )
    subprocess.run(["ffmpeg", "-v", "error", *_trim_args(name), "-vf", vf,
                    str(dst_dir / "%03d.png")], check=True)
    return len(list(dst_dir.glob("*.png")))


def main(argv=None):
    # Windows konsolu (cp1252) Türkçe harfleri basamaz; çıktı UTF-8 olsun.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("clips", nargs="*", help="klip adları (boşsa kaynağı olan hepsi)")
    args = ap.parse_args(argv)
    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg bulunamadı")
    names = args.clips or [n for n in CLIPS if (SRC / f"{n}.mp4").is_file()]
    unknown = [n for n in names if n not in CLIPS]
    if unknown:
        sys.exit(f"bilinmeyen klip: {', '.join(unknown)}")
    if not (SRC / "bekle.mp4").is_file():
        sys.exit("bekle.mp4 gerekli: ölçek ondan alınır")

    # Ölçek bütün kliplerden ortak: en sığmayan klibe göre. Böylece klip değişince
    # kedi büyüyüp küçülmez (yalnız bir alt küme üretilse bile aynı kalır).
    available = [n for n in CLIPS if (SRC / f"{n}.mp4").is_file()]
    boxes = {n: bbox(n) for n in available}
    seated = boxes["bekle"]
    seated_cx = (seated[0] + seated[2]) / 2
    crops = {}
    for n, box in boxes.items():
        cx = (box[0] + box[2]) / 2 if n in OWN_CENTER else seated_cx
        crops[n] = plan_crop(box, cx)
    unit = min([SEATED_HEIGHT / (seated[3] - seated[1])]
               + [min(MAX_W / w, MAX_H / h) for _, _, w, h in crops.values()])

    manifest_path = OUT / "manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        manifest = {}
    manifest["fps"] = FPS
    clips = manifest.setdefault("clips", {})
    for name in names:
        crop = crops[name]
        counts = {
            size: extract(name, crop, max(2, round(crop[3] * unit * scale / 2) * 2),
                          OUT / size / name)
            for size, scale in SIZE_SCALES.items()
        }
        start, _, loop_at = CLIPS[name]
        entry = {"frames": min(counts.values())}
        if loop_at is not None:
            entry["loop_from"] = min(entry["frames"] - 1, round((loop_at - start) * FPS))
        clips[name] = entry
        print(f"{name}: {entry['frames']} kare, kırpma {crop}, ölçek {unit:.3f}")
    OUT.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
                             encoding="utf-8")


if __name__ == "__main__":
    main()
