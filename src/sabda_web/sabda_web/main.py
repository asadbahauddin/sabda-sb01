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
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse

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


def load_password() -> str:
    pw = os.environ.get('SABDA_WEB_PASSWORD')
    if pw:
        return pw
    f = Path.home() / '.config' / 'sabda_web' / 'password'
    if f.exists():
        return f.read_text().strip()
    raise SystemExit(f'Password web belum diatur: buat {f} (chmod 600) atau set SABDA_WEB_PASSWORD')


def create_app(gw: RosGateway, password: str, servo: ServoPCA9685, motor_max_pm: int) -> FastAPI:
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

    def clamp_pm(v):
        return max(-motor_max_pm, min(motor_max_pm, int(float(v))))

    async def handle_cmd(me: int, msg: dict):
        """Perintah dari browser. Kembalikan teks pemberitahuan untuk browser, atau None."""
        cmd = msg.get('cmd')
        now = time.monotonic()
        if cmd == 'motor':
            if motor['owner'] not in (None, me) and now - motor['last'] < CONTROL_HOLD_S:
                return 'Motor sedang dikendalikan perangkat lain'
            l, r = clamp_pm(msg.get('l', 0)), clamp_pm(msg.get('r', 0))
            motor.update(owner=me, last=now, moving=(l != 0 or r != 0))
            gw.motor_pwm(l, r)
        elif cmd == 'stop':
            motor_stop()
        elif cmd == 'estop':
            on = bool(msg.get('on', True))
            if on:
                motor_stop()
            gw.estop(on)
            gw.get_logger().warn(f"E-STOP {'aktif' if on else 'di-reset'} dari web")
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
                            'servo': servo.snapshot(),
                            'motor': {'max_pm': motor_max_pm, 'mine': motor['owner'] == me,
                                      'moving': motor['moving']}})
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
    servo = ServoPCA9685(bus=int(gw.declare_parameter('servo_i2c_bus', 1).value),
                         addr=int(gw.declare_parameter('servo_i2c_addr', 0x40).value))
    spin = threading.Thread(target=rclpy.spin, args=(gw,), daemon=True)
    spin.start()
    gw.get_logger().info(f'Web SABDA di http://{host}:{port}')
    try:
        uvicorn.run(create_app(gw, password, servo, motor_max_pm), host=host, port=port, log_level='warning')
    finally:
        # Urutan penting: hentikan spin dulu, baru hancurkan node. Kalau terbalik proses
        # abort ("terminate called") dan bisa meninggalkan shared memory DDS yang basi.
        if rclpy.ok():
            rclpy.shutdown()
        spin.join(timeout=3.0)
        gw.destroy_node()


if __name__ == '__main__':
    main()
