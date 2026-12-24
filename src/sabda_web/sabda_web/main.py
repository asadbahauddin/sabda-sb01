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


def load_password() -> str:
    pw = os.environ.get('SABDA_WEB_PASSWORD')
    if pw:
        return pw
    f = Path.home() / '.config' / 'sabda_web' / 'password'
    if f.exists():
        return f.read_text().strip()
    raise SystemExit(f'Password web belum diatur: buat {f} (chmod 600) atau set SABDA_WEB_PASSWORD')


def create_app(gw: RosGateway, password: str) -> FastAPI:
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

    @app.websocket('/ws')
    async def ws(sock: WebSocket):
        if not valid(sock.cookies.get(SESSION_COOKIE)):
            await sock.close(code=4401)
            return
        await sock.accept()
        try:
            while True:
                state = {'t': time.time(), 'pi': sysmon.read(), **gw.snapshot()}
                await sock.send_text(json.dumps(state))
                await asyncio.sleep(1.0 / PUSH_HZ)
        except (WebSocketDisconnect, RuntimeError):
            pass

    return app


def main():
    password = load_password()
    # Sinyal SIGINT/SIGTERM ditangani uvicorn (bukan rclpy) agar proses bisa berhenti bersih
    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    gw = RosGateway()
    host = gw.declare_parameter('host', '0.0.0.0').value
    port = gw.declare_parameter('port', 8080).value
    spin = threading.Thread(target=rclpy.spin, args=(gw,), daemon=True)
    spin.start()
    gw.get_logger().info(f'Web SABDA di http://{host}:{port}')
    try:
        uvicorn.run(create_app(gw, password), host=host, port=port, log_level='warning')
    finally:
        # Urutan penting: hentikan spin dulu, baru hancurkan node. Kalau terbalik proses
        # abort ("terminate called") dan bisa meninggalkan shared memory DDS yang basi.
        if rclpy.ok():
            rclpy.shutdown()
        spin.join(timeout=3.0)
        gw.destroy_node()


if __name__ == '__main__':
    main()
