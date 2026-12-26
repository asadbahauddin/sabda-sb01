"""Buat QR code ruangan tujuan SABDA: PNG per ruangan + lembar cetak A4 (PDF, 2x2).

Isi QR: "SABDA:<id_ruangan>", mis. "SABDA:ruang_pak_umam". ID yang sama dipakai NLU/Nav2.
Jalankan: python tools/buat_qr_ruangan.py   -> docs/qr_ruangan/
"""
from pathlib import Path

import segno
from PIL import Image, ImageDraw, ImageFont

RUANGAN = [
    ("ruang_asisten", "Ruang Asisten"),
    ("ruang_pak_umam", "Ruangan Pak Umam"),
    ("ruang_pak_kusairi", "Ruangan Pak Kusairi"),
    ("ruang_pak_fuad", "Ruangan Pak Fuad"),
]
DPI = 300
MM = DPI / 25.4
QR_MM = 80                      # sisi QR tercetak
OUT = Path(__file__).resolve().parent.parent / "docs" / "qr_ruangan"
FONT = "C:/Windows/Fonts/arialbd.ttf"
FONT_KECIL = "C:/Windows/Fonts/arial.ttf"


def kartu(id_, nama):
    """Satu kartu: judul, QR, isi QR dalam teks kecil. Ukuran 95 x 125 mm."""
    w, h = int(95 * MM), int(125 * MM)
    img = Image.new("RGB", (w, h), "white")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, w - 1, h - 1], outline=(180, 180, 180), width=3)   # garis potong
    f_judul = ImageFont.truetype(FONT, int(7 * MM))
    f_kecil = ImageFont.truetype(FONT_KECIL, int(3.5 * MM))
    d.text((w / 2, 12 * MM), nama, font=f_judul, fill="black", anchor="mm")

    qr = segno.make(f"SABDA:{id_}", error="h")
    modul = qr.symbol_size(scale=1, border=4)[0]
    skala = max(1, round(QR_MM * MM / modul))
    tmp = OUT / f"{id_}.png"
    qr.save(tmp, scale=skala, border=4)
    q = Image.open(tmp).convert("RGB")
    img.paste(q, (int((w - q.width) / 2), int(22 * MM)))
    d.text((w / 2, h - 8 * MM), f"SABDA:{id_}", font=f_kecil, fill=(90, 90, 90), anchor="mm")
    return img


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    kartu_list = [kartu(i, n) for i, n in RUANGAN]
    for (i, _), k in zip(RUANGAN, kartu_list):
        k.save(OUT / f"kartu_{i}.png", dpi=(DPI, DPI))
    a4 = Image.new("RGB", (int(210 * MM), int(297 * MM)), "white")
    kw, kh = kartu_list[0].size
    x0, y0 = int((a4.width - 2 * kw) / 3), int((a4.height - 2 * kh) / 3)
    for n, k in enumerate(kartu_list):
        a4.paste(k, (x0 + (n % 2) * (kw + x0), y0 + (n // 2) * (kh + y0)))
    a4.save(OUT / "qr_ruangan_A4.pdf", resolution=DPI)
    a4.save(OUT / "qr_ruangan_A4.png", dpi=(DPI, DPI))
    print("Tersimpan di", OUT)
    for f in sorted(OUT.iterdir()):
        print(" ", f.name, f.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
