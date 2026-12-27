'use strict';
const $ = (id) => document.getElementById(id);
const US_LABEL = { front: 'Depan', front_right: 'Depan kanan', front_left: 'Depan kiri',
                   right: 'Samping kanan', left: 'Samping kiri' };
const US_MAX_M = 4.0, US_NEAR_M = 0.30;
const TEMP_HIST_S = 600;
const tempHist = [];
let lastTempT = 0;

// ---------------------------------------------------------------- tabs
document.querySelectorAll('#tabs button').forEach((b) => b.addEventListener('click', () => {
  document.querySelectorAll('#tabs button').forEach((x) => x.classList.toggle('active', x === b));
  document.querySelectorAll('.tab').forEach((s) => s.classList.toggle('active', s.id === 'tab-' + b.dataset.tab));
  drawTemp();
}));
$('logout').addEventListener('click', async () => { await fetch('/api/logout', { method: 'POST' }); location.href = '/login'; });

// ------------------------------------------------------------- helpers
const fmt = (v, d = 1) => (v === null || v === undefined ? '–' : Number(v).toFixed(d));
const vec = (a, d = 2) => (a ? a.map((x) => fmt(x, d)).join(', ') : '–');
function pill(el, text, cls) { el.textContent = text; el.className = 'pill ' + (cls || ''); }
function dur(s) {
  if (s === null || s === undefined) return '–';
  const d = Math.floor(s / 86400), h = Math.floor(s / 3600) % 24, m = Math.floor(s / 60) % 60;
  return (d ? d + ' h ' : '') + h + ' j ' + m + ' m';
}
const tempClass = (t) => (t >= 80 ? 't-bad' : t >= 70 ? 't-warn' : 't-ok');

// ---------------------------------------------------------- temp chart
function drawTemp() {
  const c = $('temp-chart'); if (!c.offsetWidth) return;
  const dpr = window.devicePixelRatio || 1, w = c.offsetWidth, h = 90;
  c.width = w * dpr; c.height = h * dpr;
  const g = c.getContext('2d'); g.scale(dpr, dpr); g.clearRect(0, 0, w, h);
  const css = getComputedStyle(document.documentElement);
  const lo = 20, hi = 90, y = (t) => h - ((t - lo) / (hi - lo)) * h;
  g.strokeStyle = css.getPropertyValue('--line'); g.lineWidth = 1;
  [40, 60, 80].forEach((t) => { g.beginPath(); g.moveTo(0, y(t)); g.lineTo(w, y(t)); g.stroke();
    g.fillStyle = css.getPropertyValue('--muted'); g.font = '10px system-ui'; g.fillText(t + '°', 2, y(t) - 2); });
  if (tempHist.length < 2) return;
  const now = tempHist[tempHist.length - 1][0];
  g.lineWidth = 2; g.strokeStyle = css.getPropertyValue('--accent'); g.beginPath();
  tempHist.forEach(([t, v], i) => { const x = w - ((now - t) / TEMP_HIST_S) * w;
    i ? g.lineTo(x, y(v)) : g.moveTo(x, y(v)); });
  g.stroke();
}
window.addEventListener('resize', drawTemp);

// ------------------------------------------------------------- kamera
let camOn = false;
function setCam(on) {
  camOn = on;
  const img = $('cam-img');
  img.hidden = !on; $('cam-ph').hidden = on;
  $('cam-on').hidden = on; $('cam-off').hidden = !on;
  img.src = on ? '/api/camera.mjpg?t=' + Date.now() : '';     // src kosong = sambungan ditutup
  if (!on) $('cam-ph').textContent = 'Kamera mati';
}
$('cam-on').addEventListener('click', () => setCam(true));
$('cam-off').addEventListener('click', () => setCam(false));
$('cam-img').addEventListener('error', () => { if (camOn) { setCam(false); $('cam-ph').textContent = 'Siaran terputus'; } });
document.addEventListener('visibilitychange', () => { if (document.hidden && camOn) setCam(false); });
['cam-fv', 'cam-fh'].forEach((id) => $(id).addEventListener('change', () =>
  sendCmd({ cmd: 'cam_flip', v: $('cam-fv').checked, h: $('cam-fh').checked })));
function renderCamera(c) {
  if (!c) return;
  if (document.activeElement !== $('cam-fv')) $('cam-fv').checked = c.flip_v;
  if (document.activeElement !== $('cam-fh')) $('cam-fh').checked = c.flip_h;
  if (c.error) pill($('cam-state'), c.error, 'bad');
  else if (camOn && c.fps) pill($('cam-state'), `${c.res} · ${fmt(c.fps, 1)} fps`, 'ok');
  else if (camOn) pill($('cam-state'), 'menyambung…', 'warn');
  else pill($('cam-state'), 'mati', '');
}

// ------------------------------------------------------------- LIDAR
let lastScan = null;
$('ld-zoom').value = localStorage.getItem('ldZoom') || '4';
$('ld-zoom').addEventListener('change', () => { localStorage.setItem('ldZoom', $('ld-zoom').value); drawScan(); });
window.addEventListener('resize', () => drawScan());
function drawScan() {
  const c = $('ld-chart'); if (!c.offsetWidth) return;
  const dpr = window.devicePixelRatio || 1, w = c.offsetWidth;
  c.width = w * dpr; c.height = w * dpr;
  const g = c.getContext('2d'); g.scale(dpr, dpr); g.clearRect(0, 0, w, w);
  const css = getComputedStyle(document.documentElement);
  const maxM = Number($('ld-zoom').value), cx = w / 2, cy = w / 2, k = (w / 2 - 6) / maxM;
  const step = maxM <= 2 ? 0.5 : maxM <= 4 ? 1 : 2;
  g.strokeStyle = css.getPropertyValue('--line'); g.fillStyle = css.getPropertyValue('--muted');
  g.font = '10px system-ui'; g.lineWidth = 1;
  for (let m = step; m <= maxM + 1e-6; m += step) {
    g.beginPath(); g.arc(cx, cy, m * k, 0, 2 * Math.PI); g.stroke(); g.fillText(m + ' m', cx + 3, cy - m * k + 11);
  }
  g.beginPath(); g.moveTo(cx, 0); g.lineTo(cx, w); g.moveTo(0, cy); g.lineTo(w, cy); g.stroke();
  // robot: segitiga menunjuk depan
  g.fillStyle = css.getPropertyValue('--ink');
  g.beginPath(); g.moveTo(cx, cy - 10); g.lineTo(cx - 7, cy + 7); g.lineTo(cx + 7, cy + 7); g.closePath(); g.fill();
  const sc = lastScan;
  if (!sc || !sc.online || !sc.r) return;
  g.fillStyle = css.getPropertyValue('--accent');
  sc.r.forEach((r, i) => {
    if (r === null || r > maxM) return;
    const a = sc.angle_min + i * sc.angle_inc;     // sudah di kerangka robot: 0 = depan, CCW positif (ke kiri)
    g.fillRect(cx - r * Math.sin(a) * k - 1.5, cy - r * Math.cos(a) * k - 1.5, 3, 3);
  });
}
function renderLidar(sc) {
  lastScan = sc;
  if (!sc) return;
  if (sc.online) pill($('ld-state'), 'terbaca', 'ok');
  else pill($('ld-state'), sc.age_s === null ? 'tidak ada data' : 'terputus', 'bad');
  const valid = sc.online && sc.r ? sc.r.map((r, i) => [r, i]).filter(([r]) => r !== null) : [];
  $('ld-hz').textContent = sc.online && sc.hz ? fmt(sc.hz, 1) + ' Hz' : '–';
  $('ld-pts').textContent = sc.online && sc.r ? `${valid.length} / ${sc.r.length}` : '–';
  if (valid.length) {
    const [r, i] = valid.reduce((a, b) => (b[0] < a[0] ? b : a));
    let deg = ((sc.angle_min + i * sc.angle_inc) * 180) / Math.PI;
    deg = ((deg + 540) % 360) - 180;                     // -180..180, 0 = depan, + = kiri
    const arah = Math.abs(deg) < 20 ? 'depan' : Math.abs(deg) > 160 ? 'belakang' : deg > 0 ? 'kiri' : 'kanan';
    $('ld-min').textContent = `${fmt(r, 2)} m · ${arah} (${Math.round(deg)}°)`;
  } else $('ld-min').textContent = '–';
  if (!$('tab-sensor').classList.contains('active')) return;   // gambar hanya saat tab terlihat
  drawScan();
}

// --------------------------------------------------------------- aki
const BATT_HIST_S = 600;
const battHist = [];
let lastBattT = 0;
function drawBatt(b) {
  const c = $('batt-chart'); if (!c.offsetWidth) return;
  const dpr = window.devicePixelRatio || 1, w = c.offsetWidth, h = 90;
  c.width = w * dpr; c.height = h * dpr;
  const g = c.getContext('2d'); g.scale(dpr, dpr); g.clearRect(0, 0, w, h);
  const css = getComputedStyle(document.documentElement);
  const lo = 22.5, hi = 26.5, y = (v) => h - ((Math.min(hi, Math.max(lo, v)) - lo) / (hi - lo)) * h;
  [[b.crit_v, '--bad'], [b.warn_v, '--warn']].forEach(([v, col]) => {
    g.strokeStyle = css.getPropertyValue(col); g.lineWidth = 1; g.setLineDash([4, 4]);
    g.beginPath(); g.moveTo(0, y(v)); g.lineTo(w, y(v)); g.stroke(); g.setLineDash([]);
    g.fillStyle = css.getPropertyValue(col); g.font = '10px system-ui'; g.fillText(v + ' V', 2, y(v) - 2); });
  if (battHist.length < 2) return;
  const now = battHist[battHist.length - 1][0];
  g.lineWidth = 2; g.strokeStyle = css.getPropertyValue('--accent'); g.beginPath();
  battHist.forEach(([t, v], i) => { const x = w - ((now - t) / BATT_HIST_S) * w;
    i ? g.lineTo(x, y(v)) : g.moveTo(x, y(v)); });
  g.stroke();
}
let lastBatt = null;
window.addEventListener('resize', () => lastBatt && drawBatt(lastBatt));

const BATT_STATE = { ok: ['normal', 'ok', 't-ok'], rendah: ['rendah — charge', 'warn', 't-warn'],
  kritis: ['kritis', 'bad', 't-bad'], tidak_valid: ['bacaan tidak valid', 'bad', ''],
  tidak_ada_data: ['tidak ada data', 'bad', ''] };
const SESI_SELESAI = { berjalan: 'berjalan', shutdown: 'shutdown', shutdown_aki: 'shutdown (aki kritis)', putus: 'putus' };
let sesiRiwayatKey = '';
function renderSesiAki(s, vNow) {
  if (!s) return;
  $('sa-awal').textContent = s.awal_v === null ? 'menunggu…' : fmt(s.awal_v, 2) + ' V';
  $('sa-jam').textContent = s.mulai ? s.mulai.slice(11, 16) : '';
  $('sa-kini').textContent = vNow === null ? '–' : fmt(vNow, 2) + ' V';
  const tr = $('sa-turun');
  tr.textContent = s.turun_v === null ? '–' : (s.turun_v >= 0 ? '−' : '+') + fmt(Math.abs(s.turun_v), 2) + ' V';
  tr.className = s.turun_v !== null && s.turun_v > 1.0 ? 't-warn' : '';
  $('sa-lama').textContent = dur(s.durasi_s);
  const key = JSON.stringify(s.riwayat);
  if (key === sesiRiwayatKey) return;
  sesiRiwayatKey = key;
  const tb = $('sa-riwayat'); tb.textContent = '';
  if (!s.riwayat.length) { tb.innerHTML = '<tr><td colspan="6" class="muted">belum ada</td></tr>'; return; }
  for (const r of s.riwayat) {
    const row = document.createElement('tr');
    const v = x => x === '' ? '–' : fmt(Number(x), 2);
    [r.mulai.slice(5, 16), v(r.v_awal), v(r.v_akhir), v(r.v_min), dur(Number(r.durasi_s || 0)),
     SESI_SELESAI[r.status] || r.status].forEach((txt, i) => {
      const td = document.createElement('td'); td.textContent = txt;
      if (i === 5 && r.status === 'putus') td.className = 't-warn';
      row.appendChild(td); });
    tb.appendChild(row);
  }
}
function renderBattery(t, b) {
  if (!b) return;
  lastBatt = b;
  const [label, cls, tcls] = BATT_STATE[b.state] || [b.state, '', ''];
  pill($('batt-state'), label, cls);
  $('batt-v').textContent = b.avg_v === null ? '–' : fmt(b.avg_v, 2);
  $('batt-v').className = tcls;
  $('batt-pct').textContent = b.pct === null || b.avg_v === null ? '' : `≈ ${Math.round(b.pct * 100)} %`;
  $('batt-warn').textContent = fmt(b.warn_v, 1); $('batt-crit').textContent = fmt(b.crit_v, 1);
  $('batt-now').textContent = b.v === null ? '–' : fmt(b.v, 2) + ' V';
  $('batt-min').textContent = b.min10_v === null ? '–' : fmt(b.min10_v, 2) + ' V';
  $('batt-auto').textContent = !b.auto_shutdown ? 'nonaktif'
    : b.shutdown_triggered ? 'DIPICU — Pi sedang dimatikan'
    : b.shutdown_in_s !== null ? `Pi mati dalam ${b.shutdown_in_s} s` : `aktif (< ${fmt(b.crit_v, 1)} V selama 30 s)`;
  $('batt-raw').textContent = b.info || '–';
  renderSesiAki(b.sesi, b.avg_v);
  if (b.avg_v !== null && t - lastBattT >= 2) { lastBattT = t; battHist.push([t, b.avg_v]);
    while (battHist.length && t - battHist[0][0] > BATT_HIST_S) battHist.shift(); }
  drawBatt(b);
  const ban = $('batt-banner');
  if (b.state === 'kritis') {
    ban.hidden = false; ban.className = 'banner';
    ban.textContent = b.shutdown_triggered ? `Aki kritis (${fmt(b.avg_v, 2)} V): Pi sedang dimatikan.`
      : `Aki kritis ${fmt(b.avg_v, 2)} V — segera charge. ` +
        (b.shutdown_in_s !== null ? `Pi dimatikan otomatis dalam ${b.shutdown_in_s} s.` : '');
  } else if (b.state === 'rendah') {
    ban.hidden = false; ban.className = 'banner warn';
    ban.textContent = `Aki rendah ${fmt(b.avg_v, 2)} V — waktunya charge (robot OFF saat charge).`;
  } else ban.hidden = true;
}

// --------------------------------------------------------- ultrasonic UI
function buildUs(names) {
  const box = $('us-list'); box.innerHTML = '';
  names.forEach((n) => {
    const row = document.createElement('div'); row.className = 'us';
    row.innerHTML = `<span>${US_LABEL[n] || n}</span><div class="bar"><i id="usb-${n}"></i></div><b id="usv-${n}">–</b>`;
    box.appendChild(row);
  });
}
function buildCalib() {
  $('calib').innerHTML = ['sys', 'gyr', 'acc', 'mag'].map((k) =>
    `<div><small>${{ sys: 'Sistem', gyr: 'Gyro', acc: 'Accel', mag: 'Mag' }[k]}</small>
     <div class="dots" id="cal-${k}"><i></i><i></i><i></i></div></div>`).join('');
}
buildCalib();
let usBuilt = '';

// ------------------------------------------------------------- render
function render(s) {
  // Pi
  const p = s.pi;
  if (p.temp_c !== null) {
    $('pi-temp').textContent = fmt(p.temp_c); $('pi-temp').className = tempClass(p.temp_c);
    if (s.t - lastTempT >= 1) { lastTempT = s.t; tempHist.push([s.t, p.temp_c]);
      while (tempHist.length && s.t - tempHist[0][0] > TEMP_HIST_S) tempHist.shift(); drawTemp(); }
  }
  $('pi-fan').textContent = p.fan_rpm === null ? '–' : p.fan_rpm + ' rpm';
  renderPower(s.t, p.power || {});
  const thr = p.throttled || {};
  $('pi-thr').innerHTML = thr.raw === null ? '–' : thr.flags.length
    ? `<span class="t-bad">${thr.flags.join(', ')}</span> (${thr.raw})` : `<span class="t-ok">normal</span> (${thr.raw})`;
  $('pi-cpu').textContent = `${fmt(p.cpu_pct)} % · load ${fmt(p.load1, 2)}`;
  $('pi-mem').textContent = `${p.mem_used_mb} / ${p.mem_total_mb} MB`;
  $('pi-up').textContent = dur(p.uptime_s);

  // STM32
  const st = s.stm32;
  if (!st.online) pill($('st-state'), st.age_s === null ? 'belum ada data' : 'offline', 'bad');
  else pill($('st-state'), st.level, st.level === 'OK' ? 'ok' : st.level === 'WARN' ? 'warn' : 'bad');
  const v = st.values || {};
  $('st-msg').textContent = st.message || '–';
  $('st-flags').textContent = v.flags || '–';
  $('st-rx').textContent = v.rx_frames || '–';
  $('st-crc').textContent = v.crc_errors || '–';
  $('st-up').textContent = v.uptime_ms ? dur(Number(v.uptime_ms) / 1000) : '–';
  $('st-enc').textContent = s.encoder ? `${s.encoder.left} / ${s.encoder.right}` : '–';

  // Ultrasonic
  const names = Object.keys(s.ultrasonic);
  if (names.join() !== usBuilt) { buildUs(names); usBuilt = names.join(); }
  names.forEach((n) => {
    const u = s.ultrasonic[n], stale = u.age_s === null || u.age_s > 1.0, m = stale ? null : u.m;
    $('usv-' + n).textContent = m === null ? '–' : fmt(m, 2) + ' m';
    const bar = $('usb-' + n);
    bar.style.width = m === null ? '0' : Math.min(100, (m / US_MAX_M) * 100) + '%';
    bar.classList.toggle('near', m !== null && m < US_NEAR_M);
  });

  // IMU
  const im = s.imu;
  if (im.online) pill($('imu-state'), 'terbaca', 'ok');
  else if (v.imu_ok === 'false' || st.online) pill($('imu-state'), 'tidak terdeteksi', 'bad');
  else pill($('imu-state'), 'tidak ada data', 'bad');
  const e = im.online ? im.euler_deg : null;
  $('e-head').textContent = e ? fmt(e.heading) + '°' : '–';
  $('e-roll').textContent = e ? fmt(e.roll) + '°' : '–';
  $('e-pitch').textContent = e ? fmt(e.pitch) + '°' : '–';
  ['sys', 'gyr', 'acc', 'mag'].forEach((k) => {
    const lvl = im.online && im.calib ? im.calib[k] : 0;
    $('cal-' + k).querySelectorAll('i').forEach((d, i) => d.classList.toggle('on', i < lvl));
  });
  $('r-acc').textContent = im.online ? vec(im.acc_ms2) : '–';
  $('r-gyr').textContent = im.online ? vec(im.gyr_dps) : '–';
  $('r-mag').textContent = im.online ? vec(im.mag_uT, 1) : '–';
  $('r-quat').textContent = im.online ? vec(im.quat_wxyz, 3) : '–';
  $('r-temp').textContent = im.online && im.temp_c !== null ? im.temp_c + ' °C' : '–';
  $('r-age').textContent = im.age_s === null ? '–' : fmt(im.age_s, 2) + ' s';

  renderMotor(s, v);
  if (s.gerak) renderGerak(s.gerak);
  renderServo(s.servo);
  renderSpeaker(s.speaker);
  renderBattery(s.t, s.battery);
  renderLidar(s.lidar);
  renderCamera(s.camera);
  renderNet(s.net);
}

// ----------------------------------------------------------- websocket
let retry = 0;
let sock = null;
function sendCmd(obj) {
  if (sock && sock.readyState === WebSocket.OPEN) { sock.send(JSON.stringify(obj)); return true; }
  return false;
}
function connect() {
  const ws = new WebSocket((location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + '/ws');
  sock = ws;
  ws.onopen = () => { retry = 0; pill($('conn'), 'terhubung', 'ok'); };
  ws.onmessage = (ev) => {
    const d = JSON.parse(ev.data);
    if (d.notice) { showNotice(d.notice); return; }
    render(d);
  };
  ws.onclose = (ev) => {
    stopHold();
    pill($('conn'), 'terputus', 'bad');
    if (ev.code === 4401) { location.href = '/login'; return; }
    setTimeout(connect, Math.min(5000, 500 * 2 ** retry++));
  };
}
connect();

// ------------------------------------------------------- restart / shutdown
const POWER_TEXT = {
  reboot: { title: 'Restart Raspberry Pi?', text: 'Web akan terputus ±1 menit lalu tersambung lagi (login ulang).',
            yes: 'Ya, restart', done: 'Pi sedang restart… halaman akan meminta login lagi setelah Pi hidup.' },
  shutdown: { title: 'Matikan Raspberry Pi?', text: 'Motor dikunci (E-STOP). Pi tidak bisa dinyalakan dari web: '
              + 'robot harus dinyalakan ulang manual.', yes: 'Ya, matikan',
              done: 'Pi sedang dimatikan. Cabut daya setelah LED hijau Pi berhenti berkedip.' },
};
let powerAction = null;
function closeConfirm() { $('confirm').hidden = true; powerAction = null; }
document.querySelectorAll('[data-power]').forEach((b) => b.addEventListener('click', () => {
  powerAction = b.dataset.power;
  const t = POWER_TEXT[powerAction];
  $('confirm-title').textContent = t.title;
  $('confirm-text').textContent = t.text;
  $('confirm-yes').textContent = t.yes;
  $('confirm').hidden = false;
  $('confirm-no').focus();
}));
$('confirm-no').addEventListener('click', closeConfirm);
$('confirm').addEventListener('click', (e) => { if (e.target === $('confirm')) closeConfirm(); });
document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !$('confirm').hidden) closeConfirm(); });
$('confirm-yes').addEventListener('click', async () => {
  const action = powerAction;
  closeConfirm();
  const msg = $('power-msg');
  msg.className = 'small muted';
  msg.textContent = 'Mengirim perintah…';
  try {
    const r = await fetch('/api/system/' + action, { method: 'POST' });
    const j = await r.json().catch(() => ({}));
    if (r.status === 401) { location.href = '/login'; return; }
    if (!r.ok) throw new Error(j.error || 'HTTP ' + r.status);
    msg.className = 'small t-warn';
    msg.textContent = POWER_TEXT[action].done;
    document.querySelectorAll('[data-power]').forEach((b) => { b.disabled = true; });
  } catch (err) {
    msg.className = 'small t-bad';
    msg.textContent = 'Gagal: ' + err.message;
  }
});

// ------------------------------------------------------------ uji motor
const HOLD_MS = 100;                  // kirim ulang perintah selama tombol ditahan (server deadman 0,5 s)
let maxPct = 30, holdTimer = null, holdFn = null, noticeTimer = null;
function showNotice(text) {
  const el = document.querySelector('#tab-servo.active') ? $('sv-msg')
    : document.querySelector('#tab-net.active') ? $('nw-msg') : $('m-msg');
  el.textContent = text;
  clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => { ['m-msg', 'sv-msg', 'nw-msg'].forEach(i => { $(i).textContent = ''; }); }, 6000);
}
const pm = (pct) => Math.round(pct * 10);           // persen -> per mil
function dirCmd(dir) {
  const v = Number($('spd').value);
  return { fwd: [v, v], back: [-v, -v], left: [-v, v], right: [v, -v] }[dir];
}
function startHold(fn, btn) {
  stopHold();
  holdFn = fn;
  btn.classList.add('pressed');
  const tick = () => {                 // fn -> [kiri%, kanan%] (perintah motor) atau objek perintah lain
    const v = holdFn();
    sendCmd(Array.isArray(v) ? { cmd: 'motor', l: pm(v[0]), r: pm(v[1]) } : v);
  };
  tick();
  holdTimer = setInterval(tick, HOLD_MS);
}
function stopHold() {
  if (holdTimer === null) return;
  clearInterval(holdTimer);
  holdTimer = null; holdFn = null;
  document.querySelectorAll('.hold.pressed').forEach((b) => b.classList.remove('pressed'));
  sendCmd({ cmd: 'stop' });
}
function bindHold(btn, fn) {
  btn.addEventListener('pointerdown', (e) => { e.preventDefault(); btn.setPointerCapture(e.pointerId); startHold(fn, btn); });
  ['pointerup', 'pointercancel', 'lostpointercapture'].forEach((ev) => btn.addEventListener(ev, stopHold));
  btn.addEventListener('contextmenu', (e) => e.preventDefault());
}
document.querySelectorAll('[data-dir]').forEach((b) => bindHold(b, () => dirCmd(b.dataset.dir)));
bindHold($('pwm-run'), () => [Number($('pl').value), Number($('pr').value)]);
window.addEventListener('blur', stopHold);
document.addEventListener('visibilitychange', () => { if (document.hidden) stopHold(); });

const KEYS = { w: 'fwd', arrowup: 'fwd', s: 'back', arrowdown: 'back', a: 'left', arrowleft: 'left',
               d: 'right', arrowright: 'right' };
let keyDir = null;
document.addEventListener('keydown', (e) => {
  if (!document.querySelector('#tab-motor.active') || e.target.tagName === 'INPUT' && e.target.type !== 'range') return;
  const dir = KEYS[e.key.toLowerCase()];
  if (e.key === ' ') { e.preventDefault(); stopHold(); return; }
  if (!dir || e.repeat) return;
  e.preventDefault();
  keyDir = dir;
  startHold(() => dirCmd(dir), document.querySelector(`[data-dir="${dir}"]`));
});
document.addEventListener('keyup', (e) => { if (KEYS[e.key.toLowerCase()] === keyDir) { keyDir = null; stopHold(); } });

const bindVal = (id, out) => { const f = () => { $(out).textContent = $(id).value; }; $(id).addEventListener('input', f); f(); };
bindVal('spd', 'spd-val'); bindVal('pl', 'pl-val'); bindVal('pr', 'pr-val');
$('pwm-zero').addEventListener('click', () => { $('pl').value = 0; $('pr').value = 0; bindVal('pl', 'pl-val'); bindVal('pr', 'pr-val'); });
$('m-stop').addEventListener('click', () => { stopHold(); sendCmd({ cmd: 'stop' }); });
$('enc-reset').addEventListener('click', () => sendCmd({ cmd: 'enc_reset' }));
$('estop-on').addEventListener('click', () => { stopHold(); sendCmd({ cmd: 'estop', on: true }); });
$('estop-off').addEventListener('click', () => sendCmd({ cmd: 'estop', on: false }));

function renderMotor(s, v) {
  const mp = s.motor ? Math.round(s.motor.max_pm / 10) : 30;
  if (mp !== maxPct) {
    maxPct = mp;
    document.querySelectorAll('.m-max').forEach((el) => { el.textContent = mp; });
    $('spd').max = mp;
    ['pl', 'pr'].forEach((id) => { $(id).min = -mp; $(id).max = mp; });
  }
  const flags = v.flags || '';
  if (!s.stm32.online) pill($('m-state'), 'STM32 offline', 'bad');
  else if (flags.includes('ESTOP')) pill($('m-state'), 'E-STOP', 'bad');
  else if (flags.includes('MOTOR_EN')) pill($('m-state'), 'motor jalan', 'warn');
  else if (flags.includes('FAILSAFE')) pill($('m-state'), 'failsafe', 'warn');
  else pill($('m-state'), 'siap', 'ok');
  const en = s.encoder;
  $('enc-l').textContent = en ? en.left : '–';
  $('enc-r').textContent = en ? en.right : '–';
  $('enc-d').textContent = en ? en.left - en.right : '–';
}

// ------------------------------------------------ kalibrasi roda & gerak terukur
const NAMA_RODA = { l: 'kiri', r: 'kanan' };
let cekRoda = null;
$('cek-l').addEventListener('click', () => { cekRoda = 'l'; sendCmd({ cmd: 'cek_arah', roda: 'l' }); });
$('cek-r').addEventListener('click', () => { cekRoda = 'r'; sendCmd({ cmd: 'cek_arah', roda: 'r' }); });
$('cek-ya').addEventListener('click', () => sendCmd({ cmd: 'cek_arah_jawab', roda: cekRoda, maju: true }));
$('cek-tidak').addEventListener('click', () => sendCmd({ cmd: 'cek_arah_jawab', roda: cekRoda, maju: false }));

bindVal('jog', 'jog-val'); bindVal('g-spd', 'g-spd-val'); bindVal('g-min', 'g-min-val');
const kalRoda = () => $('kal-roda').value;
$('kal-mulai').addEventListener('click', () => sendCmd({ cmd: 'kal_mulai', roda: kalRoda() }));
$('kal-simpan').addEventListener('click', () => sendCmd({ cmd: 'kal_simpan', roda: kalRoda() }));
const jog = (arah, halus) => () => ({ cmd: 'jog', roda: kalRoda(),
  pm: arah * pm(halus ? Math.max(3, Math.round(Number($('jog').value) / 2)) : Number($('jog').value)) });
bindHold($('jog-maju'), jog(1, false)); bindHold($('jog-mundur'), jog(-1, false));
bindHold($('jog-halus-p'), jog(1, true)); bindHold($('jog-halus-m'), jog(-1, true));

$('g-jalan').addEventListener('click', () => sendCmd({
  cmd: 'gerak_mulai', jenis: $('g-jenis').value, putaran: Number($('g-put').value),
  kecepatan_pm: pm(Number($('g-spd').value)), duty_min_pm: pm(Number($('g-min').value)),
  sinkron: $('g-sinkron').checked }));
$('g-stop').addEventListener('click', () => { stopHold(); sendCmd({ cmd: 'gerak_stop' }); sendCmd({ cmd: 'stop' }); });

const JENIS = { maju: 'Maju', mundur: 'Mundur', belok_kiri: 'Belok kiri', belok_kanan: 'Belok kanan',
                kiri_cw: 'Kiri CW', kiri_ccw: 'Kiri CCW', kanan_cw: 'Kanan CW', kanan_ccw: 'Kanan CCW' };
const sgn = (x) => (x > 0 ? '+' : '') + x;
function tabelHasil(h) {
  const baris = [`<tr><th>Gerak</th><td>${JENIS[h.jenis] || h.jenis} ${h.putaran} put., ${h.kecepatan_pm / 10}%, `
    + `sinkron ${h.sinkron ? 'ON' : 'OFF'}, ${h.durasi_s} s</td></tr>`];
  for (const r of ['l', 'r']) {
    const d = h.roda[r];
    if (!d) continue;
    baris.push(`<tr><th>${NAMA_RODA[r]}</th><td>${d.tercapai} / ${d.target} tick (${d.putaran} put.), `
      + `error ${sgn(d.error_tick)} tick = <b>${sgn(d.error_deg)}°</b></td></tr>`);
  }
  if (h.selisih_deg !== undefined) baris.push(`<tr><th>Selisih kiri−kanan</th><td><b>${sgn(h.selisih_deg)}°</b></td></tr>`);
  return baris.join('');
}
function renderGerak(g) {
  const k = g.kal;
  for (const r of ['l', 'r']) {
    $('k-arah-' + r).innerHTML = k.arah_dicek[r] ? '<span class="t-ok">✓</span>' : '<span class="t-warn">belum</span>';
    $('k-cpr-' + r).textContent = k.cpr[r] || 'belum';
  }
  const c = g.cek;
  $('cek-tanya').hidden = !c || !c.delta;
  if (c && c.delta) { cekRoda = c.roda; $('cek-nama').textContent = NAMA_RODA[c.roda]; $('cek-delta').textContent = `(encoder ${sgn(c.delta)} tick)`; }
  const jr = g.jog[kalRoda()];
  $('jog-roda').textContent = NAMA_RODA[kalRoda()];
  $('jog-tick').textContent = jr ? jr.tick : '–';
  $('jog-put').textContent = jr && jr.putaran !== null ? jr.putaran : '–';

  const siap = k.cpr.l && k.cpr.r && k.arah_dicek.l && k.arah_dicek.r;
  if (g.jalan) pill($('g-state'), 'berjalan', 'warn');
  else if (!siap) pill($('g-state'), 'kalibrasi dulu', 'bad');
  else if (g.pesan && g.pesan !== 'selesai' && g.pesan !== 'berjalan') pill($('g-state'), 'berhenti', 'bad');
  else pill($('g-state'), 'siap', 'ok');
  $('g-jalan').disabled = !!g.jalan;
  const km = g.jalan ? g.jalan.kemajuan : (g.hasil ? Object.fromEntries(Object.entries(g.hasil.roda).map(([r, d]) => [r, d.putaran])) : {});
  $('g-pl').textContent = km.l !== undefined ? km.l : '–';
  $('g-pr').textContent = km.r !== undefined ? km.r : '–';
  $('g-sel').textContent = km.l !== undefined && km.r !== undefined
    ? `${sgn(Math.round((Math.abs(km.l) - Math.abs(km.r)) * 3600) / 10)}°` : '–';
  $('g-hasil').innerHTML = g.hasil ? tabelHasil(g.hasil)
    : `<tr><td class="muted">${g.pesan && g.pesan !== 'berjalan' ? g.pesan : '–'}</td></tr>`;
  $('g-riwayat').innerHTML = g.riwayat.length ? g.riwayat.map((h) =>
    `<tr><td>${JENIS[h.jenis] || h.jenis} ${h.putaran}× ${h.sinkron ? 'S' : '–'}</td><td>`
    + ['l', 'r'].filter((r) => h.roda[r]).map((r) => `${NAMA_RODA[r][0].toUpperCase()} ${sgn(h.roda[r].error_deg)}°`).join(' ')
    + (h.selisih_deg !== undefined ? ` | Δ ${sgn(h.selisih_deg)}°` : '') + '</td></tr>').join('')
    : '<tr><td class="muted">–</td></tr>';
}

// ---------------------------------------------------------------- servo
let svTimer = {};
function sendServo(name) {                         // batasi ~20 perintah/detik per servo
  if (svTimer[name]) return;
  svTimer[name] = setTimeout(() => { svTimer[name] = null; sendCmd({ cmd: 'servo', name, deg: Number($(name).value) }); }, 50);
}
['pan', 'tilt'].forEach((n) => $(n).addEventListener('input', () => { $(n + '-val').textContent = $(n).value; sendServo(n); }));
$('sv-center').addEventListener('click', () => ['pan', 'tilt'].forEach((n) => {
  $(n).value = 90; $(n + '-val').textContent = 90; sendCmd({ cmd: 'servo', name: n, deg: 90 });
}));
$('sv-release').addEventListener('click', () => sendCmd({ cmd: 'servo_release' }));
let pulseTimer = null;
['pmin', 'pmax'].forEach((id) => $(id).addEventListener('input', () => {
  $(id + '-val').textContent = $(id).value;
  clearTimeout(pulseTimer);
  pulseTimer = setTimeout(() => sendCmd({ cmd: 'servo_pulse', min: Number($('pmin').value), max: Number($('pmax').value) }), 200);
}));

function renderServo(sv) {
  if (!sv) return;
  if (sv.error) pill($('sv-state'), 'PCA9685 tidak menjawab', 'bad');
  else if (sv.channels.pan.us === null && sv.channels.tilt.us === null) pill($('sv-state'), 'lepas', '');
  else pill($('sv-state'), 'aktif', 'ok');
  ['pan', 'tilt'].forEach((n) => {
    const c = sv.channels[n];
    $(n + '-us').textContent = c.us === null ? '' : `(${c.us} µs)`;
  });
}

// ----------------------------------------------------------- daya Pi
// Pi 5 menandai under-voltage di bawah ~4,63 V; < 4,9 V saat beban = adaptor/kabel pas-pasan.
const V5_HIST_S = 600, v5Hist = [];
const v5Class = (v) => (v < 4.75 ? 't-bad' : v < 4.95 ? 't-warn' : 't-ok');
function renderPower(t, pw) {
  const v = pw.ext5v_v;
  if (v === null || v === undefined) { $('pi-v5').textContent = '–'; return; }
  v5Hist.push([t, v]);
  while (v5Hist.length && t - v5Hist[0][0] > V5_HIST_S) v5Hist.shift();
  const vmin = Math.min(...v5Hist.map((x) => x[1]));
  $('pi-v5').innerHTML = `<span class="${v5Class(v)}">${v.toFixed(2)} V</span>`
    + (pw.undervolt ? ' <span class="pill bad">UNDER-VOLTAGE</span>' : '');
  $('pi-v5min').innerHTML = `<span class="${v5Class(vmin)}">${vmin.toFixed(2)} V</span>`;
  $('pi-w').textContent = pw.rails_w === null ? '–' : pw.rails_w.toFixed(1) + ' W (tanpa perangkat USB)';
}

// ----------------------------------------------------------- speaker
let spkVolDrag = false;
function renderSpeaker(sp) {
  if (!sp) return;
  if (sp.error) pill($('spk-state'), 'galat', 'bad');
  else if (sp.playing) pill($('spk-state'), 'memutar', 'ok');
  else pill($('spk-state'), 'siap', '');
  $('spk-msg').textContent = sp.error || (sp.playing ? 'Memutar: ' + sp.playing : '');
  $('spk-msg').className = 'small ' + (sp.error ? 't-bad' : 'muted');
  const vol = $('spk-vol');
  vol.max = sp.kalibrasi ? 100 : sp.cap_pct;
  if (!spkVolDrag) vol.value = sp.volume_pct;
  $('spk-vol-val').textContent = spkVolDrag ? vol.value : sp.volume_pct;
  $('spk-vol-db').textContent = `(${fmt(sp.volume_db)} dB)`;
  $('spk-cap').textContent = sp.cap_pct;
  $('spk-cap-db').textContent = `(${fmt(sp.cap_db)} dB)`;
  $('spk-cap-note').textContent = sp.cap_dikalibrasi ? '· hasil kalibrasi' : '· sementara, belum dikalibrasi';
  $('spk-kal-vol').textContent = sp.volume_pct;
  if (sp.kalibrasi) pill($('spk-kal-state'), sp.volume_pct > sp.cap_pct ? 'di atas batas lama' : 'berjalan', 'warn');
  else pill($('spk-kal-state'), sp.cap_dikalibrasi ? 'sudah' : 'belum', sp.cap_dikalibrasi ? 'ok' : '');
}
const spkVol = $('spk-vol');
spkVol.addEventListener('input', () => { spkVolDrag = true; $('spk-vol-val').textContent = spkVol.value; });
spkVol.addEventListener('change', () => { spkVolDrag = false; sendCmd({ cmd: 'spk_volume', pct: Number(spkVol.value) }); });
$('spk-freq').addEventListener('change', () => { $('spk-freq-lain').hidden = $('spk-freq').value !== 'lain'; });
$('spk-sine').addEventListener('click', () => {
  const f = $('spk-freq').value === 'lain' ? Number($('spk-freq-lain').value) : Number($('spk-freq').value);
  sendCmd({ cmd: 'spk_sine', freq: f, ch: $('spk-ch').value, dur: Number($('spk-dur').value) });
});
$('spk-stop').addEventListener('click', () => sendCmd({ cmd: 'spk_stop' }));
$('spk-say').addEventListener('click', () => sendCmd({ cmd: 'spk_say', text: $('spk-text').value }));
[['spk-kal-naik', 'naik'], ['spk-kal-turun', 'turun'], ['spk-kal-uji', 'uji'], ['spk-kal-aman', 'batas_aman'],
 ['spk-kal-pecah', 'batas_pecah'], ['spk-kal-reset', 'reset']].forEach(([id, aksi]) =>
  $(id).addEventListener('click', () => sendCmd({ cmd: 'spk_kal', aksi })));

// ----------------------------------------------------------- jaringan
const NW_CLS = { 'sangat baik': 'ok', 'baik': 'ok', 'cukup': 'warn', 'buruk': 'bad', 'sangat buruk': 'bad',
  'tidak tersambung': 'bad' };
let nwScanKey = '', nwSavedKey = '';
function nwRows(tb, rows, cols, empty) {
  tb.textContent = '';
  if (!rows || !rows.length) {
    const tr = document.createElement('tr'), td = document.createElement('td');
    td.colSpan = cols; td.className = 'muted'; td.textContent = empty; tr.appendChild(td); tb.appendChild(tr); return;
  }
  for (const [ssid, cells, cls] of rows) {
    const tr = document.createElement('tr');
    cells.forEach((c, i) => { const td = document.createElement('td'); td.textContent = c;   // SSID = teks, bukan HTML
      if (i === 1 && cls) td.className = cls; tr.appendChild(td); });
    tr.addEventListener('click', () => { $('nw-f-ssid').value = ssid; });
    tb.appendChild(tr);
  }
}
function renderNet(n) {
  if (!n || !n.wifi) return;
  const w = n.wifi;
  pill($('nw-state'), w.label, NW_CLS[w.label] || '');
  $('nw-dbm').textContent = w.tersambung && w.dbm !== undefined ? w.dbm : '–';
  const bar = $('nw-bar'); bar.className = 'sig ' + (w.bar >= 3 ? 't-ok' : w.bar === 2 ? 't-warn' : 't-bad');
  bar.querySelectorAll('i').forEach((d, i) => d.classList.toggle('on', w.tersambung && i < Math.max(1, w.bar)));
  $('nw-ssid').textContent = w.tersambung ? w.ssid : 'tidak tersambung';
  $('nw-band').textContent = w.tersambung ? `${w.ghz} GHz · ${w.tx_mbit ?? '–'} Mbit/s` : '–';
  $('nw-ip').textContent = (w.ip || []).join(', ') || '–';
  const p = n.ping || {};
  $('nw-ping').textContent = p.gateway ? (p.ms === null ? 'tidak menjawab' : `${fmt(p.ms, 1)} ms`)
    + (p.median_ms !== null ? ` (median ${fmt(p.median_ms, 1)})` : '') : 'tidak ada router';
  $('nw-loss').textContent = p.hilang_pct === null || p.hilang_pct === undefined ? '–' : p.hilang_pct + ' %';
  $('nw-loss').className = p.hilang_pct > 10 ? 't-bad' : p.hilang_pct > 0 ? 't-warn' : '';
  $('nw-eth').textContent = n.eth.kabel ? 'kabel terpasang · ' + (n.eth.ip.join(', ') || 'tanpa IP')
    : 'kabel tidak terpasang' + (n.eth.ip.length ? ' · ' + n.eth.ip.join(', ') : '');
  $('nw-ts').textContent = (n.tailscale || []).join(', ') || 'tidak aktif';
  const a = n.aksi;
  if (!n.helper) { pill($('nw-aksi'), 'pembantu belum terpasang', 'bad'); $('nw-aksi-txt').textContent = ''; }
  else if (!a) { pill($('nw-aksi'), 'siap', 'ok'); $('nw-aksi-txt').textContent = ''; }
  else {
    const lbl = { berjalan: ['berpindah…', 'warn'], berhasil: ['berhasil', 'ok'], gagal: ['gagal', 'bad'] }[a.state] || [a.state, ''];
    pill($('nw-aksi'), lbl[0], lbl[1]);
    const jam = new Date(a.t * 1000).toLocaleTimeString('id-ID', { hour: '2-digit', minute: '2-digit' });
    $('nw-aksi-txt').textContent = a.state === 'gagal' ? `${jam} · ke '${a.ssid}': ${a.pesan}`
      : `${jam} · '${a.semula || '–'}' → '${a.ssid}'`;
  }
  $('nw-scan-t').textContent = n.scan_t ? 'scan ' + new Date(n.scan_t * 1000).toLocaleTimeString('id-ID') : '';
  const sk = JSON.stringify(n.scan);
  if (sk !== nwScanKey) { nwScanKey = sk;
    if (n.scan) nwRows($('nw-scan-list'), n.scan.map(x => { const [l] = label_dbm(x.dbm);
      return [x.ssid, [x.ssid, `${x.dbm} dBm · ${l}`, `${x.ghz} GHz`, x.keamanan], NW_CLS[l]]; }), 4, 'tidak ada jaringan'); }
  const vk = JSON.stringify(n.tersimpan);
  if (vk !== nwSavedKey) { nwSavedKey = vk;
    nwRows($('nw-saved'), (n.tersimpan || []).map(x => [x.ssid, [x.ssid, x.berpassword ? 'ada' : 'terbuka',
      x.dari_web ? 'web' : x.file]]), 3, n.tersimpan ? 'belum ada' : '–'); }
}
function label_dbm(d) {
  return d >= -60 ? ['sangat baik'] : d >= -67 ? ['baik'] : d >= -75 ? ['cukup'] : d >= -80 ? ['buruk'] : ['sangat buruk'];
}
function nwForm(cmd, perluPw) {
  const ssid = $('nw-f-ssid').value.trim(), web = $('nw-f-web').value;
  if (!ssid) { showNotice('Isi SSID dulu (klik baris hasil scan / tersimpan)'); return; }
  if (perluPw && !web) { showNotice('Isi password web untuk konfirmasi'); return; }
  const msg = { cmd, ssid, web_pw: web };
  if (cmd === 'wifi_add') msg.wifi_pw = $('nw-f-pw').value;
  if (cmd === 'wifi_sambung') msg.perlu_internet = $('nw-f-inet').checked;
  sendCmd(msg);
  $('nw-f-web').value = '';
  if (cmd === 'wifi_add') $('nw-f-pw').value = '';
}
$('nw-scan').addEventListener('click', () => { if (sendCmd({ cmd: 'wifi_scan' })) showNotice('Memindai…'); });
$('nw-add').addEventListener('click', () => nwForm('wifi_add', true));
$('nw-connect').addEventListener('click', () => nwForm('wifi_sambung', true));
$('nw-del').addEventListener('click', () => nwForm('wifi_hapus', true));
