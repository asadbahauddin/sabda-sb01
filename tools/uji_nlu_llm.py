"""Uji cepat NLU berbasis LLM (Ollama, Qwen2.5 1.5B Q4_K_M) di Raspberry Pi.

Mengirim beberapa contoh perintah ke API Ollama lokal (127.0.0.1:11434), meminta keluaran JSON
{"intent": ..., "tujuan": ...}, lalu mencetak hasil, waktu respons, dan kecepatan token/s.

Pakai:  python3 tools/uji_nlu_llm.py [--model qwen2.5:1.5b] [--threads N]
"""
import argparse
import json
import time
import urllib.request

SYSTEM = (
    "Kamu modul NLU robot pengantar dokumen. Ubah perintah pengguna menjadi JSON saja dengan kunci "
    '"intent" (salah satu: antar_dokumen, kembali, berhenti, tidak_dikenal) dan "tujuan" '
    "(salah satu: asisten_lab, pak_kuasairi, pak_umam, pak_fuad, atau null)."
)

TESTS = [
    ("tolong antarkan dokumen ini ke ruangan pak umam", "antar_dokumen", "pak_umam"),
    ("bawa berkas ke asisten lab ya", "antar_dokumen", "asisten_lab"),
    ("kirim map ini ke pak fuad", "antar_dokumen", "pak_fuad"),
    ("antar ke pak kuasairi", "antar_dokumen", "pak_kuasairi"),
    ("berhenti sekarang", "berhenti", None),
    ("kembali ke tempat awal", "kembali", None),
    ("hari ini cuacanya cerah", "tidak_dikenal", None),
]


def ask(model: str, text: str, threads: int | None):
    opts = {"temperature": 0}
    if threads:
        opts["num_thread"] = threads
    body = json.dumps({"model": model, "system": SYSTEM, "prompt": text, "format": "json",
                       "stream": False, "options": opts}).encode()
    req = urllib.request.Request("http://127.0.0.1:11434/api/generate", body,
                                 {"Content-Type": "application/json"})
    t = time.time()
    r = json.load(urllib.request.urlopen(req, timeout=300))
    dt = time.time() - t
    tps = r.get("eval_count", 0) / (r.get("eval_duration", 1) / 1e9)
    return r["response"].strip(), dt, tps


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen2.5:1.5b")
    ap.add_argument("--threads", type=int, default=None, help="num_thread Ollama (default: otomatis)")
    a = ap.parse_args()

    t = time.time()
    ask(a.model, "halo", a.threads)                       # pemanasan: memuat model ke RAM
    print(f"muat model + pemanasan: {time.time() - t:.1f} s", flush=True)

    benar = 0
    for text, intent, tujuan in TESTS:
        out, dt, tps = ask(a.model, text, a.threads)
        try:
            d = json.loads(out)
            ok = d.get("intent") == intent and d.get("tujuan") == tujuan
        except ValueError:
            ok = False
        benar += ok
        print(f"{'OK ' if ok else 'X  '} {dt:5.2f} s {tps:5.1f} tok/s | {text!r} -> {out}", flush=True)
    print(f"benar {benar}/{len(TESTS)}", flush=True)


if __name__ == "__main__":
    main()
