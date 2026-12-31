---
name: verify
description: Kömür kedisinde ya da masaüstü uygulamasında bir değişikliği doğrula. Hareket, geçiş, görünüm ya da davranış değiştiyse ve "bitti", "düzeldi" demeden önce kullan.
---

# Kömür'ü doğrula

Önce `docs/DESIGN.md` içindeki ilkeleri ve kabul ölçütünü oku.

## Kedinin hareketi
Hareket denemesi `~/komur-godot` klasöründedir (Windows).
1. `proje/kos.py` sahneyi koşar, `proje/olc.py` geçişleri ölçer. Sonuç `cikti/<kapı>/rapor.txt`.
2. Her geçişin ardışık kare tablosunu aç ve büyük boyda bak: pati, bilek, omuz, ağırlık.
3. Eşikleri gevşetme. Ölçüyü değiştirirsen eski ve yeni sonucu yan yana yaz.

## Uygulama
1. `CLAUDE.md` içindeki test komutunu çalıştır; bütün takım geçmeli.
2. Uygulamayı aç, değişen davranışı kendin tetikle. Görünen pencere yalnız ikinci ekranda açılır.
3. Fareyi, odağı ve sesi kullanıcıdan alma.

Tutmazsa en fazla dört düzeltme turu yap, sonra dur ve durumu dürüstçe yaz: ne geçti, ne geçmedi, neye bakılmadı.
