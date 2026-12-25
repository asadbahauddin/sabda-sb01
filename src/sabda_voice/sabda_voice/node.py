"""Node pipeline suara SABDA: audio -> Silero VAD -> faster-whisper -> kata panggil -> NLU -> /voice/command.

Topic:
  /voice/uji_file  (std_msgs/String, masuk)   path file audio; dialirkan seperti mic (uji tanpa mic)
  /voice_busy      (std_msgs/Bool, keluar)     true selama inferensi (ASR + NLU) -> robot ditahan
  /voice/command   (sabda_interfaces/VoiceCommand, keluar)

Node harus dijalankan dengan Python dari venv (~/sabda_venv) karena faster-whisper ada di sana.
"""
from __future__ import annotations

import queue
import threading
import time

import numpy as np
import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile
from std_msgs.msg import Bool, String

from sabda_interfaces.msg import VoiceCommand

from . import kata_panggil, nlu
from .asr import ASR, SR, baca_file
from .pemotong import Pemotong

POTONGAN = 512  # 32 ms, sama dengan ukuran jendela Silero VAD


class VoiceNode(Node):
    def __init__(self):
        super().__init__('voice_node')
        p = self.declare_parameter
        self.model_asr = p('model_asr', 'base').value
        self.threads = p('threads', 4).value
        self.wajib_panggil = p('wajib_kata_panggil', True).value
        self.hening_s = p('hening_s', 0.6).value

        latched = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self.pub_busy = self.create_publisher(Bool, 'voice_busy', latched)
        self.pub_cmd = self.create_publisher(VoiceCommand, 'voice/command', 10)
        self.create_subscription(String, 'voice/uji_file', self._uji_file, 10)
        self._busy(False)

        self.get_logger().info(f"Memuat faster-whisper '{self.model_asr}' int8 ...")
        t = time.time()
        self.asr = ASR(self.model_asr, threads=self.threads)
        self.asr.pemanasan()
        self.get_logger().info(f'ASR siap ({time.time() - t:.1f} s). Memanaskan NLU (Ollama) ...')
        t = time.time()
        try:
            nlu.parse('halo', threads=self.threads)
            self.get_logger().info(f'NLU siap ({time.time() - t:.1f} s)')
        except OSError as e:
            self.get_logger().error(f'Ollama tidak bisa dihubungi: {e}')

        self.pemotong = Pemotong(self.asr.vad, hening_s=self.hening_s)
        self.antrean: queue.Queue = queue.Queue()
        self._jalan = True
        self.pekerja = threading.Thread(target=self._kerja, daemon=True)
        self.pekerja.start()
        self.get_logger().info('Pipeline suara siap. Kirim path audio ke /voice/uji_file untuk uji.')

    # ---- masukan audio -------------------------------------------------
    def _uji_file(self, msg: String):
        try:
            audio = baca_file(msg.data)
        except Exception as e:  # noqa: BLE001 - file rusak / tidak ada
            self.get_logger().error(f'Gagal membaca {msg.data}: {e}')
            return
        self.get_logger().info(f'Uji file {msg.data} ({len(audio) / SR:.1f} s)')
        audio = np.concatenate([audio, np.zeros(SR, dtype=np.float32)])  # hening penutup
        for i in range(0, len(audio), POTONGAN):
            self._audio(audio[i:i + POTONGAN])
        for u in self.pemotong.selesaikan():
            self.antrean.put(u)

    def _audio(self, potongan: np.ndarray):
        for u in self.pemotong.masukkan(potongan):
            self.antrean.put(u)

    # ---- inferensi -----------------------------------------------------
    def _busy(self, nilai: bool):
        self.pub_busy.publish(Bool(data=nilai))

    def _kerja(self):
        while self._jalan:
            try:
                ucapan = self.antrean.get(timeout=0.5)
            except queue.Empty:
                continue
            self._busy(True)
            try:
                self._proses(ucapan)
            except Exception as e:  # noqa: BLE001 - jangan sampai thread mati
                self.get_logger().error(f'Galat pipeline: {e}')
                self._terbitkan('', '', '', 'galat', len(ucapan) / SR, 0, 0, str(e))
            finally:
                self._busy(False)

    def _proses(self, ucapan: np.ndarray):
        durasi = len(ucapan) / SR
        teks, t_asr = self.asr.transkripsi(ucapan)
        ms_asr = int(t_asr * 1000)
        if not teks:
            self._terbitkan('', '', '', 'kosong', durasi, ms_asr, 0, '')
            return
        dipanggil, perintah = kata_panggil.pisahkan(teks)
        if self.wajib_panggil and not dipanggil:
            self.get_logger().info(f'Diabaikan (tanpa kata panggil): "{teks}"')
            self._terbitkan(teks, '', '', 'tanpa_kata_panggil', durasi, ms_asr, 0, '')
            return
        hasil = nlu.parse(perintah or teks, threads=self.threads)
        ms_nlu = int(hasil['latency_s'] * 1000)
        self.get_logger().info(f'"{teks}" -> {hasil["intent"]} / {hasil["tujuan"]} '
                               f'(audio {durasi:.1f} s, ASR {ms_asr} ms, NLU {ms_nlu} ms)')
        self._terbitkan(teks, hasil['intent'], hasil['tujuan'] or '', 'ok', durasi,
                        ms_asr, ms_nlu, hasil['raw'])

    def _terbitkan(self, teks, intent, tujuan, status, durasi, ms_asr, ms_nlu, raw):
        m = VoiceCommand()
        m.stamp = self.get_clock().now().to_msg()
        m.transcript, m.intent, m.tujuan, m.status = teks, intent, tujuan, status
        m.durasi_audio_s = float(durasi)
        m.latency_asr_ms, m.latency_nlu_ms, m.raw_nlu = ms_asr, ms_nlu, raw
        self.pub_cmd.publish(m)

    def hentikan(self):
        self._jalan = False
        self.pekerja.join(timeout=2.0)


def main():
    rclpy.init()
    node = VoiceNode()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.hentikan()
        rclpy.try_shutdown()
        node.destroy_node()


if __name__ == '__main__':
    main()
