"""Uji akurasi & latensi NLU berbasis LLM (Ollama, Qwen2.5 1.5B Q4_K_M) di Raspberry Pi.

Membandingkan dua versi pada set uji tools/data/nlu_uji.json:
  v1 : prompt sederhana, format "json" bebas (versi awal)
  v2 : tools/nlu_qwen.py (prompt + sinonim + few-shot + JSON schema enum + validasi)

Pakai:  python3 tools/uji_nlu_llm.py [--versi v1 v2] [--threads N] [--csv hasil.csv]
"""
import argparse
import csv
import json
import statistics
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nlu_qwen  # noqa: E402

DATA = Path(__file__).resolve().parent / "data" / "nlu_uji.json"

V1_SYSTEM = (
    "Kamu modul NLU robot pengantar dokumen. Ubah perintah pengguna menjadi JSON saja dengan kunci "
    '"intent" (salah satu: antar_dokumen, kembali, berhenti, tidak_dikenal) dan "tujuan" '
    "(salah satu: asisten_lab, pak_kuasairi, pak_umam, pak_fuad, atau null)."
)


def parse_v1(text, threads=None):
    opts = {"temperature": 0}
    if threads:
        opts["num_thread"] = threads
    body = json.dumps({"model": nlu_qwen.MODEL, "system": V1_SYSTEM, "prompt": text, "format": "json",
                       "stream": False, "keep_alive": "30m", "options": opts}).encode()
    req = urllib.request.Request("http://127.0.0.1:11434/api/generate", body,
                                 {"Content-Type": "application/json"})
    t = time.time()
    r = json.load(urllib.request.urlopen(req, timeout=120))
    raw = r["response"].strip()
    try:
        d = json.loads(raw)
    except ValueError:
        d = {}
    return {"intent": d.get("intent"), "tujuan": d.get("tujuan"),
            "latency_s": round(time.time() - t, 2), "raw": raw}


def run(versi, cases, threads):
    fn = parse_v1 if versi == "v1" else (lambda s, th: nlu_qwen.parse(s, threads=th))
    fn("halo", threads)                                 # pemanasan (model & cache prompt)
    rows, benar, lat = [], 0, []
    for text, intent, tujuan in cases:
        r = fn(text, threads)
        ok = r["intent"] == intent and r["tujuan"] == tujuan
        benar += ok
        lat.append(r["latency_s"])
        rows.append([versi, text, intent, tujuan, r["intent"], r["tujuan"], ok, r["latency_s"]])
        if not ok:
            print(f"  [{versi}] X {text!r}: harap {intent}/{tujuan}, dapat {r['intent']}/{r['tujuan']}",
                  flush=True)
    print(f"[{versi}] benar {benar}/{len(cases)} ({100 * benar / len(cases):.0f}%) | latensi median "
          f"{statistics.median(lat):.2f} s, maks {max(lat):.2f} s", flush=True)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--versi", nargs="+", default=["v1", "v2"], choices=["v1", "v2"])
    ap.add_argument("--threads", type=int, default=None)
    ap.add_argument("--csv", default=None, help="simpan hasil per kalimat ke CSV")
    a = ap.parse_args()
    cases = json.loads(DATA.read_text(encoding="utf-8"))
    rows = []
    for v in a.versi:
        rows += run(v, cases, a.threads)
    if a.csv:
        with open(a.csv, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["versi", "kalimat", "intent_harap", "tujuan_harap", "intent", "tujuan", "benar", "latensi_s"])
            w.writerows(rows)
        print(f"hasil disimpan ke {a.csv}")


if __name__ == "__main__":
    main()
