# Hasil satu ucapan yang diproses pipeline suara SABDA
builtin_interfaces/Time stamp
string transcript        # teks utuh dari faster-whisper
string intent            # antar_dokumen | kembali | berhenti | tidak_dikenal ("" bila tidak diproses NLU)
string tujuan            # asisten_lab | pak_kuasairi | pak_umam | pak_fuad | "" (tidak ada)
string status            # ok | tanpa_kata_panggil | kosong | galat
float32 durasi_audio_s   # panjang ucapan yang dipotong VAD
uint32 latency_asr_ms
uint32 latency_nlu_ms
string raw_nlu           # keluaran mentah LLM (untuk analisis)
