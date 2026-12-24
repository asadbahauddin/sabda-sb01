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
}

// ----------------------------------------------------------- websocket
let retry = 0;
function connect() {
  const ws = new WebSocket((location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + '/ws');
  ws.onopen = () => { retry = 0; pill($('conn'), 'terhubung', 'ok'); };
  ws.onmessage = (ev) => render(JSON.parse(ev.data));
  ws.onclose = (ev) => {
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
