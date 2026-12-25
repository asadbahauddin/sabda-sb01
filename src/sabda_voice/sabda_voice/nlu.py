"""NLU perintah suara SABDA dengan Qwen2.5 1.5B (Ollama).

Teks transkrip (keluaran faster-whisper) -> {"intent": ..., "tujuan": ...}.
Empat lapis pengaman:
  1. Prompt sistem + contoh (few-shot) + sinonim tiap ruangan.
  2. Keluaran dikunci JSON schema (enum) lewat `format` Ollama: model tidak bisa menulis nilai di luar daftar.
  3. Validasi di Python: kombinasi yang tidak masuk akal dinormalkan.
  4. Verifikasi tujuan: tujuan pilihan LLM hanya diterima bila namanya benar-benar ada di transkrip
     (pencocokan kata yang toleran salah eja). Robot tidak boleh berangkat ke ruangan yang tidak disebut.
"""
from __future__ import annotations

import json
import re
import time
import urllib.request
from difflib import SequenceMatcher

OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
MODEL = "qwen2.5:1.5b"

INTENTS = ["antar_dokumen", "kembali", "berhenti", "tidak_dikenal"]
TUJUAN = ["asisten_lab", "pak_kuasairi", "pak_umam", "pak_fuad"]

# Kata kunci tiap tujuan (bentuk dasar + variasi salah dengar yang umum dari ASR)
KATA_KUNCI = {
    "asisten_lab": ["asisten", "aslab", "laboratorium", "lab"],
    "pak_kuasairi": ["kuasairi", "kuasari", "kuasiri", "kwasairi"],
    "pak_umam": ["umam", "pakumam"],
    "pak_fuad": ["fuad", "puad", "foad"],
}
AMBANG_MIRIP = 0.75

SCHEMA = {
    "type": "object",
    "properties": {
        "intent": {"type": "string", "enum": INTENTS},
        "tujuan": {"type": ["string", "null"], "enum": TUJUAN + [None]},
    },
    "required": ["intent", "tujuan"],
}

SYSTEM = """Kamu adalah modul pemahaman perintah untuk robot pengantar dokumen di gedung kampus.
Masukan adalah transkrip ucapan bahasa Indonesia (bisa ada salah eja dari pengenalan suara).
Jawab HANYA JSON {"intent": ..., "tujuan": ...}.

intent:
- antar_dokumen : menyuruh robot mengantar/membawa/mengirim dokumen, berkas, map, surat, kertas ke seseorang/ruangan.
- kembali       : menyuruh robot pulang/kembali ke posisi awal/base/tempat semula.
- berhenti      : menyuruh robot berhenti/stop/diam/tunggu/jangan jalan/batal.
- tidak_dikenal : selain itu (sapaan, pertanyaan, obrolan, cuaca, perintah lain).

tujuan (hanya untuk antar_dokumen, selain itu null):
- asisten_lab  : asisten lab, asisten laboratorium, aslab, ruang asisten, lab.
- pak_kuasairi : pak kuasairi (bisa terdengar kuasari, kuasiri, kwasairi).
- pak_umam     : pak umam (bisa terdengar umam, pakumam, pa umam, mam).
- pak_fuad     : pak fuad (bisa terdengar fuad, fu'ad, puad, foad).
Jika antar_dokumen tetapi tujuan tidak disebut atau tidak ada di daftar, tujuan = null."""

FEW_SHOT = [
    ("antarkan surat ini ke pak umam", "antar_dokumen", "pak_umam"),
    ("tolong kirim berkas ke aslab", "antar_dokumen", "asisten_lab"),
    ("bawa map ini ke ruangan pak puad", "antar_dokumen", "pak_fuad"),
    ("antar ke pak kuasari ya", "antar_dokumen", "pak_kuasairi"),
    ("antarkan dokumen ini", "antar_dokumen", None),
    ("bawa surat ke pak budi", "antar_dokumen", None),
    ("stop dulu", "berhenti", None),
    ("pulang ke tempat semula", "kembali", None),
    ("selamat pagi robot", "tidak_dikenal", None),
    ("jam berapa sekarang", "tidak_dikenal", None),
]


def _messages(text: str) -> list:
    msgs = [{"role": "system", "content": SYSTEM}]
    for q, intent, tujuan in FEW_SHOT:
        msgs.append({"role": "user", "content": q})
        msgs.append({"role": "assistant", "content": json.dumps({"intent": intent, "tujuan": tujuan})})
    msgs.append({"role": "user", "content": text})
    return msgs


def validate(d: dict) -> dict:
    """Pastikan hasil selalu salah satu kombinasi yang sah."""
    intent = d.get("intent") if d.get("intent") in INTENTS else "tidak_dikenal"
    tujuan = d.get("tujuan") if d.get("tujuan") in TUJUAN else None
    if intent != "antar_dokumen":
        tujuan = None
    return {"intent": intent, "tujuan": tujuan}


def _kata(text: str) -> list:
    return re.findall(r"[a-z]+", text.lower().replace("'", ""))


def tujuan_disebut(text: str, tujuan: str) -> bool:
    """True bila salah satu kata kunci tujuan muncul di teks (persis atau mirip >= AMBANG_MIRIP)."""
    for w in _kata(text):
        for k in KATA_KUNCI[tujuan]:
            if w == k or (len(k) >= 4 and SequenceMatcher(None, w, k).ratio() >= AMBANG_MIRIP):
                return True
    return False


def parse(text: str, model: str = MODEL, threads: int | None = None, timeout: float = 60.0) -> dict:
    """Kembalikan {"intent", "tujuan", "latency_s", "raw"}."""
    opts = {"temperature": 0}
    if threads:
        opts["num_thread"] = threads
    body = json.dumps({"model": model, "messages": _messages(text), "format": SCHEMA,
                       "stream": False, "keep_alive": "30m", "options": opts}).encode()
    req = urllib.request.Request(OLLAMA_URL, body, {"Content-Type": "application/json"})
    t = time.time()
    r = json.load(urllib.request.urlopen(req, timeout=timeout))
    raw = r["message"]["content"].strip()
    try:
        d = validate(json.loads(raw))
    except ValueError:
        d = {"intent": "tidak_dikenal", "tujuan": None}
    if d["tujuan"] and not tujuan_disebut(text, d["tujuan"]):
        d["tujuan"] = None
    d.update(latency_s=round(time.time() - t, 2), raw=raw)
    return d
