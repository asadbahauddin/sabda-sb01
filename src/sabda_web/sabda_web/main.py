"""Web uji & kalibrasi SABDA: FastAPI + rclpy, port 8080.

Password diambil dari variabel lingkungan SABDA_WEB_PASSWORD, atau dari file
~/.config/sabda_web/password (satu baris, chmod 600). Tanpa password, server menolak start.
"""
import asyncio
import hmac
import json
import os
import secrets
import subprocess
import threading
import time
from pathlib import Path

import rclpy
import uvicorn
from rclpy.signals import SignalHandlerOptions
from ament_index_python.packages import get_package_share_directory
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, StreamingResponse

from sabda_web.audio import STEP_PCT, Speaker
from sabda_web.aki_sesi import SesiAki, boot_id, uptime_s
from sabda_web.battery_guard import BatteryGuard
from sabda_web.camera import Camera
from sabda_web.jaringan import BACA_S, Jaringan
from sabda_web.gerak import GERAK, GerakTerukur, Kalibrasi, Opsi, tanda_dari_uji
from sabda_web.ros_gateway import RosGateway
from sabda_web.servo import CHANNELS, ServoPCA9685
from sabda_web.sysmon import SysMon

SESSION_COOKIE = 'sabda_session'
SESSION_TTL_S = 12 * 3600
PUSH_HZ = 5.0
NO_CACHE = {'Cache-Control': 'no-cache'}   # browser selalu cek versi baru (web sering diperbarui)
WEB_DIR = Path(get_package_share_directory('sabda_web')) / 'web'
# Izin reboot/poweroff untuk user asad diberikan lewat polkit:
# /etc/polkit-1/rules.d/50-sabda-power.rules (salinan di repo: pi/etc/polkit-1/rules.d/)
POWER_CMD = {'reboot': ['systemctl', 'reboot'], 'shutdown': ['systemctl', 'poweroff']}
POWER_CAN = {'reboot': 'CanReboot', 'shutdown': 'CanPowerOff'}


def power_allowed(action: str) -> bool:
    """Tanya logind apakah user ini boleh reboot/poweroff tanpa password ('yes')."""
    r = subprocess.run(['busctl', 'call', 'org.freedesktop.login1', '/org/freedesktop/login1',
                        'org.freedesktop.login1.Manager', POWER_CAN[action]],
                       capture_output=True, text=True, timeout=5)
    return r.returncode == 0 and r.stdout.strip() == 's "yes"'
POWER_DELAY_S = 1.5          # beri waktu jawaban HTTP sampai ke browser
DEADMAN_S = 0.5              # uji motor: tanpa perintah baru selama ini -> motor 0
CONTROL_HOLD_S = 1.0         # satu pengendali motor; perangkat lain ditolak selama ini
KAL_PATH = Path.home() / '.config' / 'sabda' / 'kalibrasi.json'
AUDIO_PATH = Path.home() / '.config' / 'sabda' / 'audio.json'
LOG_GERAK = Path.home() / '.local' / 'share' / 'sabda' / 'gerak_terukur.csv'
GERAK_HZ = 25.0
CEK_ARAH_PM, CEK_ARAH_S = 150, 0.6       # pulsa "Cek arah"
BATT_BASI_S = 2.0                        # data aki lebih tua dari ini -> dianggap tidak ada
ENC_BASI_S = 0.3                         # encoder lebih tua dari ini -> gerak terukur dibatalkan


def load_password() -> str:
    pw = os.environ.get('SABDA_WEB_PASSWORD')
    if pw:
        return pw
    f = Path.home() / '.config' / 'sabda_web' / 'password'
    if f.exists():
        return f.read_text().strip()
    raise SystemExit(f'Password web belum diatur: buat {f} (chmod 600) atau set SABDA_WEB_PASSWORD')


def create_app(gw: RosGateway, password: str, servo: ServoPCA9685, motor_max_pm: int,
               speaker: Speaker, guard: BatteryGuard, camera: Camera, sesi: SesiAki) -> FastAPI:
    app = FastAPI(title='SABDA web', docs_url=None, redoc_url=None, openapi_url=None)
    sessions: dict = {}
    sysmon = SysMon()

    def valid(token):
        exp = sessions.get(token or '')
        if exp and exp > time.time():
            return True
        sessions.pop(token or '', None)
        return False

    @app.get('/')
    async def index(request: Request):
        if not valid(request.cookies.get(SESSION_COOKIE)):
            return RedirectResponse('/login')
        return FileResponse(WEB_DIR / 'index.html', headers=NO_CACHE)

    @app.get('/login')
    async def login_page():
        return FileResponse(WEB_DIR / 'login.html', headers=NO_CACHE)

    @app.get('/static/{name}')
    async def static(name: str):
        f = (WEB_DIR / name).resolve()
        if f.parent != WEB_DIR.resolve() or not f.is_file():
            return JSONResponse({'error': 'tidak ada'}, status_code=404)
        return FileResponse(f, headers=NO_CACHE)

    @app.post('/api/login')
    async def login(request: Request):
        try:
            body = await request.json()
        except ValueError:
            body = {}
        if not hmac.compare_digest(str(body.get('password', '')).encode(), password.encode()):
            await asyncio.sleep(1.0)                    # perlambat tebak-tebakan
            return JSONResponse({'ok': False, 'error': 'Password salah'}, status_code=401)
        token = secrets.token_urlsafe(32)
        sessions[token] = time.time() + SESSION_TTL_S
        r = JSONResponse({'ok': True})
        r.set_cookie(SESSION_COOKIE, token, max_age=SESSION_TTL_S, httponly=True, samesite='strict')
        return r

    @app.post('/api/logout')
    async def logout(request: Request):
        sessions.pop(request.cookies.get(SESSION_COOKIE, ''), None)
        r = JSONResponse({'ok': True})
        r.delete_cookie(SESSION_COOKIE)
        return r

    @app.get('/api/camera.mjpg')
    async def camera_stream(request: Request):
        if not valid(request.cookies.get(SESSION_COOKIE)):
            return JSONResponse({'ok': False, 'error': 'Belum login'}, status_code=401)

        async def gen():
            camera.open_viewer()
            last = -1
            try:
                while not await request.is_disconnected():
                    seq, jpg = camera.frame()
                    if jpg is not None and seq != last:
                        last = seq
                        yield (b'--frame\r\nContent-Type: image/jpeg\r\nContent-Length: '
                               + str(len(jpg)).encode() + b'\r\n\r\n' + jpg + b'\r\n')
                    await asyncio.sleep(0.03)
            finally:
                camera.close_viewer()

        return StreamingResponse(gen(), media_type='multipart/x-mixed-replace; boundary=frame',
                                 headers={'Cache-Control': 'no-store'})

    @app.post('/api/system/{action}')
    async def system_power(action: str, request: Request):
        log = gw.get_logger()
        if not valid(request.cookies.get(SESSION_COOKIE)):
            log.warn(f'Permintaan {action} ditolak: belum login ({request.client.host})')
            return JSONResponse({'ok': False, 'error': 'Belum login'}, status_code=401)
        if action not in POWER_CMD:
            return JSONResponse({'ok': False, 'error': 'Aksi tidak dikenal'}, status_code=404)
        if not await asyncio.to_thread(power_allowed, action):
            log.error(f'Permintaan {action} ditolak: izin polkit tidak ada')
            return JSONResponse({'ok': False, 'error': 'Izin polkit belum ada di Pi'}, status_code=403)
        if action == 'shutdown':
            gw.estop()       # STM32 ikut di-reset saat robot dinyalakan ulang
        # restart: heartbeat berhenti -> failsafe firmware 200 ms menghentikan motor

        def run():
            r = subprocess.run(POWER_CMD[action], capture_output=True, text=True)
            if r.returncode != 0:
                gw.get_logger().error(f'{action} gagal: {r.stderr.strip()}')

        gw.get_logger().warn(f'Permintaan {action} dari web ({request.client.host})')
        asyncio.get_running_loop().call_later(POWER_DELAY_S, threading.Thread(target=run, daemon=True).start)
        return JSONResponse({'ok': True, 'action': action})

    # ------------------------------------------------- penjaga aki (shutdown otomatis)
    batt = {'pct': None, 'info': ''}

    async def battery_loop():
        log = gw.get_logger()
        while True:
            await asyncio.sleep(1.0)
            data, age = gw.battery()
            fresh = data is not None and age < BATT_BASI_S
            batt.update(pct=data['pct'] if fresh else None, info=data['info'] if fresh else '')
            now = time.monotonic()
            guard.feed(now, data['v'] if fresh else None)
            sesi.feed(guard.avg, motor['moving'] or g['obj'] is not None, uptime_s(), time.time())
            if guard.should_shutdown(now):
                sesi.tutup('shutdown_aki', uptime_s(), time.time())
                log.error(f'Aki kritis: rata-rata {guard.avg:.2f} V < {guard.crit_v} V selama '
                          f'{guard.hold_s:.0f} s -> Pi dimatikan')
                gw.estop()
                if not await asyncio.to_thread(power_allowed, 'shutdown'):
                    log.error('Shutdown otomatis gagal: izin polkit tidak ada')
                    continue
                r = await asyncio.to_thread(subprocess.run, POWER_CMD['shutdown'],
                                            capture_output=True, text=True)
                if r.returncode != 0:
                    log.error(f'Shutdown otomatis gagal: {r.stderr.strip()}')

    # ---------------------------------------------------------- konektivitas
    net = Jaringan()
    net_lock = asyncio.Lock()          # satu operasi pembantu WiFi pada satu waktu

    async def net_loop():
        await asyncio.to_thread(net.muat_tersimpan)
        while True:
            await asyncio.to_thread(net.baca)
            await asyncio.sleep(BACA_S)

    async def wifi_cmd(cmd, msg):
        """Perintah WiFi. Mengubah jaringan wajib password web. Password WiFi tidak pernah dicatat."""
        log = gw.get_logger()
        if net_lock.locked():
            return 'Operasi WiFi lain sedang berjalan'
        ssid = str(msg.get('ssid', ''))
        if cmd in ('wifi_add', 'wifi_hapus', 'wifi_sambung'):
            if not hmac.compare_digest(str(msg.get('web_pw', '')).encode(), password.encode()):
                await asyncio.sleep(1.0)
                return 'Password web salah'
        async with net_lock:
            if cmd == 'wifi_scan':
                h = await asyncio.to_thread(net.scan)
                return None if h.get('ok') else h.get('pesan')
            if cmd == 'wifi_list':
                h = await asyncio.to_thread(net.muat_tersimpan)
            elif cmd == 'wifi_add':
                h = await asyncio.to_thread(net.tambah, ssid, str(msg.get('wifi_pw', '')))
                log.info(f'WiFi: simpan {ssid!r} -> {h.get("ok")}')
            elif cmd == 'wifi_hapus':
                h = await asyncio.to_thread(net.hapus, ssid)
                log.info(f'WiFi: hapus {ssid!r} -> {h.get("ok")}')
            else:
                h = await asyncio.to_thread(net.sambung, ssid, bool(msg.get('perlu_internet', True)))
                log.warn(f'WiFi: pindah ke {ssid!r} -> {h.get("pesan")}')
        return h.get('pesan') if h.get('pesan') else (None if h.get('ok') else 'Gagal')

    def snapshot_battery():
        return {**guard.snapshot(time.monotonic()), **batt, 'sesi': sesi.snapshot(guard.avg)}

    # ----------------------------------------------------- uji motor (deadman)
    motor = {'owner': None, 'last': 0.0, 'moving': False}

    def motor_stop():
        gw.motor_pwm(0, 0)
        motor['moving'] = False

    async def deadman():
        while True:
            await asyncio.sleep(0.1)
            if motor['moving'] and time.monotonic() - motor['last'] > DEADMAN_S:
                motor_stop()
                gw.get_logger().warn('Deadman: tidak ada perintah motor > 0,5 s, motor dihentikan')

    @app.on_event('startup')
    async def start_deadman():
        asyncio.create_task(deadman())
        asyncio.create_task(gerak_loop())
        asyncio.create_task(battery_loop())
        asyncio.create_task(net_loop())

    def clamp_pm(v):
        return max(-motor_max_pm, min(motor_max_pm, int(float(v))))

    # ------------------------------------------- gerak terukur & kalibrasi roda
    kal = Kalibrasi.muat(KAL_PATH)
    g = {'obj': None, 'hasil': None, 'riwayat': [], 'pesan': '', 'cek': None,
         'jog_awal': {'l': None, 'r': None}, 'jog_pm': {'l': 0, 'r': 0}}

    def kirim_motor(me, pwm_mentah: dict):
        l, r = clamp_pm(pwm_mentah['l']), clamp_pm(pwm_mentah['r'])
        motor.update(owner=me, last=time.monotonic(), moving=(l != 0 or r != 0))
        gw.motor_pwm(l, r)

    def gerak_hentikan(pesan=''):
        if g['obj'] is not None:
            g['obj'] = None
            g['pesan'] = pesan
            motor_stop()
            if pesan:
                gw.get_logger().warn(f'Gerak terukur dihentikan: {pesan}')

    def catat_hasil(h):
        g['hasil'] = h
        g['riwayat'] = ([h] + g['riwayat'])[:20]
        try:
            LOG_GERAK.parent.mkdir(parents=True, exist_ok=True)
            baru = not LOG_GERAK.exists()
            with LOG_GERAK.open('a') as f:
                if baru:
                    f.write('waktu,jenis,putaran,sinkron,kecepatan_pm,durasi_s,'
                            'target_l,tercapai_l,error_deg_l,target_r,tercapai_r,error_deg_r,selisih_deg\n')
                rl, rr = h['roda'].get('l', {}), h['roda'].get('r', {})
                f.write(','.join(str(x) for x in (
                    time.strftime('%Y-%m-%d %H:%M:%S'), h['jenis'], h['putaran'], int(h['sinkron']),
                    h['kecepatan_pm'], h['durasi_s'], rl.get('target', ''), rl.get('tercapai', ''),
                    rl.get('error_deg', ''), rr.get('target', ''), rr.get('tercapai', ''),
                    rr.get('error_deg', ''), h.get('selisih_deg', ''))) + '\n')
        except OSError as e:
            gw.get_logger().error(f'Gagal mencatat hasil gerak: {e}')

    async def gerak_loop():
        while True:
            await asyncio.sleep(1.0 / GERAK_HZ)
            obj = g['obj']
            if obj is None:
                continue
            enc, umur = gw.encoder_raw()
            if enc is None or umur > ENC_BASI_S:
                gerak_hentikan('data encoder tidak masuk (STM32 offline?)')
                continue
            if 'ESTOP' in gw.stm32_flags():
                gerak_hentikan('E-STOP aktif')
                continue
            if time.monotonic() - obj.t0 > obj.batas_s:
                gerak_hentikan(f'melebihi batas waktu {obj.batas_s:.0f} s (roda macet/terlalu pelan?)')
                continue
            pwm, selesai = obj.langkah(enc)
            if selesai:
                motor_stop()
                g['obj'] = None
                await asyncio.sleep(0.8)          # tunggu roda benar-benar diam sebelum diukur
                enc, _ = gw.encoder_raw()
                h = obj.hasil(enc)
                h['kecepatan_pm'] = obj.opsi.kecepatan_pm
                catat_hasil(h)
                g['pesan'] = 'selesai'
                continue
            kirim_motor(obj.owner, pwm)

    def snapshot_gerak():
        enc, _ = gw.encoder_raw()
        obj = g['obj']
        jalan = None
        if obj is not None and enc is not None:
            pos = obj.posisi(enc)
            jalan = {'jenis': obj.jenis, 'putaran': obj.putaran,
                     'kemajuan': {r: round(pos[r] / kal.cpr[r], 3) for r in obj.aktif}}
        jog = {}
        if enc is not None:
            maju = kal.maju(enc)
            for r in ('l', 'r'):
                if g['jog_awal'][r] is not None:
                    d = maju[r] - g['jog_awal'][r]
                    jog[r] = {'tick': d, 'putaran': round(d / kal.cpr[r], 3) if kal.cpr[r] else None}
        return {'jalan': jalan, 'hasil': g['hasil'], 'riwayat': g['riwayat'][:5], 'pesan': g['pesan'],
                'cek': g['cek'], 'jog': jog,
                'kal': {'cpr': kal.cpr, 'arah_dicek': kal.arah_dicek,
                        'tanda_motor': kal.tanda_motor, 'tanda_enc': kal.tanda_enc}}

    async def cek_arah(me, roda):
        """Pulsa PWM mentah positif pada satu roda; catat perubahan tick mentah."""
        enc0, umur = gw.encoder_raw()
        if enc0 is None or umur > ENC_BASI_S:
            return 'Data encoder tidak masuk'
        pwm = {'l': 0, 'r': 0}
        pwm[roda] = CEK_ARAH_PM
        t_akhir = time.monotonic() + CEK_ARAH_S
        while time.monotonic() < t_akhir:
            kirim_motor(me, pwm)
            await asyncio.sleep(0.05)
        motor_stop()
        await asyncio.sleep(0.5)
        enc1, _ = gw.encoder_raw()
        delta = enc1[roda] - enc0[roda]
        g['cek'] = {'roda': roda, 'delta': delta}
        if delta == 0:
            return 'Encoder tidak berubah: cek kabel encoder (atau roda tidak berputar)'
        return None

    def speaker_cmd(cmd, msg):
        """Perintah speaker (jalan di thread). Kembalikan pemberitahuan atau None."""
        log = gw.get_logger()
        if cmd == 'spk_volume':
            pct = speaker.set_volume(msg.get('pct', 0))
            if pct < float(msg.get('pct', 0)):
                return f'Volume dibatasi {pct}% (batas speaker)'
        elif cmd == 'spk_sine':
            speaker.play_sine(float(msg.get('freq', 440)), str(msg.get('ch', 'lr')), float(msg.get('dur', 2)))
        elif cmd == 'spk_say':
            speaker.say(str(msg.get('text', '')))
        elif cmd == 'spk_kal':
            aksi = msg.get('aksi')
            if aksi == 'naik':
                pct = speaker.kal_langkah(+1)
                log.warn(f'Kalibrasi speaker: naik ke {pct}%')
            elif aksi == 'turun':
                speaker.kal_langkah(-1)
            elif aksi == 'uji':
                speaker.kal_uji()
            elif aksi == 'batas_aman':
                cap = speaker.kal_set_batas(speaker.cfg.volume_pct)
                log.info(f'Batas volume speaker = {cap}% (aman)')
            elif aksi == 'batas_pecah':
                cap = speaker.kal_set_batas(max(STEP_PCT, speaker.cfg.volume_pct - STEP_PCT))
                log.info(f'Batas volume speaker = {cap}% (satu langkah di bawah titik pecah)')
            elif aksi == 'reset':
                speaker.kal_reset()
            else:
                return 'Aksi kalibrasi tidak dikenal'
        return None

    async def handle_cmd(me: int, msg: dict):
        """Perintah dari browser. Kembalikan teks pemberitahuan untuk browser, atau None."""
        cmd = msg.get('cmd')
        now = time.monotonic()
        if cmd == 'motor':
            if g['obj'] is not None:
                return 'Gerak terukur sedang berjalan: tekan STOP dulu'
            if motor['owner'] not in (None, me) and now - motor['last'] < CONTROL_HOLD_S:
                return 'Motor sedang dikendalikan perangkat lain'
            l, r = clamp_pm(msg.get('l', 0)), clamp_pm(msg.get('r', 0))
            # Tombol arah memakai "arah maju" tiap roda; ubah ke PWM mentah sesuai hasil "Cek arah"
            # (tanpa ini roda yang motornya terpasang terbalik berputar mundur saat tombol Maju).
            mentah = kal.ke_mentah({'l': l, 'r': r})
            motor.update(owner=me, last=now, moving=(l != 0 or r != 0))
            gw.motor_pwm(mentah['l'], mentah['r'])
        elif cmd == 'stop':
            gerak_hentikan('dihentikan pengguna')
            motor_stop()
        elif cmd == 'gerak_mulai':
            if g['obj'] is not None:
                return 'Gerak terukur sedang berjalan'
            if motor['owner'] not in (None, me) and now - motor['last'] < CONTROL_HOLD_S:
                return 'Motor sedang dikendalikan perangkat lain'
            enc, umur = gw.encoder_raw()
            if enc is None or umur > ENC_BASI_S:
                return 'Data encoder tidak masuk (STM32 offline?)'
            if 'ESTOP' in gw.stm32_flags():
                return 'E-STOP aktif: tekan Reset E-STOP dulu'
            try:
                putaran = float(msg.get('putaran', 1))
                kec = clamp_pm(abs(float(msg.get('kecepatan_pm', 200))))
                opsi = Opsi(kecepatan_pm=kec, duty_min_pm=min(kec, clamp_pm(msg.get('duty_min_pm', 70))))
                obj = GerakTerukur(str(msg.get('jenis')), putaran, kal, enc, opsi,
                                   sinkron=bool(msg.get('sinkron', True)))
            except (TypeError, ValueError) as e:
                return str(e)
            if not 0 < putaran <= 20:
                return 'Jumlah putaran 0..20'
            obj.owner = me
            obj.batas_s = 10.0 + 20.0 * putaran        # longgar: roda macet -> berhenti sendiri
            g.update(obj=obj, pesan='berjalan', hasil=None)
            gw.get_logger().info(f'Gerak terukur: {obj.jenis} {putaran} putaran, {kec / 10:.0f}%, '
                                 f'sinkron={obj.sinkron}')
        elif cmd == 'gerak_stop':
            gerak_hentikan('dihentikan pengguna')
        elif cmd == 'cek_arah':
            roda = msg.get('roda')
            if roda not in ('l', 'r') or g['obj'] is not None:
                return 'Roda tidak valid / gerak terukur sedang berjalan'
            return await cek_arah(me, roda)
        elif cmd == 'cek_arah_jawab':
            c = g['cek']
            if not c or c['roda'] != msg.get('roda') or c['delta'] == 0:
                return 'Jalankan "Cek arah" dulu'
            tm, te = tanda_dari_uji(bool(msg.get('maju')), c['delta'])
            r = c['roda']
            kal.tanda_motor[r], kal.tanda_enc[r], kal.arah_dicek[r] = tm, te, True
            kal.simpan(KAL_PATH)
            g['cek'] = None
            g['jog_awal'][r] = None
            gw.get_logger().info(f'Arah roda {r}: tanda_motor={tm}, tanda_enc={te}')
        elif cmd == 'kal_mulai':
            roda = msg.get('roda')
            enc, _ = gw.encoder_raw()
            if roda not in ('l', 'r') or enc is None:
                return 'Data encoder tidak masuk'
            g['jog_awal'][roda] = kal.maju(enc)[roda]
        elif cmd == 'jog':
            roda = msg.get('roda')
            if roda not in ('l', 'r') or g['obj'] is not None:
                return 'Roda tidak valid / gerak terukur sedang berjalan'
            if motor['owner'] not in (None, me) and now - motor['last'] < CONTROL_HOLD_S:
                return 'Motor sedang dikendalikan perangkat lain'
            pwm_maju = {'l': 0, 'r': 0}
            pwm_maju[roda] = clamp_pm(msg.get('pm', 0))
            kirim_motor(me, kal.ke_mentah(pwm_maju))
        elif cmd == 'kal_simpan':
            roda = msg.get('roda')
            enc, _ = gw.encoder_raw()
            if roda not in ('l', 'r') or enc is None or g['jog_awal'][roda] is None:
                return 'Tekan "Mulai (garis di posisi awal)" dulu'
            d = abs(kal.maju(enc)[roda] - g['jog_awal'][roda])
            if d < 50:
                return f'Hanya {d} tick: roda belum diputar satu putaran?'
            kal.cpr[roda] = int(d)
            kal.simpan(KAL_PATH)
            gw.get_logger().info(f'CPR roda {roda} = {d} tick/putaran')
        elif cmd == 'estop':
            on = bool(msg.get('on', True))
            if on:
                gerak_hentikan('E-STOP')
                motor_stop()
            gw.estop(on)
            gw.get_logger().warn(f"E-STOP {'aktif' if on else 'di-reset'} dari web")
        elif isinstance(cmd, str) and cmd.startswith('wifi_'):
            return await wifi_cmd(cmd, msg)
        elif cmd == 'enc_reset':
            gw.encoder_reset()
        elif cmd == 'servo':
            name = msg.get('name')
            if name not in CHANNELS:
                return 'Servo tidak dikenal'
            try:
                await asyncio.to_thread(servo.set_angle, name, float(msg.get('deg', 90)))
            except (OSError, ValueError):
                return servo.error or 'Sudut tidak valid'
        elif cmd == 'servo_release':
            try:
                await asyncio.to_thread(servo.release)
            except OSError:
                return servo.error
        elif cmd == 'cam_flip':
            camera.set_flip(bool(msg.get('v')), bool(msg.get('h')))
        elif cmd == 'spk_stop':
            await asyncio.to_thread(speaker.stop)
        elif cmd in ('spk_volume', 'spk_sine', 'spk_say', 'spk_kal'):
            try:
                return await asyncio.to_thread(speaker_cmd, cmd, msg)
            except (TypeError, ValueError) as e:
                return str(e) or 'Nilai tidak valid'
            except (OSError, RuntimeError, subprocess.SubprocessError) as e:
                speaker.error = str(e)
                return f'Speaker gagal: {e}'
        elif cmd == 'servo_pulse':
            lo, hi = int(msg.get('min', 500)), int(msg.get('max', 2500))
            if not 400 <= lo < hi <= 2600:
                return 'Rentang pulsa harus 400..2600 us dan min < max'
            servo.pulse_min_us, servo.pulse_max_us = lo, hi
        else:
            return 'Perintah tidak dikenal'
        return None

    @app.websocket('/ws')
    async def ws(sock: WebSocket):
        if not valid(sock.cookies.get(SESSION_COOKIE)):
            await sock.close(code=4401)
            return
        await sock.accept()
        me = id(sock)
        send_lock = asyncio.Lock()

        async def send(obj):
            async with send_lock:
                await sock.send_text(json.dumps(obj))

        async def pusher():
            while True:
                await send({'t': time.time(), 'pi': sysmon.read(), **gw.snapshot(),
                            'servo': servo.snapshot(), 'speaker': speaker.snapshot(),
                            'motor': {'max_pm': motor_max_pm, 'mine': motor['owner'] == me,
                                      'moving': motor['moving']},
                            'gerak': snapshot_gerak(), 'battery': snapshot_battery(),
                            'camera': camera.snapshot(), 'net': net.snapshot()})
                await asyncio.sleep(1.0 / PUSH_HZ)

        task = asyncio.create_task(pusher())
        try:
            while True:
                try:
                    msg = json.loads(await sock.receive_text())
                except ValueError:
                    continue
                if not isinstance(msg, dict):
                    continue
                notice = await handle_cmd(me, msg)
                if notice:
                    await send({'notice': notice})
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            task.cancel()
            if g['obj'] is not None and g['obj'].owner == me:
                gerak_hentikan('browser pengendali terputus')
            if motor['owner'] == me and motor['moving']:
                motor_stop()                   # browser pengendali putus -> motor berhenti
                gw.get_logger().warn('Pengendali motor terputus, motor dihentikan')

    return app


def main():
    password = load_password()
    # Sinyal SIGINT/SIGTERM ditangani uvicorn (bukan rclpy) agar proses bisa berhenti bersih
    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    gw = RosGateway()
    host = gw.declare_parameter('host', '0.0.0.0').value
    port = gw.declare_parameter('port', 8080).value
    motor_max_pm = int(gw.declare_parameter('motor_max_pm', 300).value)
    guard = BatteryGuard(
        warn_v=float(gw.declare_parameter('batt_warn_v', 24.4).value),
        crit_v=float(gw.declare_parameter('batt_crit_v', 23.5).value),
        hold_s=float(gw.declare_parameter('batt_hold_s', 30.0).value),
        auto_shutdown=bool(gw.declare_parameter('batt_auto_shutdown', True).value))
    camera = Camera(device=int(gw.declare_parameter('camera_device', 0).value),
                    config_path=Path.home() / '.config' / 'sabda' / 'kamera.json')
    sesi = SesiAki(Path.home() / '.local' / 'share' / 'sabda' / 'aki_sesi.csv',
                   boot_id(), uptime_s(), time.time())
    servo = ServoPCA9685(bus=int(gw.declare_parameter('servo_i2c_bus', 1).value),
                         addr=int(gw.declare_parameter('servo_i2c_addr', 0x40).value))
    spin = threading.Thread(target=rclpy.spin, args=(gw,), daemon=True)
    spin.start()
    gw.get_logger().info(f'Web SABDA di http://{host}:{port}')
    try:
        uvicorn.run(create_app(gw, password, servo, motor_max_pm, Speaker(AUDIO_PATH), guard, camera, sesi),
                    host=host, port=port, log_level='warning')
    finally:
        # Pi sedang dimatikan normal (bukan sekadar restart layanan web) -> sesi aki ditutup rapi
        try:
            st = subprocess.run(['systemctl', 'is-system-running'], capture_output=True, text=True,
                                timeout=3).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            st = ''
        if st == 'stopping' and sesi.cur['status'] == 'berjalan':
            sesi.tutup('shutdown', uptime_s(), time.time())
        # Urutan penting: hentikan spin dulu, baru hancurkan node. Kalau terbalik proses
        # abort ("terminate called") dan bisa meninggalkan shared memory DDS yang basi.
        if rclpy.ok():
            rclpy.shutdown()
        spin.join(timeout=3.0)
        gw.destroy_node()


if __name__ == '__main__':
    main()
