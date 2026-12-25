"""Pembungkus faster-whisper + Silero VAD (ONNX bawaan faster-whisper)."""
from __future__ import annotations

import time

import numpy as np
from faster_whisper import WhisperModel
from faster_whisper.audio import decode_audio
from faster_whisper.vad import VadOptions, get_speech_timestamps

SR = 16000

# Prompt awal: memperkenalkan kosakata yang sering salah ditulis Whisper (nama robot & ruangan)
PROMPT_AWAL = ("Sabda, antarkan dokumen ke asisten lab. Sabda, antar berkas ke Pak Kuasairi, "
               "Pak Umam, atau Pak Fuad. Sabda, kembali. Sabda, berhenti.")


class ASR:
    def __init__(self, model: str = "base", threads: int = 4, bahasa: str = "id",
                 beam: int = 1, prompt: str = PROMPT_AWAL):
        self.bahasa, self.beam, self.prompt = bahasa, beam, prompt
        try:  # pakai cache lokal dulu: tanpa ini faster-whisper mengecek HuggingFace dan bisa lambat ~100 s
            self.model = WhisperModel(model, device="cpu", compute_type="int8", cpu_threads=threads,
                                      local_files_only=True)
        except Exception:  # noqa: BLE001 - belum ada di cache: unduh
            self.model = WhisperModel(model, device="cpu", compute_type="int8", cpu_threads=threads)
        self.vad_opsi = VadOptions(min_silence_duration_ms=300, speech_pad_ms=0)

    def vad(self, audio: np.ndarray) -> list:
        return get_speech_timestamps(audio, self.vad_opsi)

    def transkripsi(self, audio: np.ndarray) -> tuple[str, float]:
        """Kembalikan (teks, detik). Audio sudah dipotong VAD, jadi vad_filter dimatikan."""
        t = time.time()
        segmen, _ = self.model.transcribe(audio, language=self.bahasa, beam_size=self.beam,
                                          initial_prompt=self.prompt or None,
                                          condition_on_previous_text=False, vad_filter=False)
        teks = " ".join(s.text.strip() for s in segmen).strip()
        return teks, time.time() - t

    def pemanasan(self):
        """Jalankan model sekali. Tanpa prompt & dengan batas token: audio hening + prompt membuat
        Whisper "mengarang" teks sampai batas token (pemanasan sempat makan ~100 s)."""
        segmen, _ = self.model.transcribe(np.zeros(SR, dtype=np.float32), language=self.bahasa,
                                          beam_size=1, max_new_tokens=4, vad_filter=False,
                                          condition_on_previous_text=False)
        list(segmen)


def baca_file(path: str) -> np.ndarray:
    return decode_audio(path, sampling_rate=SR)
