"""Uji faster-whisper + Silero VAD (bawaan faster-whisper, ONNX) pada file audio.

Pemakaian:  ~/sabda_venv/bin/python uji_whisper.py <file_audio> [--bahasa id] [--model base]
Mencatat waktu muat model, durasi audio, waktu transkripsi, RTF (waktu/durasi),
dan bagian ucapan yang dideteksi VAD.
"""
import argparse
import time

from faster_whisper import WhisperModel
from faster_whisper.audio import decode_audio
from faster_whisper.vad import VadOptions, get_speech_timestamps

SR = 16000


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("audio")
    ap.add_argument("--model", default="base")
    ap.add_argument("--bahasa", default="id")
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--ulang", type=int, default=2, help="jumlah transkripsi (yang pertama = pemanasan)")
    a = ap.parse_args()

    audio = decode_audio(a.audio, sampling_rate=SR)
    durasi = len(audio) / SR

    vad = VadOptions(min_silence_duration_ms=500)
    t = time.time()
    seg = get_speech_timestamps(audio, vad)
    t_vad = time.time() - t
    ucapan = sum(s["end"] - s["start"] for s in seg) / SR
    print(f"Audio {durasi:.2f} s | VAD {t_vad * 1000:.0f} ms: {len(seg)} bagian ucapan, total {ucapan:.2f} s")

    t = time.time()
    model = WhisperModel(a.model, device="cpu", compute_type="int8", cpu_threads=a.threads)
    print(f"Muat model '{a.model}' int8: {time.time() - t:.1f} s")

    for i in range(a.ulang):
        t = time.time()
        segments, info = model.transcribe(audio, language=a.bahasa, beam_size=1,
                                          vad_filter=True, vad_parameters=vad)
        teks = " ".join(s.text.strip() for s in segments)  # generator: dekode terjadi di sini
        dt = time.time() - t
        label = "pemanasan" if i == 0 and a.ulang > 1 else "ukur"
        print(f"[{label}] {dt:.2f} s, RTF {dt / durasi:.2f} | bahasa={info.language} | {teks!r}")


if __name__ == "__main__":
    main()
