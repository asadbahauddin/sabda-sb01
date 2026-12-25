"""Uji alur pipeline suara tanpa mic: espeak-ng -> WAV -> /voice/uji_file -> /voice/command.

Jalankan voice_node dulu (ros2 launch sabda_voice voice.launch.py), lalu:
    python3 tools/uji_pipeline_suara.py
Suara espeak-ng robotik: uji ini membuktikan alur berjalan, BUKAN mengukur akurasi ASR.
"""
import subprocess
import time
import wave
from pathlib import Path

import rclpy
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile
from std_msgs.msg import Bool, String

from sabda_interfaces.msg import VoiceCommand

DIR = Path.home() / "dl" / "audio" / "espeak"
KALIMAT = [
    ("01_umam", "Sabda, antarkan dokumen ke Pak Umam."),
    ("02_aslab", "Sabda, bawa berkas ini ke asisten lab."),
    ("03_berhenti", "Sabda, berhenti."),
    ("04_kembali", "Sabda, kembali ke tempat semula."),
    ("05_tanpa_panggil", "Antarkan dokumen ke Pak Fuad."),
    ("06_kuasairi", "Sabda, antar surat ke Pak Kuasairi."),
]


def buat_wav(nama, teks):
    f = DIR / f"{nama}.wav"
    subprocess.run(["espeak-ng", "-v", "id", "-s", "150", "-w", str(f), teks], check=True)
    return f


def gabung(keluar, berkas, jeda_s=1.5):
    """Dua kalimat dalam satu file dengan jeda hening: menguji pemotong ucapan."""
    with wave.open(str(berkas[0])) as w:
        par = w.getparams()
    with wave.open(str(keluar), "wb") as o:
        o.setparams(par)
        for i, b in enumerate(berkas):
            with wave.open(str(b)) as w:
                o.writeframes(w.readframes(w.getnframes()))
            if i < len(berkas) - 1:
                o.writeframes(b"\x00" * int(jeda_s * par.framerate) * par.sampwidth * par.nchannels)
    return keluar


class Penguji(Node):
    def __init__(self):
        super().__init__("uji_pipeline_suara")
        self.hasil, self.busy = [], []
        self.pub = self.create_publisher(String, "voice/uji_file", 10)
        self.create_subscription(VoiceCommand, "voice/command", self.hasil.append, 10)
        latched = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self.create_subscription(Bool, "voice_busy", lambda m: self.busy.append((time.time(), m.data)), latched)

    def kirim(self, path, n_hasil, batas_s=60):
        awal = len(self.hasil)
        t0 = time.time()
        self.pub.publish(String(data=str(path)))
        while len(self.hasil) - awal < n_hasil and time.time() - t0 < batas_s:
            rclpy.spin_once(self, timeout_sec=0.1)
        return self.hasil[awal:], time.time() - t0


def main():
    DIR.mkdir(parents=True, exist_ok=True)
    berkas = {n: buat_wav(n, t) for n, t in KALIMAT}
    berkas["07_dua_kalimat"] = gabung(DIR / "07_dua_kalimat.wav", [berkas["03_berhenti"], berkas["01_umam"]])
    harapan = {n: 1 for n in berkas}
    harapan["07_dua_kalimat"] = 2

    rclpy.init()
    node = Penguji()
    t = time.time()
    while node.count_subscribers("voice/uji_file") == 0 and time.time() - t < 10:
        rclpy.spin_once(node, timeout_sec=0.2)
    if node.count_subscribers("voice/uji_file") == 0:
        raise SystemExit("voice_node belum berjalan")

    print(f"{'file':<18} {'status':<19} {'intent':<14} {'tujuan':<13} {'audio':>5} {'ASR':>6} {'NLU':>6} {'total':>6}  transkrip")
    for nama, path in berkas.items():
        res, dt = node.kirim(path, harapan[nama])
        if not res:
            print(f"{nama:<18} (tidak ada hasil dalam batas waktu)")
        for m in res:
            print(f"{nama:<18} {m.status:<19} {m.intent or '-':<14} {m.tujuan or '-':<13} "
                  f"{m.durasi_audio_s:5.1f} {m.latency_asr_ms:6d} {m.latency_nlu_ms:6d} {dt:6.1f}  {m.transcript!r}")
    t = time.time()
    while time.time() - t < 2.0:  # tunggu /voice_busy=false terakhir datang
        rclpy.spin_once(node, timeout_sec=0.1)
    naik = sum(1 for _, v in node.busy if v)
    print(f"/voice_busy: {naik} kali true, nilai terakhir = {node.busy[-1][1] if node.busy else '?'}")
    node.destroy_node()
    rclpy.shutdown()


if __name__ == "__main__":
    main()
