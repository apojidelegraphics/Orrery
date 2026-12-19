/* Orrery: live view of your Hermes agents. Data comes from the Orrery core via window.orrery
   (the desktop app's bridge, or web-bridge.js on the phone/web version). */
const S = window.OrreryShared, PL = window.OrreryPlanets;
const $ = (id) => document.getElementById(id);
const state = { agents: [], overview: null, routines: [], handoffs: [], health: [], phone: null, sel: null, open: false, hover: null,
  dur: '2h', view: 'system', orbitCfg: {}, rings: S.DEFAULT_RINGS, planets: {}, coreInfo: {}, zoom: { v: 0, from: 0, to: 0, at: 0 } };
const store = { get(k) { try { return localStorage.getItem(k); } catch (_) { return null; } }, set(k, v) { try { localStorage.setItem(k, v); } catch (_) {} } };

// ---------- starfield ----------
function drawSky() {
  const c = $('sky'), x = c.getContext('2d'), d = devicePixelRatio || 1, W = innerWidth, H = Math.max(innerHeight, document.body.scrollHeight);
  c.width = W * d; c.height = innerHeight * d; x.setTransform(d, 0, 0, d, 0, 0);
  const g = x.createRadialGradient(W * .5, innerHeight * .5, 40, W * .5, innerHeight * .5, W * .85);
  g.addColorStop(0, '#121a2f'); g.addColorStop(.5, '#0a0f1d'); g.addColorStop(1, '#05070d'); x.fillStyle = g; x.fillRect(0, 0, W, H);
  let s = 7; const r = () => (s = (s * 16807) % 2147483647) / 2147483647;
  for (let i = 0; i < 320; i++) { x.fillStyle = `rgba(220,230,255,${r() * .6 + .1})`; x.beginPath(); x.arc(r() * W, r() * innerHeight, r() * 1.2 + .2, 0, 7); x.fill(); }
}
drawSky(); addEventListener('resize', drawSky);

function toast(msg) { const t = $('toast'); t.textContent = msg; t.classList.add('on'); clearTimeout(toast.t); toast.t = setTimeout(() => t.classList.remove('on'), 2600); }
// 1.1.2: "working" means the same everywhere (app, display board, widget, Discord dot): busy now or active in the last few minutes
function isWorking(a) { return a.working != null ? !!a.working : a.status.kind === 'task'; }
async function call(path, body) {
  const r = await window.orrery.api(path, body);
  if (r.error) { const e = new Error(r.error); e.data = r.data; throw e; }
  return r.data;
}

// ---------- data ----------
async function refresh() {
  try {
    const [agents, overview] = await Promise.all([call('/api/agents'), call('/api/overview')]);
    state.agents = agents; state.overview = overview; state.orbitCfg = overview.orbit || {}; state.rings = (overview.rings && overview.rings.length) ? overview.rings : S.DEFAULT_RINGS;
    if (state.sel && !agents.find((a) => a.name === state.sel)) { state.sel = null; state.open = false; }
    $('overlay').hidden = true;
    if (window.orrery.ok) window.orrery.ok();
    renderSystem();
    if (!state.limitsAt || Date.now() - state.limitsAt > 120e3) { state.limitsAt = Date.now(); call('/api/limits').then((l) => { state.limits = l; renderSystemLimits(); if (state.view === 'usage') renderLimits(); }).catch(() => {}); }
    if (window.OrrerySetup && (!state.setupAt || Date.now() - state.setupAt > 60e3) && state.view !== 'agents') { state.setupAt = Date.now(); window.OrrerySetup.load(); }
    if (state.view !== 'system') await loadView(state.view);
  } catch (e) {
    showProblem(e.message);
  }
}
async function loadView(v) {
  try {
    if (v === 'routines') { state.routines = await call('/api/routines'); renderRoutines(); }
    if (v === 'handoffs') { state.handoffs = await call('/api/handoffs'); renderHandoffs(); }
    if (v === 'health') { state.health = await call('/api/health'); renderHealth(); if (window.OrreryMore && !state.checksAt) { state.checksAt = 1; window.OrreryMore.checkups(); } }
    if (v === 'statuses') renderStatuses();
    if (v === 'chat' && window.OrreryMore && !(document.activeElement && document.activeElement.id === 'chat-in') && !window.OrreryMore.M.chat.busy && !window.OrreryMore.M.chat.data) await window.OrreryMore.chat();
    if (v === 'agents' && window.OrrerySetup && !window.OrrerySetup.isOpen() && !(document.activeElement && document.activeElement.closest && document.activeElement.closest('#agents'))) await window.OrrerySetup.load();
    if (v === 'phone' && !state.sharing && !(document.activeElement && document.activeElement.id === 'ph-addr')) { state.phone = await call('/api/phone').catch(() => null); renderPhone(); pollPhone(); }
    if (v === 'activity') { state.activity = await call('/api/activity?limit=120'); renderActivity(); }
    if (v === 'usage') { state.usage = await call('/api/usage'); renderUsage(); if (window.OrreryMore) { window.OrreryMore.costs(); window.OrreryMore.nexusUse(); } call('/api/limits').then((l) => { state.limits = l; renderLimits(); renderSystemLimits(); }).catch(() => {}); }
    if (v === 'logs' && ($('log-live').checked || !$('logs').textContent)) await loadLogs();
    if (v === 'settings' && !(document.activeElement && document.activeElement.closest && document.activeElement.closest('#settings'))) {
      state.settings = await call('/api/settings'); renderSettings();
    }
  } catch (e) { showProblem(e.message); }
}
async function showProblem(code) {
  if (code === 'starting') return;
  const info = await window.orrery.info();
  $('core-dot').classList.remove('ok'); $('core-label').textContent = info.web ? 'Not connected' : 'Core not running';
  if (info.web) { window.orrery.problem && window.orrery.problem(code); return; }
  $('overlay').hidden = false;
  const missing = code === 'core-missing';
  $('ov-title').textContent = missing ? "Can't find the Orrery core" : 'The Orrery core stopped';
  $('ov-body').textContent = missing
    ? 'The app talks to your agents through the small Orrery core. Install it once, then press Try again:'
    : `It didn't start or stopped answering (${code}). The details are in the log below. Try again, or reinstall:`;
  $('ov-code').textContent = (info.platform === 'win32'
    ? 'powershell -ExecutionPolicy Bypass -File scripts\\install.ps1'
    : 'cd ~/Developer/Orrery && npm run install-app') + `\n\nLog: ${info.log}\nHermes home: ${info.hermes}`;
}

// ---------- system view ----------
function ballStyle(i, extra) { const c = S.colors(i); return `background:radial-gradient(circle at 34% 30%,${c[0]},${c[1]} 45%,${c[2]});${extra || ''}`; }
function renderSystem() {
  const A = state.agents, o = state.overview || {}, info = state.coreInfo || {};
  $('core-dot').classList.add('ok');
  $('core-label').innerHTML = info.web ? `${info.core === 'demo' ? 'Demo' : 'Connected'}<br><button id="forget" style="color:var(--dim);padding:0;text-decoration:underline">switch</button>`
    : `Core connected<br><span style="color:var(--dim)">${S.esc(info.core || '')} · v${S.esc(o.version || '')}</span>`;
  $('n-agents').textContent = A.length || '';
  $('n-routines').textContent = o.routines || '';
  $('n-handoffs').textContent = o.handoffs_open || '';
  const working = A.filter(isWorking).length, custom = A.filter((a) => a.status.kind === 'custom').length;
  const h = new Date().getHours(), part = h < 5 ? 'Late night' : h < 12 ? 'morning' : h < 17 ? 'afternoon' : 'evening';
  $('sys-sub').textContent = `${h < 5 ? part : new Date().toLocaleDateString([], { weekday: 'long' }) + ' ' + part} · ${A.length} agents in orbit · ${working} working`;
  $('chips').innerHTML = (o.platforms || []).map((p) => `<span class="chip"><span class="d"></span>${S.esc(p[0].toUpperCase() + p.slice(1))}</span>`).join('');
  $('n-statuses').textContent = custom || '';
  const gw = o.gateway || {}, gv = $('st-gateway');
  gv.className = 'v ' + (gw.online ? 'on' : gw.online === false ? 'off' : '');
  gv.innerHTML = gw.online ? `Online<small>${S.esc(gw.detail && gw.detail !== 'running' ? gw.detail : '')}</small>` : gw.online === false ? 'Offline' : '<small style="margin:0">unknown</small>';
  $('st-tokens').innerHTML = `${fmtTok(o.tokens_today || 0)}<small id="st-plan">${A.length} agents</small>`;
  renderSystemLimits();
  spark($('st-spark'), o.hourly || []);
  const needs = (o.handoffs || []).filter((h) => h.status === 'open' && /^(you|me|lucas|user)$/i.test(h.receiver || '')).length;
  $('st-handoffs').innerHTML = `${o.handoffs_open || 0}<small>${needs ? needs + ' needs you' : 'open'}</small>`;
  const next = A.map((a) => a.next_routine).filter(Boolean).sort((a, b) => a.at.localeCompare(b.at))[0];
  $('st-next').innerHTML = next ? `${new Date(next.at).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}<small>${S.esc(next.name)}</small>` : '—';
  const feed = [...(o.handoffs || []).map((h) => `<div><b>${S.esc(h.sender)} → ${S.esc(h.receiver)}</b> · ${S.esc(h.title)} · <span class="${h.status === 'done' ? 'ok' : 'k-task'}">${S.esc(h.status)}</span></div>`),
    ...(o.alerts || []).map((t) => `<div class="w">⚠ ${S.esc(t)}</div>`)];
  $('feed').hidden = !feed.length; $('feed').innerHTML = feed.join('');
  renderBanner(o);
  $('roster').innerHTML = A.map((a, i) => {
    const live = a.live && a.live.text && a.live.text !== a.status.text ? ` · <span style="color:var(--mint)">live: ${S.esc(a.live.text)}</span>` : '';
    return `<button class="orow${a.name === state.sel ? ' sel' : ''}" data-agent="${S.esc(a.name)}"><span class="ball" style="${ballStyle(i)}"></span><span style="min-width:0"><div class="nm">${S.esc(a.title)}<span>${S.esc(a.role || '')}</span>${isWorking(a) ? '<i class="wk-tag">working</i>' : ''}</div><div class="st"><span class="pdot ${S.esc(a.presence || '')}" title="${S.esc(a.presence || '')}"></span><b class="k-${a.status.kind}">${S.kindLabel(a.status.kind)}${a.status.kind === 'custom' && a.status.left ? ' · ' + a.status.left : ''}</b> · ${S.esc(a.status.text || 'nothing set')}${live}</div></span><span class="tk">${a.tokens_today ? fmtTok(a.tokens_today) : ''}</span></button>`;
  }).join('') || '<div class="empty">No agents found in your Hermes home.</div>';
  if (state.view === 'statuses') renderStatuses();
  A.forEach((a, i) => { if (!state.planets[a.name]) state.planets[a.name] = PL.make(a.name, S.colors(i), i); });
  renderPanel();
}

function renderBanner(o) {
  const b = $('banner');
  let msg = '', btn = '';
  if (o.legacy_live_status) {
    msg = 'Discord is still showing the <b>older live-status plugin</b>, not Orrery. Hand control to Orrery to make your statuses here go live.';
    btn = '<button class="go" id="takeover">Hand control to Orrery</button>';
  } else if (!o.daemon) {
    msg = 'Orrery\'s status service isn\'t running, so changes here won\'t reach Discord or Telegram yet.';
    btn = '<button class="go" id="takeover">Start it</button>';
  } else if (o.daemon_problem) {
    msg = `Orrery's status service can't reach a platform: <b>${S.esc(o.daemon_problem)}</b>. It keeps retrying.`;
    btn = '<button class="go" id="takeover">Repair</button>';
  }
  if (state.coreInfo.web) btn = '';
  b.hidden = !msg;
  if (msg) b.innerHTML = `<div class="msg">${msg}</div>${btn}`;
}

function renderPanel() {
  const i = state.agents.findIndex((a) => a.name === state.sel), a = state.agents[i];
  const open = !!(a && state.open);
  $('rp').classList.toggle('open', open); $('rp').setAttribute('aria-hidden', String(!open));
  $('hint').style.opacity = state.sel ? 0 : 1;
  if (!a) return;
  $('rp-ball').setAttribute('style', ballStyle(i, 'box-shadow:0 0 24px rgba(143,184,255,.25)'));
  $('rp-name').textContent = a.title;
  $('rp-sub').textContent = a.platforms.map((p) => p[0].toUpperCase() + p.slice(1)).join(', ') || 'no platforms';
  const lv = a.live;
  $('rp-live').innerHTML = lv
    ? `Live now${lv.source === 'live-status' ? ' <span class="warn">(old live-status plugin)</span>' : ''}: <b>${S.esc(lv.text || '—')}</b>${lv.text !== a.status.text ? `<br>Orrery will show: ${S.esc(a.status.text || '—')}` : ''}`
    : `Orrery shows: <b>${S.esc(a.status.text || '—')}</b> <span class="warn">(not live on the platforms yet)</span>`;
  if (document.activeElement !== $('rp-rotate')) $('rp-rotate').value = a.rotate_minutes || 20;
  const t = $('rp-timeline');
  if (a.status.kind === 'custom' && a.status.until) {
    t.hidden = false;
    const end = new Date(a.status.until).getTime(), start = a.status.set_at ? new Date(a.status.set_at).getTime() : end - 3600e3;
    const f = Math.max(0, Math.min(1, (Date.now() - start) / Math.max(1, end - start)));
    $('tl-fill').style.width = (f * 100) + '%'; $('tl-knob').style.left = (f * 100) + '%';
    $('tl-a').textContent = `${a.status.left} left`;
    $('tl-b').textContent = `${new Date(a.status.until).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })} → defaults`;
  } else t.hidden = true;
  $('rp-defs').innerHTML = a.defaults.map((d, k) => `<div class="drow"><span class="txt">${S.esc(d)}</span>${d === a.status.next_default ? '<span class="now">next</span>' : ''}<button data-up="${k}" title="Move up">↑</button><button data-down="${k}" title="Move down">↓</button><button data-del="${k}" title="Remove">×</button></div>`).join('') || '<div class="drow" style="color:var(--dim)">No defaults yet. Add one below.</div>';
  renderDrawerExtras(a);
  $('rp-where').innerHTML = a.platforms.map((p) => { const w = S.WHERE[p] || [p, 'no', 'no status']; return `<span>${w[0]}</span><span class="${w[1]}">${w[2]}</span>`; }).join('') || '<span class="no">No platforms connected</span><span></span>';
}

function fmtTok(n) { return n >= 1e6 ? (n / 1e6).toFixed(n >= 1e7 ? 0 : 1) + 'M' : n >= 1e3 ? Math.round(n / 1e3) + 'k' : String(n); }
function spark(svg, hourly) {
  const h = new Date().getHours(), pts = hourly.slice(0, h + 1); let acc = 0; const cum = pts.map((v) => (acc += v));
  const max = Math.max(1, acc), n = Math.max(1, cum.length - 1);
  svg.innerHTML = cum.length > 1 ? `<polyline fill="none" stroke="#d9b26f" stroke-width="1.6" stroke-linejoin="round" points="${cum.map((v, i) => `${(i / n) * 120},${28 - (v / max) * 26}`).join(' ')}"/>` : '';
}

async function renderDrawerExtras(a) {
  $('rp-today').innerHTML = `<span>Tokens</span><span>${fmtTok(a.tokens_today || 0)}</span><span>Presence</span><span><span class="pdot ${S.esc(a.presence || '')}"></span>${S.esc(a.presence || '—')}</span>${a.role ? `<span>Role</span><span>${S.esc(a.role)}</span>` : ''}${a.next_routine ? `<span>Next routine</span><span>${S.esc(a.next_routine.name)} · ${new Date(a.next_routine.at).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}</span>` : ''}`;
  const now = Date.now();
  if (!state.activity || now - (state.activityAt || 0) > 30e3) { try { state.activity = await call('/api/activity?limit=120'); state.activityAt = now; } catch (_) { state.activity = state.activity || []; } }
  const mine = (state.activity || []).filter((r) => r.agent === a.name).slice(0, 4);
  $('rp-recent').innerHTML = mine.map((r) => `<div><span>${r.live ? '<span class="pdot"></span>' : ''}${S.esc(r.title)}</span><span class="m">${ago(r.at)}</span></div>`).join('') || '<div class="m">No conversations in the last 3 days.</div>';
}

// ---------- orbit (canvas) ----------
let TILT = 0.5;
const ZOOM_MS = 650, ZOOM_SCALE = 2.1;
// Zoom toward the planet you click (and back out when the drawer closes).
function zoomTo(on) {
  const z = state.zoom, now = performance.now();
  if ((z.to === 1) === on) return;
  z.from = z.v; z.to = on ? 1 : 0; z.at = now;
}
function zoomNow(now) {
  const z = state.zoom, k = Math.min(1, (now - z.at) / ZOOM_MS);
  z.v = z.from + (z.to - z.from) * S.ease(k);
  return z.v;
}
const cv = $('orbit'), cx2 = cv.getContext('2d');
let hits = [], shift = 0, t0 = performance.now();

function geometry() {
  const W = cv.clientWidth, H = cv.clientHeight, mobile = innerWidth <= 760;
  TILT = mobile ? 0.64 : 0.5;
  const want = state.open && !mobile && !state.zoom.to ? -Math.min(parseInt(getComputedStyle(document.documentElement).getPropertyValue('--drawer')) / 2, W * .25) : 0;
  shift += (want - shift) * .12;
  const rx = Math.min(W * .45, (H * .44) / TILT), cx = W / 2 + shift, cy = H / 2;
  return { W, H, cx, cy, rx, mobile };
}

function frame(now) {
  if (state.view === 'system' && cv.clientWidth) drawOrbit(now - t0);
  requestAnimationFrame(frame);
}

function ringLabel(ctx, txt, x, y) { ctx.fillStyle = 'rgba(139,146,168,.55)'; ctx.font = '600 9.5px Inter, sans-serif'; ctx.textAlign = 'center'; ctx.fillText(txt.split('').join(String.fromCharCode(8202)), x, y); }

function drawOrbit(t) {
  const d = devicePixelRatio || 1, g = geometry(), { W, H, cx, cy, rx } = g, ctx = cx2;
  if (cv.width !== Math.round(W * d) || cv.height !== Math.round(H * d)) { cv.width = Math.round(W * d); cv.height = Math.round(H * d); }
  ctx.setTransform(d, 0, 0, d, 0, 0); ctx.clearRect(0, 0, W, H);
  const A = state.agents, n = A.length, RL = state.rings, NR = RL.length;
  // camera: zoom toward the selected planet (computed below once we know where it is)
  const zv = zoomNow(t + t0);
  // nebula glow behind the system
  const neb = ctx.createRadialGradient(cx, cy, 0, cx, cy, rx * 1.1);
  neb.addColorStop(0, 'rgba(120,110,200,.10)'); neb.addColorStop(.5, 'rgba(60,90,170,.05)'); neb.addColorStop(1, 'rgba(0,0,0,0)');
  ctx.fillStyle = neb; ctx.fillRect(0, 0, W, H);
  // positions (needed first, so the camera can follow the selected planet)
  const rings = A.map((a, i) => S.ringFor(i, n, state.orbitCfg, a.name, RL));
  const base = g.mobile ? Math.max(9, rx * .055) : Math.max(14, Math.min(40, rx * .06));
  const P = A.map((a, i) => {
    const ring = rings[i], R = S.ringRadius(ring, NR) * rx;
    const mates = S.ringOrder(A.filter((_, j) => rings[j] === ring).map((b) => b.name), state.orbitCfg[(RL[ring] || {}).id]), k = mates.indexOf(a.name);
    const speed = S.ringSpeed(ring, NR) * (isWorking(a) ? 1.8 : 1);
    const ang = (k / mates.length) * Math.PI * 2 + ring * 1.1 + t * speed;
    const x = cx + R * Math.cos(ang), y = cy + R * TILT * Math.sin(ang);
    const depth = (Math.sin(ang) + 1) / 2;                      // 0 = far, 1 = near
    const r = base * (0.72 + 0.42 * depth) * (ring === 0 ? 1.12 : ring === NR - 1 && NR > 1 ? .9 : 1) * (a.name === state.sel ? 1.12 : 1);
    return { a, i, R, ang, x, y, r, depth, speed };
  });
  const focus = P.find((q) => q.a.name === state.sel);
  const cam = { s: 1, fx: 0, fy: 0, px: 0, py: 0 };
  if (focus && zv > 0.001) {
    const fx = g.mobile ? W / 2 : (state.open ? W * .3 : W / 2), fy = g.mobile ? H * .4 : H / 2;
    // the camera glides to a newly picked planet instead of jumping
    const cp = state.camP && zv > .02 ? state.camP : { x: focus.x, y: focus.y };
    cp.x += (focus.x - cp.x) * .16; cp.y += (focus.y - cp.y) * .16; state.camP = cp;
    cam.s = 1 + (ZOOM_SCALE - 1) * zv; cam.px = cp.x; cam.py = cp.y;
    cam.fx = cp.x + (fx - cp.x) * zv; cam.fy = cp.y + (fy - cp.y) * zv;
  }
  state.cam = cam;
  ctx.save();
  if (cam.s !== 1) { ctx.translate(cam.fx, cam.fy); ctx.scale(cam.s, cam.s); ctx.translate(-cam.px, -cam.py); }
  // orbit rings
  RL.forEach((rg, i) => {
    const a = rx * S.ringRadius(i, NR), b = a * TILT, spd = S.ringSpeed(i, NR);
    const lg = ctx.createLinearGradient(cx - a, 0, cx + a, 0);
    lg.addColorStop(0, 'rgba(160,180,235,.06)'); lg.addColorStop(.5, 'rgba(190,205,245,.30)'); lg.addColorStop(1, 'rgba(160,180,235,.06)');
    ctx.strokeStyle = lg; ctx.lineWidth = 1.2; ctx.setLineDash(i === 1 ? [2, 6] : []);
    ctx.beginPath(); ctx.ellipse(cx, cy, a, b, 0, 0, Math.PI * 2); ctx.stroke(); ctx.setLineDash([]);
    for (let k = 0; k < 36; k++) {        // slow-moving tick marks give the rings depth
      const ang = k / 36 * Math.PI * 2 + t * spd * .35, px = cx + a * Math.cos(ang), py = cy + b * Math.sin(ang);
      ctx.fillStyle = `rgba(200,212,250,${.08 + .18 * (Math.sin(ang) + 1) / 2})`; ctx.beginPath(); ctx.arc(px, py, .9, 0, 7); ctx.fill();
    }
    if ((!g.mobile || i === NR - 1) && zv < .5) { ctx.globalAlpha = 1 - zv * 2; ringLabel(ctx, String(rg.name || '').toUpperCase(), cx, cy - b - 8); ctx.globalAlpha = 1; }
  });
  const sunR = Math.max(20, Math.min(52, rx * .075));
  hits = [];
  const drawOne = (q) => {
    const { a, i, R, ang, x, y, r } = q, p = state.planets[a.name]; if (!p) return;
    const sel = a.name === state.sel, hov = a.name === state.hover, work = isWorking(a), custom = a.status.kind === 'custom';
    const col = S.colors(i)[1];
    // comet-like trail along the orbit
    for (let k = 1; k <= 26; k++) {
      const aa = ang - k * .018 * (work ? 1.6 : 1);
      ctx.strokeStyle = col; ctx.globalAlpha = (1 - k / 26) * (work ? .5 : .22); ctx.lineWidth = r * .18 * (1 - k / 30);
      ctx.beginPath(); ctx.moveTo(cx + R * Math.cos(aa + .018), cy + R * TILT * Math.sin(aa + .018)); ctx.lineTo(cx + R * Math.cos(aa), cy + R * TILT * Math.sin(aa)); ctx.stroke();
    }
    ctx.globalAlpha = 1;
    let lx = cx - x, ly = cy - y; const ll = Math.hypot(lx, ly) || 1; lx /= ll; ly /= ll;
    if (work) { const k = (t / 45) % 14; ctx.strokeStyle = col; ctx.globalAlpha = (1 - k / 14) * .7; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.arc(x, y, r * 1.35 + k * 1.6, 0, 7); ctx.stroke(); ctx.globalAlpha = 1; }
    PL.moons(ctx, p, x, y, r, t, false, lx, ly);
    PL.draw(ctx, p, x, y, r, t, lx, ly);
    PL.moons(ctx, p, x, y, r, t, true, lx, ly);
    if (custom && a.status.until) {
      const rr = r * 1.42 + 4, total = new Date(a.status.until) - new Date(a.status.set_at || Date.now() - 3600e3);
      const f = Math.max(0.02, Math.min(1, (new Date(a.status.until) - Date.now()) / (total || 1)));
      ctx.lineCap = 'round'; ctx.lineWidth = 3;
      ctx.strokeStyle = 'rgba(243,217,164,.16)'; ctx.beginPath(); ctx.arc(x, y, rr, 0, 7); ctx.stroke();
      ctx.strokeStyle = '#f3d9a4'; ctx.beginPath(); ctx.arc(x, y, rr, -Math.PI / 2, -Math.PI / 2 + f * Math.PI * 2); ctx.stroke(); ctx.lineCap = 'butt';
    }
    if (sel || hov) { ctx.strokeStyle = sel ? 'rgba(243,217,164,.9)' : 'rgba(243,217,164,.45)'; ctx.lineWidth = 1.4; ctx.setLineDash([3, 4]); ctx.beginPath(); ctx.arc(x, y, r * 1.42 + (custom ? 10 : 4), t / 900, t / 900 + Math.PI * 2); ctx.stroke(); ctx.setLineDash([]); }
    // labels
    ctx.textAlign = 'center'; ctx.shadowColor = 'rgba(0,0,0,.8)'; ctx.shadowBlur = 6;
    ctx.font = `${sel ? 700 : 600} ${Math.round((g.mobile ? 9.5 : 11) + q.depth * (g.mobile ? 1.5 : 2.5))}px Inter, sans-serif`;
    ctx.fillStyle = sel ? '#f3d9a4' : `rgba(236,232,222,${.7 + q.depth * .3})`;
    const ly0 = y + Math.max(r * (p.ringed ? 1.15 : 1), custom ? r * 1.42 + 6 : 0, (sel || hov) ? r * 1.42 + 6 : 0) + 15;
    ctx.fillText(a.title, x, ly0);
    if ((work || custom) && !g.mobile) { ctx.font = '600 9.5px Inter, sans-serif'; ctx.fillStyle = work ? '#8fb8ff' : '#d9b26f'; ctx.fillText(work ? 'WORKING' : `CUSTOM · ${a.status.left || ''}`, x, ly0 + 13); }
    ctx.shadowBlur = 0;
    const sx = cam.s === 1 ? x : cam.fx + (x - cam.px) * cam.s, sy = cam.s === 1 ? y : cam.fy + (y - cam.py) * cam.s;
    hits.push({ name: a.name, x: sx, y: sy, r: Math.max(r * 1.5 * cam.s, 22) });
  };
  P.filter((q) => q.y < cy).sort((a, b) => a.y - b.y).forEach(drawOne);
  // the sun (you)
  const pulse = 1 + Math.sin(t / 1400) * .04;
  const cor = ctx.createRadialGradient(cx, cy, sunR * .5, cx, cy, sunR * 4.2 * pulse);
  cor.addColorStop(0, 'rgba(255,226,160,.55)'); cor.addColorStop(.25, 'rgba(255,200,120,.18)'); cor.addColorStop(1, 'rgba(255,190,110,0)');
  ctx.fillStyle = cor; ctx.beginPath(); ctx.arc(cx, cy, sunR * 4.2 * pulse, 0, 7); ctx.fill();
  ctx.save(); ctx.translate(cx, cy); ctx.rotate(t / 16000);
  for (let k = 0; k < 16; k++) { const a = k / 16 * Math.PI * 2, l = k % 2 ? 1.55 : 1.9; ctx.strokeStyle = 'rgba(255,222,160,.22)'; ctx.lineWidth = 1.6; ctx.lineCap = 'round'; ctx.beginPath(); ctx.moveTo(Math.cos(a) * sunR * 1.25, Math.sin(a) * sunR * 1.25); ctx.lineTo(Math.cos(a) * sunR * l, Math.sin(a) * sunR * l); ctx.stroke(); }
  ctx.restore(); ctx.lineCap = 'butt';
  const sg = ctx.createRadialGradient(cx - sunR * .25, cy - sunR * .3, sunR * .1, cx, cy, sunR);
  sg.addColorStop(0, '#fffaf0'); sg.addColorStop(.35, '#fbe6b8'); sg.addColorStop(.75, '#e9c27c'); sg.addColorStop(1, '#b8873f');
  ctx.fillStyle = sg; ctx.beginPath(); ctx.arc(cx, cy, sunR, 0, 7); ctx.fill();
  ctx.fillStyle = 'rgba(139,146,168,.9)'; ctx.font = '600 10px Inter, sans-serif'; ctx.textAlign = 'center'; ctx.fillText('Y O U', cx, cy + sunR * 1.9 + 14);
  P.filter((q) => q.y >= cy).sort((a, b) => a.y - b.y).forEach(drawOne);
  ctx.restore();
  hits.reverse();                         // front-most first for clicks
  // callout for the hovered (or selected, when the drawer is closed) planet
  const show = state.hover || (!state.open && state.sel), q = P.find((p) => p.a.name === show), c = $('callout');
  if (q && !g.mobile && zv < .05) {
    const a = q.a; c.hidden = false;
    const html = `<div class="t"><span class="ball" style="width:12px;height:12px;${ballStyle(q.i)}"></span>${S.esc(a.title)} <small>${a.platforms.map((p) => S.SHORT[p] || p).join(' ')}</small></div><div class="s">${S.esc(a.status.text || 'No status')}</div><div class="m"><span class="k-${a.status.kind}">${S.kindLabel(a.status.kind)}${a.status.left ? ' · ' + a.status.left + ' left' : ''}</span><span>${a.next_routine ? '◷ ' + S.esc(a.next_routine.name) : ''}</span></div>`;
    if (c.dataset.html !== html) { c.innerHTML = html; c.dataset.html = html; }
    const left = q.x + q.r * 1.6 + 250 < W ? q.x + q.r * 1.6 + 8 : q.x - q.r * 1.6 - 248;
    c.style.left = Math.max(8, left) + 'px'; c.style.top = Math.max(8, Math.min(H - 110, q.y - 40)) + 'px';
  } else c.hidden = true;
}

function hitTest(e) {
  const r = cv.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top;
  const h = hits.find((p) => Math.hypot(p.x - x, p.y - y) <= p.r);
  return h ? h.name : null;
}
cv.addEventListener('mousemove', (e) => { const h = hitTest(e); state.hover = h; cv.style.cursor = h ? 'pointer' : 'default'; });
cv.addEventListener('mouseleave', () => { state.hover = null; });
cv.addEventListener('click', (e) => { const h = hitTest(e); if (h) select(h); else closePanel(); });

// ---------- other views ----------
function fmt(iso) { return iso ? new Date(iso).toLocaleString([], { weekday: 'short', hour: 'numeric', minute: '2-digit' }) : '—'; }
function renderRoutines() {
  const R = state.routines;
  const CJ = (window.OrreryMore && window.OrreryMore.M.costs) ? Object.fromEntries(window.OrreryMore.M.costs.routines.map((j) => [j.agent + '/' + j.id, j])) : {};
  if (window.OrreryMore && !window.OrreryMore.M.costs && !state.costsAsked) { state.costsAsked = 1; window.OrreryMore.costs().then(() => renderRoutines()); }
  const spent = (r) => { const j = CJ[r.agent + '/' + r.id]; return j ? `${fmtTok(j.avg_tokens)}/run${j.cost ? ' · $' + j.cost.toFixed(2) : ''}` : '—'; };
  $('routines').innerHTML = '<tr><th>Next</th><th>Agent</th><th>Routine</th><th>Schedule</th><th>Last run</th><th>7 days</th><th>Delivers to</th><th></th></tr>' +
    (R.map((r) => `<tr><td>${r.enabled ? fmt(r.next_run) : '<span class="no">paused</span>'}</td><td>${S.esc(r.agent)}</td><td>${S.esc(r.name)}${r.gated ? ' <span class="no">(gated)</span>' : ''}</td><td style="font-family:JetBrains Mono,monospace;font-size:12px">${S.esc(r.schedule)}</td><td class="${!r.last_status ? 'no' : r.ok !== false && (r.ok || r.last_status === 'ok') ? 'ok' : 'pa'}">${S.esc(r.last_status ? (r.status_label || r.last_status) : 'not run yet')}</td><td style="white-space:nowrap;color:var(--mute)">${spent(r)}</td><td title="${S.esc(r.deliver)}">${S.esc(r.deliver_label || r.deliver)}</td>
      <td style="white-space:nowrap">${state.coreInfo.core === 'demo' ? '' : `<button class="mini-b" data-redit="${S.esc(r.id)}" data-agent-r="${S.esc(r.agent)}">Edit</button> <button class="mini-b" data-rt="run" data-agent-r="${S.esc(r.agent)}" data-id="${S.esc(r.id)}" title="Run on the next scheduler tick">Run now</button> ${r.enabled ? `<button class="mini-b" data-rt="pause" data-agent-r="${S.esc(r.agent)}" data-id="${S.esc(r.id)}">Pause</button>` : `<button class="mini-b go" data-rt="resume" data-agent-r="${S.esc(r.agent)}" data-id="${S.esc(r.id)}">Resume</button>`}`}</td></tr>`).join('') || '<tr><td colspan="8" class="empty">No routines yet. Press + New routine to make one.</td></tr>');
}
function renderHandoffs() {
  const cols = { open: [], done: [], declined: [] };
  state.handoffs.forEach((h) => (cols[h.status] || cols.open).push(h));
  $('handoffs').innerHTML = Object.entries(cols).map(([k, v]) => `<div class="col"><h3>${k} · ${v.length}</h3>${v.map((h) => `<div class="card2"><div>${S.esc(h.title)}</div><div class="who">${S.esc(h.sender)} → ${S.esc(h.receiver)}${h.created ? ' · ' + S.esc(h.created) : ''}</div></div>`).join('') || '<div class="empty">None</div>'}</div>`).join('');
}
function renderHealth() {
  const bad = state.health.filter((c) => c.ok === false).length;
  $('n-health').textContent = bad || '';
  $('health').innerHTML = state.health.map((c) => `<div class="check"><span class="${c.ok ? 'ok' : c.ok === false ? 'pa' : 'no'}">${c.ok ? '✓' : c.ok === false ? '✗' : '○'}</span><span>${S.esc(c.name)}</span><span class="d2">${S.esc(c.detail)}</span></div>`).join('');
}

// ---------- activity ----------
function ago(t) { const s = Math.max(0, Date.now() / 1000 - t); return s < 90 ? 'just now' : s < 3600 ? Math.round(s / 60) + 'm ago' : s < 86400 ? Math.round(s / 3600) + 'h ago' : new Date(t * 1000).toLocaleDateString([], { weekday: 'short', hour: 'numeric', minute: '2-digit' }); }
function renderActivity() {
  const sel = $('act-agent');
  if (sel.options.length !== state.agents.length + 1) sel.innerHTML = '<option value="">All agents</option>' + state.agents.map((a) => `<option value="${S.esc(a.name)}">${S.esc(a.title)}</option>`).join('');
  const L = (state.activity || []).filter((r) => !sel.value || r.agent === sel.value);
  const live = L.filter((r) => r.live).length;
  $('n-activity').textContent = live || '';
  let day = '';
  $('activity').innerHTML = L.map((r) => { const i = state.agents.findIndex((a) => a.name === r.agent), d = new Date(r.at * 1000).toLocaleDateString([], { weekday: 'long', month: 'short', day: 'numeric' });
    const head = d !== day ? `<div class="dayh">${(day = d)}</div>` : '';
    return head + `<div class="act glass"><span class="ball" style="width:26px;height:26px;${ballStyle(Math.max(0, i))}"></span><div class="mid"><div class="t">${r.live ? '<span class="pdot"></span>' : ''}${S.esc(r.title)}</div><div class="m">${S.esc(r.agent[0].toUpperCase() + r.agent.slice(1))} · ${S.esc(r.source || '—')} · ${r.messages} messages${r.tools ? ' · ' + r.tools + ' tool calls' : ''}${r.model ? ' · ' + S.esc(r.model) : ''}</div></div><div class="r"><div>${ago(r.at)}</div><div class="m">${fmtTok(r.tokens)} tok</div></div></div>`; }).join('') || '<div class="empty">No conversations in the last 3 days.</div>';
}
$('act-agent').addEventListener('change', renderActivity);

// ---------- statuses ----------
function renderStatuses() {
  const A = state.agents;
  if (document.activeElement && document.activeElement.closest && document.activeElement.closest('#statuses')) return;
  if ([...document.querySelectorAll('[data-qtext]')].some((i) => i.value)) return;
  $('statuses').innerHTML = '<tr><th>Agent</th><th>Presence</th><th>Showing now</th><th>Custom status</th><th>Defaults</th></tr>' + A.map((a, i) => `<tr>
    <td><div class="agent" data-agent="${S.esc(a.name)}"><span class="ball" style="width:22px;height:22px;${ballStyle(i)}"></span>${S.esc(a.title)}<span>${S.esc(a.role || '')}</span></div></td>
    <td><span class="pdot ${S.esc(a.presence || '')}"></span>${S.esc(a.presence || '—')}</td>
    <td><b class="k-${a.status.kind}">${S.kindLabel(a.status.kind)}${a.status.left ? ' · ' + S.esc(a.status.left) : ''}</b><div style="color:var(--mute);font-size:12.5px">${S.esc(a.status.text || 'nothing set')}</div>${a.live && a.live.text !== a.status.text ? `<div style="color:var(--mint);font-size:11.5px">live: ${S.esc(a.live.text || '—')}</div>` : ''}</td>
    <td><div class="inl"><input class="input" data-qtext="${S.esc(a.name)}" maxlength="128" placeholder="Type, then Set"><select class="sel" data-qdur="${S.esc(a.name)}"><option value="30m">30m</option><option value="1h">1h</option><option value="2h" selected>2h</option><option value="4h">4h</option><option value="tonight">tonight</option><option value="">no end</option></select><button class="mini-b go" data-qset="${S.esc(a.name)}">Set</button>${a.status.kind === 'custom' ? `<button class="mini-b" data-qclear="${S.esc(a.name)}">Clear</button>` : ''}</div></td>
    <td><button class="mini-b" data-agent="${S.esc(a.name)}">${a.defaults.length} lines · every ${a.rotate_minutes}m</button></td></tr>`).join('');
}

// ---------- personas (shown on the Agents page) ----------
function renderPersonas() { if (window.OrrerySetup) window.OrrerySetup.load(); }
async function editSoul(name) {
  const p = (state.personas || []).find((x) => x.name === name); if (!p) return;
  state.editing = true;
  const pending = modal(`${p.title}'s persona`, `<p>This is <code>SOUL.md</code>, the instructions that shape how ${S.esc(p.title)} talks and behaves. The current version is backed up before saving. New conversations use it right away.</p><textarea class="soul-edit" id="soul-text" spellcheck="false"></textarea>`, 'Save persona');
  $('soul-text').value = p.soul || `# ${p.title}\n\n`;
  const ok = await pending;
  const text = ok ? $('soul-text').value : null; state.editing = false;
  if (!ok) return;
  try { await call('/api/persona', { agent: name, soul: text }); toast(`${p.title}'s persona saved`); state.personas = await call('/api/personas'); renderPersonas(); } catch (e) { toast('Error: ' + e.message); }
}

// ---------- plan limits ----------
function resetsIn(iso) {
  if (!iso) return '';
  const s = Math.max(0, (new Date(iso) - Date.now()) / 1000), d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60);
  return 'Resets in ' + (d ? `${d}d ${h}h` : h ? `${h}h` : `${Math.max(1, m)}m`);
}
function limitColor(p) { return p >= 85 ? 'var(--red)' : p >= 60 ? 'var(--brass)' : 'var(--green)'; }
function limitWord(label) {
  const l = String(label || '').toLowerCase();
  return /today|day/.test(l) ? 'daily limit' : /week/.test(l) ? 'weekly limit' : /month/.test(l) ? 'monthly limit' : /5h/.test(l) ? '5-hour limit' : (l || 'plan');
}
function renderSystemLimits() {
  const el = $('st-plan'), L = state.limits; if (!el || !L || !L.ok) return;
  const t = (L.windows || []).find((w) => /today|day|5h/i.test(w.label || '')) || (L.windows || [])[0];
  if (t && t.used_percent != null) el.innerHTML = `<span style="color:${limitColor(t.used_percent)}">${Math.round(t.used_percent)}%</span> of ${S.esc(limitWord(t.label))}`;
}
function renderLimits() {
  const box = $('limits'); if (!box) return; const L = state.limits;
  if (!L) { box.innerHTML = '<div class="lim-h"><span>Plan limits</span><span class="muted">checking…</span></div>'; return; }
  if (!L.ok) { box.innerHTML = `<div class="lim-h"><span>Plan limits</span><button class="mini-b" id="lim-refresh">Refresh</button></div><div class="lim-card glass"><div class="lim-row"><div><div>Not available</div><div class="sub2">${S.esc(L.error || '')}. Orrery asks <code>hermes usage</code>; sign in with <code>hermes model</code> if needed.</div></div></div></div>`; return; }
  const rows = (L.windows || []).map((w) => { const p = Math.max(0, Math.min(100, Number(w.used_percent) || 0)), c = limitColor(p);
    return `<div class="lim-row"><div><div>${S.esc(w.label || '')}</div><div class="sub2">${S.esc(resetsIn(w.resets_at) || w.detail || '')}</div></div><div class="lim-bar"><i style="width:${p}%;background:${c}"></i></div><div class="lim-v" style="color:${p >= 60 ? c : 'var(--text)'}">${Math.round(p)}% used</div></div>`; });
  if (L.spend_cap) { const c = L.spend_cap, p = Math.round(c.used_percent || 0), money = (v) => '$' + (Math.round(v * 100) / 100).toLocaleString(); rows.push(`<div class="lim-row"><div><div>Monthly spend cap</div><div class="sub2">set in Nous Portal</div></div><div class="lim-bar"><i style="width:${p}%;background:${limitColor(p)}"></i></div><div class="lim-v mono">${money(c.spent)} of ${money(c.cap)} used</div></div>`); }
  const det = (L.details || []).map((d) => `<div class="lim-row"><div><div>${S.esc(d.label)}</div></div><div></div><div class="lim-v mono">${S.esc(d.value)}</div></div>`);
  box.innerHTML = `<div class="lim-h"><span>Plan limits</span><span class="muted">${S.esc(L.plan || L.title || L.provider || '')} <button class="mini-b" id="lim-refresh" title="Ask again">↻</button></span></div><div class="lim-card glass">${rows.concat(det).join('') || '<div class="lim-row"><div>No limits reported</div></div>'}</div>`;
}

// ---------- usage ----------
function renderUsage() {
  const U = state.usage; if (!U) return;
  const rows = Object.entries(U.agents).sort((a, b) => b[1].today - a[1].today || b[1].week - a[1].week);
  const maxT = Math.max(1, ...rows.map(([, v]) => v.week)), h = new Date().getHours();
  const maxH = Math.max(1, ...U.hourly), maxD = Math.max(1, ...U.daily.map((d) => d.tokens));
  const money = (v) => v ? '$' + (v < 1 ? v.toFixed(3) : v.toFixed(2)) : '—';
  $('usage').innerHTML = `<div id="limits"></div><div class="ucards"><div class="stat glass"><div class="k">Today</div><div class="v">${fmtTok(U.today)}<small>tokens</small></div></div><div class="stat glass"><div class="k">Last 7 days</div><div class="v">${fmtTok(U.week)}<small>tokens</small></div></div><div class="stat glass"><div class="k">Estimated cost today</div><div class="v">${money(U.cost_today)}<small>as Hermes reports it</small></div></div></div>
    <div class="twocol"><div class="chart glass"><h3>Today, by hour</h3><div class="bars">${U.hourly.map((v, i) => `<div class="${i === h ? 'now' : ''}" style="height:${(v / maxH) * 100}%;opacity:${i > h ? .25 : 1}" title="${i}:00 · ${fmtTok(v)}"></div>`).join('')}</div><div class="bx"><span>12a</span><span>6a</span><span>12p</span><span>6p</span><span>11p</span></div></div>
    <div class="chart glass"><h3>Last 7 days</h3><div class="bars">${U.daily.map((d, i) => `<div class="${i === 6 ? 'now' : ''}" style="height:${(d.tokens / maxD) * 100}%" title="${d.date} · ${fmtTok(d.tokens)}"></div>`).join('')}</div><div class="bx">${U.daily.map((d) => `<span>${new Date(d.date + 'T12:00').toLocaleDateString([], { weekday: 'narrow' })}</span>`).join('')}</div></div></div>
    <div class="tablewrap glass" style="margin-top:12px"><table><tr><th>Agent</th><th>Today</th><th>7 days</th><th>Sessions today</th><th>Cost today</th><th>Model</th></tr>${rows.map(([n, v]) => { const i = state.agents.findIndex((a) => a.name === n), c = S.colors(Math.max(0, i))[1]; return `<tr><td><b>${S.esc(n[0].toUpperCase() + n.slice(1))}</b></td><td>${fmtTok(v.today)}</td><td style="min-width:160px">${fmtTok(v.week)}<div class="hbar"><i style="width:${(v.week / maxT) * 100}%;background:${c}"></i></div></td><td>${v.sessions_today}</td><td>${money(v.cost_today)}</td><td style="color:var(--mute)">${S.esc(v.model || '—')}</td></tr>`; }).join('') || '<tr><td colspan="6" class="empty">No usage recorded yet.</td></tr>'}</table></div>`;
  renderLimits();
}

// ---------- logs ----------
async function loadLogs() {
  const q = new URLSearchParams({ source: $('log-source').value || 'gateway', agent: $('log-agent').value, level: $('log-level').value, q: $('log-q').value, lines: 400 });
  const r = await call('/api/logs?' + q.toString());
  const src = $('log-source');
  if (src.options.length !== r.sources.length) src.innerHTML = r.sources.map((x) => `<option${x === r.source ? ' selected' : ''}>${S.esc(x)}</option>`).join('');
  const ag = $('log-agent');
  if (ag.options.length !== state.agents.length + 1) ag.innerHTML = '<option value="">All agents</option>' + state.agents.map((a) => `<option value="${S.esc(a.name)}">${S.esc(a.title)}</option>`).join('');
  const box = $('logs'), atEnd = box.scrollTop + box.clientHeight >= box.scrollHeight - 30;
  box.innerHTML = r.lines.map((l) => { const lv = (l.match(/\b(INFO|WARNING|ERROR|CRITICAL|DEBUG)\b/) || [])[1] || ''; return `<div class="${lv}">${S.esc(l)}</div>`; }).join('') || '<span class="muted">Nothing here yet.</span>';
  if (atEnd) box.scrollTop = box.scrollHeight;
}
['log-source', 'log-agent', 'log-level'].forEach((id) => $(id).addEventListener('change', () => loadLogs().catch(() => {})));
$('log-q').addEventListener('input', () => { clearTimeout(loadLogs.t); loadLogs.t = setTimeout(() => loadLogs().catch(() => {}), 300); });

// ---------- settings ----------
const PRES = [['online', 'Online (green)'], ['idle', 'Idle (moon)'], ['dnd', 'Do not disturb'], ['invisible', 'Invisible']];
function renderSettings() {
  const st = state.settings; if (!st) return;
  const RL = st.rings && st.rings.length ? st.rings : S.DEFAULT_RINGS, O = st.orbit || {};
  const ring = (n) => { const r = RL.find((x) => (O[x.id] || []).includes(n)); return r ? r.id : ''; };
  const opt = (list, v) => list.map(([k, t]) => `<option value="${k}"${k === v ? ' selected' : ''}>${t}</option>`).join('');
  $('settings').innerHTML = `
  <div class="sset glass"><h3>Presence</h3><p>The dot next to each bot's name on Discord. Agents show “working” while they use tools and for a while after, then switch to “not working”.</p>
    <div class="frow"><span>While working</span><select class="sel" data-set="presence.working">${opt(PRES, st.presence.working)}</select></div>
    <div class="frow"><span>When not working</span><select class="sel" data-set="presence.idle">${opt(PRES, st.presence.idle)}</select></div>
    <div class="frow"><span>Switch after</span><span><input class="input small" type="number" min="0" max="1440" data-set="presence.idle_after" value="${st.presence.idle_after}"> minutes without activity</span></div></div>
  <div class="sset glass"><h3>Default statuses</h3><p>How often each agent moves to its next default line. Each agent can override this in its status drawer.</p>
    <div class="frow"><span>Rotate every</span><span><input class="input small" type="number" min="1" max="1440" data-set="rotate_minutes" value="${st.rotate_minutes}"> minutes</span></div></div>
  <div class="sset glass"><h3>Orbit</h3><p>Your rings, from the one closest to you outward. Rename them, add up to six, and pick where each agent sits. Agents on Auto are spread out for you.</p>
    <div class="ringed">${RL.map((r, k) => `<div class="ringrow"><span class="rdot" style="--k:${k}"></span><input class="input small" data-ringname="${S.esc(r.id)}" value="${S.esc(r.name)}" maxlength="24" placeholder="Ring name"><span class="sub2">${(O[r.id] || []).length} placed</span><button class="mini-b" data-ringmove="${k}:-1" title="Move in"${k ? '' : ' disabled'}>↑</button><button class="mini-b" data-ringmove="${k}:1" title="Move out"${k < RL.length - 1 ? '' : ' disabled'}>↓</button><button class="mini-b" data-ringdel="${k}" title="Remove ring"${RL.length > 1 ? '' : ' disabled'}>×</button></div>`).join('')}
      <button class="b b2 sm" id="ring-add"${RL.length >= 6 ? ' disabled' : ''}>+ Add a ring</button></div>
    <div class="ringgrid">${st.agents.map((n) => { const rid = ring(n), L = O[rid] || [], pos = L.indexOf(n);
      return `<label>${S.esc(n[0].toUpperCase() + n.slice(1))}<span class="rsel"><select class="sel" data-ring="${S.esc(n)}">${opt([['', 'Auto']].concat(RL.map((r) => [r.id, r.name])), rid)}</select>${rid ? `<select class="sel" data-pos="${S.esc(n)}" title="Order around the ring">${L.map((_, k) => `<option value="${k}"${k === pos ? ' selected' : ''}>${k + 1}${k === 0 ? 'st' : k === 1 ? 'nd' : k === 2 ? 'rd' : 'th'}</option>`).join('')}</select>` : ''}</span></label>`; }).join('')}</div></div>
  <div class="sset glass"><h3>Handoffs</h3><p>The folder where your agents leave work for each other (markdown files).</p>
    <div class="frow"><span>Handoffs folder</span><input class="input small" data-set="handoffs_dir" value="${S.esc(st.handoffs_dir)}" placeholder="e.g. ~/.hermes/shared/handoffs"></div></div>
  <div class="sset glass"><h3>Status service</h3><p>The background service that puts statuses on Discord and Telegram and serves the phone app.</p>
    <div class="btns" style="max-width:520px"><button class="b b1 sm" id="takeover2">Hand control to Orrery / repair</button></div>
    <div class="frow" style="margin-top:12px"><span>Version</span><span>Orrery ${S.esc(st.version)} · phone/web API on 127.0.0.1:${st.api_port}</span></div></div>
  <div id="settings-more"></div>
  <div class="sset glass about"><h3>About</h3>${S.BRAND_HTML}</div>
  <div class="sub2" style="margin:10px 4px">Changes save as you make them.</div>`;
  if (window.OrreryMore) window.OrreryMore.settingsExtra();
}
function orbitFromForm() {
  const rings = [...document.querySelectorAll('[data-ringname]')].map((el) => ({ id: el.dataset.ringname, name: el.value.trim() || 'Ring' }));
  const placed = {};
  document.querySelectorAll('[data-ring]').forEach((el) => {
    if (!el.value) return;
    const prev = (state.settings.orbit[el.value] || []).indexOf(el.dataset.ring), ps = document.querySelector(`[data-pos="${CSS.escape(el.dataset.ring)}"]`);
    const pos = ps && prev >= 0 ? parseInt(ps.value, 10) : 1e6;      // moved to a new ring: goes at the end
    (placed[el.value] = placed[el.value] || []).push({ n: el.dataset.ring, pos, prev: prev < 0 ? 1e6 : prev });
  });
  const orbit = {};
  for (const [k, L] of Object.entries(placed)) {
    // the agent whose position you just changed takes that slot; the others keep their order
    const moved = L.find((x) => x.pos !== x.prev && x.pos < 1e6), rest = L.filter((x) => x !== moved).sort((a, b) => a.prev - b.prev).map((x) => x.n);
    if (moved) rest.splice(Math.min(moved.pos, rest.length), 0, moved.n);
    orbit[k] = rest;
  }
  return { rings, orbit };
}
async function saveSettings(over) {
  const body = { presence: {}, ...orbitFromForm(), ...(over || {}) };
  document.querySelectorAll('[data-set]').forEach((el) => { const k = el.dataset.set; if (k.startsWith('presence.')) body.presence[k.slice(9)] = el.value; else body[k] = el.type === 'number' ? parseInt(el.value, 10) : el.value; });
  try { state.settings = await call('/api/settings', body); toast('Saved'); if (over) renderSettings(); refresh(); } catch (e) { toast('Error: ' + e.message); }
}

// while Tailscale is being asked in the background, look again every 2 s (up to 30 s)
function pollPhone(n = 0) {
  if (!state.phone || !state.phone.checking || n > 15) return;
  setTimeout(async () => { if (state.view !== 'phone') return; state.phone = await call('/api/phone').catch(() => state.phone); renderPhone(); pollPhone(n + 1); }, 2000);
}
function renderPhone() {
  const ph = state.phone, box = $('phone');
  if (state.coreInfo.web) { box.innerHTML = '<p>You are already on the phone app.</p>'; return; }
  if (!ph) { box.innerHTML = '<p class="sub2">Checking…</p>'; return; }
  const web = 'https://apojidelegraphics.github.io/Orrery/app/';
  const link = ph.url ? `${web}#server=${encodeURIComponent(ph.url)}&token=${encodeURIComponent(ph.token)}` : '';
  const step = (n, done, title, body) => `<div class="pstep${done ? ' done' : ''}"><div class="pn">${done ? '✓' : n}</div><div><div class="pt">${title}</div><div class="pb">${body}</div></div></div>`;
  let qr = '';
  if (link && ph.serving && window.qrcode) {
    try { const q = window.qrcode(0, 'M'); q.addData(link); q.make(); qr = q.createSvgTag({ cellSize: 5, margin: 3, scalable: true }); } catch (_) { qr = ''; }
  }
  const host = ph.url ? ph.url.replace('https://', '') : '';
  const keyShown = state.showKey ? S.esc(ph.token) : S.esc(String(ph.token || '').replace(/[^-]/g, '•'));
  box.innerHTML = `<div class="phone-grid"><div>
    ${step(1, ph.daemon_api, 'Orrery is running in the background', ph.daemon_api ? 'Your phone talks to Orrery’s background service on this computer.' : 'Not yet. <button class="b b1 sm" id="takeover3">Turn it on</button>')}
    ${step(2, !!ph.url, 'Tailscale on this computer and your phone', ph.url ? `This computer’s address: <code>${S.esc(host)}</code>${ph.manual_url ? ' <span class="sub2">(typed in)</span> <button class="mini-b" id="ph-addr-clear">Forget</button>' : ''}`
      : ph.checking ? '<span class="sub2">Asking Tailscale… this can take a few seconds.</span>'
      : ph.tailscale && ph.tailscale.backend && ph.tailscale.backend !== 'Running' ? `<span class="pa">Tailscale is installed but ${S.esc(ph.tailscale.backend === 'Stopped' ? 'turned off' : ph.tailscale.backend === 'NeedsLogin' ? 'not signed in' : 'not connected (' + ph.tailscale.backend + ')')}. Open the Tailscale app and connect.</span> <button class="b b2 sm" id="ph-recheck">Check again</button>`
      : ph.tailscale && ph.tailscale.installed ? `<span class="ph-why"><span class="pa">Tailscale is installed, but it didn’t tell Orrery this computer’s address${ph.tailscale.error ? ' (' + S.esc(ph.tailscale.error) + ')' : ''}.</span> Open the Tailscale app and make sure it says Connected.</span><button class="b b2 sm" id="ph-recheck">Check again</button>
        <div class="pb" style="margin-top:8px">Or type the address yourself. In the Tailscale menu-bar icon, click this computer’s name to copy it (it ends in <b>.ts.net</b>).</div>
        <div class="inrow" style="margin-top:6px"><input class="input small" id="ph-addr" placeholder="my-mac.tail1234.ts.net" style="flex:1"><button class="b b1 sm" id="ph-addr-save">Use this address</button></div>`
      : 'Install <b>Tailscale</b> (free) on this computer and on your phone, and sign in to the same account on both. Then come back here. <button class="b b2 sm" id="ph-get">Get Tailscale</button> <button class="b b2 sm" id="ph-recheck">Check again</button>')}
    ${step(3, ph.serving, 'Share Orrery with your phone', ph.serving ? 'Shared, only with devices signed in to your Tailscale.' : (ph.url ? '<button class="b b1 sm" id="phone-share">Share with my phone</button>' : 'Do step 2 first.') + (state.shareMsg ? `<div class="pa" style="margin-top:8px">${state.shareMsg}</div>` : ''))}
    ${step(4, false, 'Connect your phone (just once)', qr ? 'Point your phone’s camera at the code and open the link. Then tap Share → <b>Add to Home Screen</b> so it opens like an app and stays connected.' : 'The code appears here once steps 1–3 are done.')}
    ${ph.url ? `<div class="typebox"><div class="pt">Or type these on your phone</div>
      <div class="cx-l">Address</div><div class="keybox"><code>${S.esc(host)}</code><button class="mini-b" data-copy="${S.esc(host)}">Copy</button></div>
      <div class="cx-l">Key</div><div class="keybox"><code>${keyShown}</code><button class="mini-b" id="key-show">${state.showKey ? 'Hide' : 'Show'}</button><button class="mini-b" data-copy="${S.esc(ph.token)}">Copy</button></div>
      ${String(ph.token || '').length > 30 ? '<div class="sub2" style="margin-top:6px">This key is long. “New key” below makes a shorter one that’s easier to type.</div>' : ''}</div>` : ''}
    <div class="typebox"><div class="pt">iPhone widget</div>
      <div class="pb">Lets a Claude widget on your iPhone show who’s working, the next routines, today’s cost and health problems. It’s read-only and needs no key: no messages, personas, settings or logs, and only devices on your Tailscale can reach it.${ph.url ? ` Address: <code>${S.esc(ph.url)}/api/widget</code>` : ''}</div>
      <label class="chk" style="margin-top:8px"><input type="checkbox" id="ph-widget"${ph.widget ? ' checked' : ''}> Share a summary with my iPhone widget</label></div>
    <div class="typebox"><div class="pt">Disconnect</div>
      <div class="pb">Stop sharing turns the phone connection off until you press Share again. A new key signs out every phone that's connected now; they reconnect by scanning the new code.</div>
      <div class="btns" style="justify-content:flex-start"><button class="b b2 sm" id="phone-stop"${ph.serving ? '' : ' disabled'}>Stop sharing</button><button class="b b2 sm" id="phone-newkey">New key (sign out all phones)</button></div></div>
    </div><div class="qrbox">${qr ? `<div class="qr">${qr}</div><button class="b b2 sm" id="copy-phone" data-link="${S.esc(link)}">Copy link instead</button><div class="sub2" style="margin-top:6px">The code carries your private key. Only scan it with your own phone.</div>` : '<div class="qr empty">QR</div>'}</div></div>`;
}

// ---------- take over from live-status ----------
function modal(title, body, yes) {
  return new Promise((resolve) => {
    $('md-title').textContent = title; $('md-body').innerHTML = body; $('modal').hidden = false;
    $('md-yes').textContent = yes || 'Continue'; $('md-no').hidden = !yes; $('md-yes').disabled = false;
    const done = (v) => { $('modal').hidden = true; $('md-yes').onclick = $('md-no').onclick = null; resolve(v); };
    $('md-yes').onclick = () => done(true); $('md-no').onclick = () => done(false);
  });
}
async function takeOver() {
  const ok = await modal('Hand control to Orrery?', `<p>This will:</p><ul><li>switch off the older <b>live-status</b> plugin in each agent,</li><li>start Orrery's status service in the background (it starts again at log-in),</li><li>restart your agents with <code>hermes gateway restart</code> so they pick it up.</li></ul><p>Your statuses and default lines are kept. You can undo it any time with <code>orrery setup --remove</code>.</p>`, 'Hand control to Orrery');
  if (!ok) return;
  toast('Setting up… this can take a minute');
  try {
    const r = await call('/api/setup', { replace_live_status: true, restart: true });
    await modal('Done', `<ul>${r.lines.map((l) => `<li>${S.esc(l)}</li>`).join('')}</ul><p>Statuses update on Discord within a minute.</p>`);
  } catch (e) {
    const lines = (e.data && e.data.lines) || [];
    await modal('Setup didn\'t finish', `<p>${S.esc(e.message)}</p><ul>${lines.map((l) => `<li>${S.esc(l)}</li>`).join('')}</ul>`);
  }
  refresh();
}

// ---------- actions ----------
async function quickSet(name) {
  const t = document.querySelector(`[data-qtext="${CSS.escape(name)}"]`), d = document.querySelector(`[data-qdur="${CSS.escape(name)}"]`);
  const text = t.value.trim(); if (!text) return toast('Type a status first');
  try { await call('/api/status', { agent: name, text, for: d.value }); t.value = ''; t.blur(); toast('Status set'); await refresh(); } catch (e) { toast('Error: ' + e.message); }
}
async function bulk(set) {
  const text = $('bulk-text').value.trim(), dur = $('bulk-dur').value;
  if (set && !text) return toast('Type a status first');
  try {
    for (const a of state.agents) await call(set ? '/api/status' : '/api/clear', set ? { agent: a.name, text, for: dur } : { agent: a.name });
    $('bulk-text').value = ''; toast(set ? `Set for all ${state.agents.length} agents` : 'Cleared every custom status'); await refresh();
  } catch (e) { toast('Error: ' + e.message); }
}
function select(name) { clearTimeout(closePanel.t); state.sel = name; state.open = true; if (state.view === 'system') zoomTo(true); renderSystem(); }
// Closing zooms back out, then lets go of the planet so its label doesn't stay stuck to it.
function closePanel() { state.open = false; zoomTo(false); renderPanel(); clearTimeout(closePanel.t); closePanel.t = setTimeout(() => { if (!state.open) { state.sel = null; renderSystem(); } }, ZOOM_MS + 50); }
// ---------- phone tab bar: Orrery moves it with your finger itself, so it swipes even where the browser won't scroll it (iPhone in landscape) ----------
(function railSwipe() {
  const rail = document.querySelector('.rail'); if (!rail) return;
  let x0 = 0, y0 = 0, s0 = 0, lastX = 0, lastT = 0, v = 0, drag = false, moved = false, raf = 0;
  const phone = () => innerWidth <= 760;
  rail.addEventListener('touchstart', (e) => {
    if (!phone() || e.touches.length !== 1) return;
    cancelAnimationFrame(raf); const t = e.touches[0];
    x0 = lastX = t.clientX; y0 = t.clientY; s0 = rail.scrollLeft; lastT = performance.now(); v = 0; drag = false; moved = false;
  }, { passive: true });
  rail.addEventListener('touchmove', (e) => {
    if (!phone() || e.touches.length !== 1) return;
    const t = e.touches[0], dx = t.clientX - x0, dy = t.clientY - y0;
    if (!drag && Math.abs(dx) > 6 && Math.abs(dx) >= Math.abs(dy)) drag = true;
    if (!drag) return;
    if (e.cancelable) e.preventDefault();
    moved = true; rail.scrollLeft = s0 - dx;
    const now = performance.now(); v = (lastX - t.clientX) / Math.max(1, now - lastT); lastX = t.clientX; lastT = now;
  }, { passive: false });
  const end = () => {
    if (!drag) return; drag = false;
    let vel = Math.max(-60, Math.min(60, v * 16));                    // a flick keeps it gliding, then it slows down
    const glide = () => { if (Math.abs(vel) < 0.4) return; rail.scrollLeft += vel; vel *= 0.93; raf = requestAnimationFrame(glide); };
    raf = requestAnimationFrame(glide);
  };
  rail.addEventListener('touchend', end); rail.addEventListener('touchcancel', end);
  rail.addEventListener('click', (e) => { if (moved) { e.stopPropagation(); e.preventDefault(); moved = false; } }, true);   // a swipe isn't a tap
})();
function goView(v) { const n = document.querySelector(`.nav[data-view="${v}"]`); if (n) n.click(); }
if (window.orrery.onGoto) window.orrery.onGoto((v) => {
  if (v.startsWith('chat:')) { if (window.OrreryMore) window.OrreryMore.openChat(v.slice(5)); goView('chat'); }
  else if (v.startsWith('agent:')) { goView('system'); setTimeout(() => select(v.slice(6)), 300); }
  else goView(v);
});
if (window.orrery.onRefresh) window.orrery.onRefresh(() => refresh());
function current() { return state.agents.find((a) => a.name === state.sel); }
async function saveDefaults(list) { const a = current(); await call('/api/defaults', { agent: a.name, defaults: list }); await refresh(); }
function setRail(mini) { $('app').classList.toggle('mini', mini); store.set('orrery.rail', mini ? 'mini' : 'full'); }
// Small windows (but not phones): the sidebar stays slim and the collapse button goes away.
// The green dot at the bottom opens the full sidebar over the page; clicking elsewhere closes it.
function isSmall() { return innerWidth > 760 && (innerWidth < 1100 || innerHeight < 700); }
function fitRail() {
  const app = $('app'), small = isSmall();
  app.classList.toggle('small', small);
  $('side-foot').title = small ? 'Open the sidebar (⌘B)' : '';
  if (small) { if (!app.classList.contains('peek')) app.classList.add('mini'); }
  else { app.classList.remove('peek'); app.classList.toggle('mini', store.get('orrery.rail') === 'mini'); }
}
function peek(open) { const app = $('app'); app.classList.toggle('peek', open); app.classList.toggle('mini', !open); }
fitRail(); addEventListener('resize', fitRail);

document.addEventListener('change', (e) => {
  if (e.target.closest('#settings')) { clearTimeout(saveSettings.t); saveSettings.t = setTimeout(saveSettings, 250); }
  const r = e.target.closest('[data-role]');
  if (r) saveRole(r, true);
});
// Roles save 2.5 s after you stop typing (or when you leave the box / press Enter), never mid-word.
const ROLE_SAVE_MS = 2500;
function saveRole(el, now) {
  clearTimeout(el._t);
  const go = () => {
    if (el.dataset.saved === el.value) return;
    const note = el.parentElement.querySelector('.role-note');
    if (note) note.textContent = 'Saving…';
    call('/api/persona', { agent: el.dataset.role, role: el.value }).then(() => {
      el.dataset.saved = el.value; if (note) note.textContent = 'Saved'; setTimeout(() => { if (note && note.textContent === 'Saved') note.textContent = ''; }, 1800);
      const a = state.agents.find((x) => x.name === el.dataset.role); if (a) a.role = el.value;
    }).catch((err) => { if (note) note.textContent = ''; toast('Error: ' + err.message); });
  };
  if (now) go(); else { const note = el.parentElement.querySelector('.role-note'); if (note) note.textContent = 'Typing…'; el._t = setTimeout(go, ROLE_SAVE_MS); }
}
document.addEventListener('input', (e) => { const r = e.target.closest && e.target.closest('[data-role]'); if (r) saveRole(r, false); });
document.addEventListener('click', async (e) => {
  const nav = e.target.closest('.nav[data-view]');
  if (nav && $('app').classList.contains('peek')) peek(false);
  if (nav) {
    document.querySelectorAll('.nav').forEach((n) => n.classList.toggle('on', n === nav));
    if (innerWidth <= 760 && nav.scrollIntoView) nav.scrollIntoView({ inline: 'nearest', block: 'nearest', behavior: 'smooth' });
    state.view = nav.dataset.view;
    document.querySelectorAll('.view').forEach((v) => v.classList.toggle('on', v.id === 'view-' + state.view));
    loadView(state.view);
    return;
  }
  if (e.target.closest('#collapse')) return setRail(!$('app').classList.contains('mini'));
  if ($('app').classList.contains('small')) {
    if (e.target.closest('#side-foot') && !e.target.closest('#forget')) return peek(!$('app').classList.contains('peek'));
    if ($('app').classList.contains('peek') && (!e.target.closest('.rail') || e.target.closest('.nav'))) peek(false);
  }
  if (e.target.closest('#rp-close')) return closePanel();
  if (e.target.closest('#takeover') || e.target.closest('#takeover2')) return takeOver();
  if (e.target.closest('#save-settings')) return saveSettings();
  if (e.target.closest('#ring-add')) { const f = orbitFromForm(); f.rings.push({ id: '', name: `Ring ${f.rings.length + 1}` }); return saveSettings(f); }
  const rd = e.target.closest('[data-ringdel]');
  if (rd) { const f = orbitFromForm(), k = +rd.dataset.ringdel, gone = f.rings[k]; if (!(await modal(`Remove the ${S.esc(gone.name)} ring?`, '<p>Agents on it go back to Auto. Nothing else changes.</p>', 'Remove'))) return; f.rings.splice(k, 1); delete f.orbit[gone.id]; return saveSettings(f); }
  const rm = e.target.closest('[data-ringmove]');
  if (rm) { const f = orbitFromForm(), [k, d] = rm.dataset.ringmove.split(':').map(Number), j = k + d; if (j < 0 || j >= f.rings.length) return; [f.rings[k], f.rings[j]] = [f.rings[j], f.rings[k]]; return saveSettings(f); }
  if (e.target.closest('#phone-share')) {
    state.sharing = true; state.shareMsg = ''; toast('Asking Tailscale…');
    try { const r = await call('/api/phone/share', {}); if (r.ok) { state.phone = r; toast('Shared with your phone'); } else { state.shareMsg = S.esc(r.error) + (r.enable_url ? ` <button class="b b2 sm" data-open="${S.esc(r.enable_url)}">Open Tailscale settings</button>` : '') + (r.command ? `<div class="keybox"><code>${S.esc(r.command)}</code><button class="mini-b" data-copy="${S.esc(r.command)}">Copy</button></div>` : ''); } } catch (err) { state.shareMsg = S.esc(err.message); }
    state.sharing = false; renderPhone(); return;
  }
  const op = e.target.closest('[data-open]'); if (op) { window.orrery.open(op.dataset.open); return; }
  const cp2 = e.target.closest('[data-copy]'); if (cp2) { try { await navigator.clipboard.writeText(cp2.dataset.copy); toast('Copied'); } catch (_) { toast('Couldn’t copy'); } return; }
  if (e.target.closest('#key-show')) { state.showKey = !state.showKey; renderPhone(); return; }
  if (e.target.closest('#phone-stop')) {
    if (!(await modal('Stop sharing with your phone?', '<p>Your phone won’t be able to reach Orrery until you press Share again. Your key stays the same.</p>', 'Stop sharing'))) return;
    try { const r = await call('/api/phone/stop', {}); if (r.ok) { state.phone = r; toast('Stopped sharing'); } else toast(r.error); } catch (err) { toast('Error: ' + err.message); }
    renderPhone(); return;
  }
  if (e.target.closest('#phone-newkey')) {
    if (!(await modal('Make a new key?', '<p>Every phone connected now is signed out. To reconnect a phone, scan the new code (or type the new key).</p>', 'Make a new key'))) return;
    try { state.phone = await call('/api/phone/new-key', {}); state.showKey = true; toast('New key made. Old phones are signed out.'); } catch (err) { toast('Error: ' + err.message); }
    renderPhone(); return;
  }
  if (e.target.closest('#ph-get')) { window.orrery.open('https://tailscale.com/download'); return; }
  if (e.target.closest('#ph-recheck')) { state.phone = null; renderPhone(); state.phone = await call('/api/phone?refresh=1').catch(() => null); renderPhone(); pollPhone(); return; }
  if (e.target.closest('#ph-addr-save')) { try { state.phone = await call('/api/phone/address', { url: $('ph-addr').value }); toast('Saved'); } catch (err) { toast(err.message); } renderPhone(); return; }
  if (e.target.closest('#ph-addr-clear')) { try { state.phone = await call('/api/phone/address', { url: '' }); } catch (err) { toast(err.message); } renderPhone(); return; }
  if (e.target.closest('#takeover3')) return takeOver();
  const rtb = e.target.closest('[data-rt]');
  if (rtb) {
    const act = rtb.dataset.rt, label = { run: 'Run', pause: 'Pause', resume: 'Resume' }[act];
    if (act === 'run' && !(await modal('Run this routine now?', `<p>${S.esc(rtb.dataset.agentR)} will run it on the next scheduler tick, and deliver the result where it normally goes.</p>`, 'Run now'))) return;
    rtb.disabled = true;
    try { const r = await call('/api/routine', { agent: rtb.dataset.agentR, id: rtb.dataset.id, action: act }); toast(`${label}: ${r.message || 'done'}`); } catch (err) { toast('Error: ' + err.message); }
    state.routines = await call('/api/routines'); renderRoutines(); return;
  }
  if (e.target.closest('#gw-restart')) {
    if (!(await modal('Restart the Hermes gateway?', '<p>All your agents disconnect for a few seconds and come back. Conversations in progress may be interrupted.</p>', 'Restart'))) return;
    toast('Restarting the gateway…');
    try { const r = await call('/api/gateway/restart', {}); toast(r.message || 'Gateway restarted'); } catch (err) { toast('Error: ' + err.message); }
    loadView('health'); return;
  }
  if (e.target.closest('#health-refresh')) { loadView('health'); if (window.OrreryMore) window.OrreryMore.checkups(true); toast('Checked again'); return; }
  if (e.target.closest('#open-palette')) return openPalette();
  const pi = e.target.closest('[data-pal]'); if (pi) return runPalette(+pi.dataset.pal);
  if (e.target.id === 'palette') return closePalette();
  if (e.target.closest('#lim-refresh')) { state.limits = null; renderLimits(); try { state.limits = await call('/api/limits?refresh=1'); } catch (err) { state.limits = { ok: false, error: err.message }; } renderLimits(); renderSystemLimits(); return; }
  const sb = e.target.closest('[data-soul]'); if (sb) return editSoul(sb.dataset.soul);
  if (e.target.closest('#bulk-set')) return bulk(true);
  if (e.target.closest('#bulk-clear')) return bulk(false);
  const qs = e.target.closest('[data-qset]'); if (qs) return quickSet(qs.dataset.qset);
  const qc = e.target.closest('[data-qclear]'); if (qc) { try { await call('/api/clear', { agent: qc.dataset.qclear }); toast('Cleared'); await refresh(); } catch (err) { toast('Error: ' + err.message); } return; }
  if (e.target.closest('#forget')) return window.orrery.forget && window.orrery.forget();
  const cp = e.target.closest('#copy-phone');
  if (cp) { try { await navigator.clipboard.writeText(cp.dataset.link); toast('Phone link copied. Send it to yourself and open it on your phone.'); } catch (_) { toast('Couldn\'t copy'); } return; }
  const row = e.target.closest('[data-agent]'); if (row) return select(row.dataset.agent);
  const dur = e.target.closest('[data-dur]');
  if (dur) { document.querySelectorAll('#durs button').forEach((b) => b.classList.toggle('on', b === dur)); state.dur = dur.dataset.dur; return; }
  const pre = e.target.closest('[data-preset]'); if (pre) { $('rp-text').value = pre.dataset.preset; $('rp-count').textContent = `${$('rp-text').value.length} / 128`; return; }
  if (e.target.closest('#ov-retry')) { const r = await window.orrery.retry(); state.coreInfo = await window.orrery.info(); if (!r.error) refresh(); else showProblem(r.error); return; }
  if (e.target.closest('#ov-docs')) { window.orrery.open('https://github.com/apojidelegraphics/Orrery#install'); return; }
  const a = current(); if (!a) return;
  try {
    if (e.target.closest('#rp-set')) {
      const text = $('rp-text').value.trim(); if (!text) return toast('Type a status first');
      await call('/api/status', { agent: a.name, text, for: state.dur }); $('rp-text').value = ''; $('rp-count').textContent = '0 / 128';
      toast(`${a.title}: status set${state.dur ? ' for ' + state.dur : ''}`); await refresh();
    } else if (e.target.closest('#rp-clear')) {
      await call('/api/clear', { agent: a.name }); toast('Custom status cleared'); await refresh();
    } else if (e.target.dataset.del !== undefined) {
      const l = a.defaults.slice(); l.splice(+e.target.dataset.del, 1); await saveDefaults(l);
    } else if (e.target.dataset.up !== undefined) {
      const k = +e.target.dataset.up; if (k > 0) { const l = a.defaults.slice(); [l[k - 1], l[k]] = [l[k], l[k - 1]]; await saveDefaults(l); }
    } else if (e.target.dataset.down !== undefined) {
      const k = +e.target.dataset.down; if (k < a.defaults.length - 1) { const l = a.defaults.slice(); [l[k + 1], l[k]] = [l[k], l[k + 1]]; await saveDefaults(l); }
    }
  } catch (err) { toast('Error: ' + err.message); }
});
$('rp-text').addEventListener('input', () => { $('rp-count').textContent = `${$('rp-text').value.length} / 128`; });
$('rp-text').addEventListener('keydown', (e) => { if (e.key === 'Enter') $('rp-set').click(); });
document.addEventListener('keydown', (e) => { if (e.key === 'Enter' && e.target.dataset && e.target.dataset.qtext) quickSet(e.target.dataset.qtext); if (e.key === 'Enter' && e.target.id === 'bulk-text') bulk(true); });
$('rp-add').addEventListener('keydown', async (e) => {
  if (e.key !== 'Enter' || !e.target.value.trim()) return;
  const a = current(); if (!a) return;
  try { await saveDefaults(a.defaults.concat(e.target.value.trim())); e.target.value = ''; } catch (err) { toast('Error: ' + err.message); }
});
$('rp-rotate').addEventListener('change', async (e) => {
  const a = current(); const m = parseInt(e.target.value, 10); if (!a || !(m >= 1)) return;
  try { await call('/api/rotate', { agent: a.name, minutes: m }); toast(`${a.title}: defaults rotate every ${m} min`); await refresh(); } catch (err) { toast('Error: ' + err.message); }
});
addEventListener('keydown', (e) => {
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'b') { e.preventDefault(); return isSmall() ? peek(!$('app').classList.contains('peek')) : setRail(!$('app').classList.contains('mini')); }
  if (e.key === 'Escape') { if (!$('modal').hidden) return; return closePanel(); }
  if (document.activeElement && /INPUT/.test(document.activeElement.tagName)) return;
  if (!state.agents.length || state.view !== 'system') return;
  const i = Math.max(0, state.agents.findIndex((a) => a.name === state.sel));
  if (e.key === 'ArrowRight' || e.key === 'ArrowDown') select(state.agents[(i + 1) % state.agents.length].name);
  if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') select(state.agents[(i - 1 + state.agents.length) % state.agents.length].name);
});

// ---------- command palette (⌘K) ----------
let palItems = [], palSel = 0;
function palSource() {
  const go = (v) => () => document.querySelector(`.nav[data-view="${v}"]`).click();
  const pages = [['system', 'System'], ['agents', 'Agents & personas'], ['statuses', 'Statuses'], ['activity', 'Activity'], ['handoffs', 'Handoffs'], ['routines', 'Routines'], ['usage', 'Usage & plan limits'], ['logs', 'Logs'], ['health', 'Health'], ['phone', 'Phone (use Orrery on your phone)'], ['settings', 'Settings']]
    .map(([v, t]) => ({ k: 'Page', t, run: go(v) }));
  const agents = state.agents.map((a) => ({ k: 'Agent', t: `${a.title} — set status`, d: a.status.text, run: () => { document.querySelector('.nav[data-view="system"]').click(); select(a.name); setTimeout(() => $('rp-text').focus(), 350); } }));
  const acts = [
    { k: 'Action', t: 'Add a new agent', run: () => { go('agents')(); setTimeout(() => window.OrrerySetup && window.OrrerySetup.open('new'), 300); } },
    { k: 'Action', t: 'Set one status for everyone', run: () => { go('statuses')(); setTimeout(() => $('bulk-text').focus(), 200); } },
    { k: 'Action', t: 'Clear every custom status', run: () => bulk(false) },
    { k: 'Action', t: 'Restart the Hermes gateway', run: () => { go('health')(); setTimeout(() => $('gw-restart').click(), 200); } },
    { k: 'Action', t: 'Hand control to Orrery / repair', run: () => takeOver() },
    { k: 'Action', t: 'Set up my phone', run: () => { go('phone')(); } },
    { k: 'Action', t: 'Collapse or expand the sidebar', run: () => setRail(!$('app').classList.contains('mini')) },
  ];
  const rts = (state.routines || []).map((r) => ({ k: 'Routine', t: `Run “${r.name}” now`, d: r.agent, run: async () => { try { const x = await call('/api/routine', { agent: r.agent, id: r.id, action: 'run' }); toast(x.message || 'Queued'); } catch (err) { toast('Error: ' + err.message); } } }));
  return pages.concat(agents, acts, rts);
}
function openPalette() { $('palette').hidden = false; $('pal-q').value = ''; palSel = 0; drawPalette(); setTimeout(() => $('pal-q').focus(), 10); if (!state.routines || !state.routines.length) call('/api/routines').then((r) => { state.routines = r; drawPalette(); }).catch(() => {}); }
function closePalette() { $('palette').hidden = true; }
function drawPalette() {
  const q = $('pal-q').value.trim().toLowerCase();
  palItems = palSource().filter((x) => !q || (x.t + ' ' + (x.d || '') + ' ' + x.k).toLowerCase().includes(q)).slice(0, 12);
  palSel = Math.min(palSel, Math.max(0, palItems.length - 1));
  $('pal-list').innerHTML = palItems.map((x, i) => `<button class="pal-i${i === palSel ? ' on' : ''}" data-pal="${i}"><span class="pk">${x.k}</span><span class="pt2">${S.esc(x.t)}</span><span class="pd">${S.esc(x.d || '')}</span></button>`).join('') || '<div class="empty">Nothing matches.</div>';
}
function runPalette(i) { const x = palItems[i]; closePalette(); if (x) x.run(); }
$('pal-q').addEventListener('input', () => { palSel = 0; drawPalette(); });
$('pal-q').addEventListener('keydown', (e) => {
  if (e.key === 'ArrowDown') { palSel = Math.min(palItems.length - 1, palSel + 1); drawPalette(); e.preventDefault(); }
  if (e.key === 'ArrowUp') { palSel = Math.max(0, palSel - 1); drawPalette(); e.preventDefault(); }
  if (e.key === 'Enter') { runPalette(palSel); e.preventDefault(); }
  if (e.key === 'Escape') { closePalette(); e.stopPropagation(); }
});
addEventListener('keydown', (e) => { if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); $('palette').hidden ? openPalette() : closePalette(); } }, true);

// ---------- start ----------
async function boot() {
  state.coreInfo = await window.orrery.info();
  if (state.coreInfo.web) { const pn = document.querySelector('.nav[data-view="phone"]'); if (pn) pn.hidden = true; }
  if (state.coreInfo.core) { await refresh(); } else if (state.coreInfo.error) { showProblem(state.coreInfo.error); }
}
window.orrery.onReady(boot);
boot();
// 1.1.2: never start a refresh while the last one is still waiting (slow phone connections piled them up)
setInterval(() => { if (state.coreInfo.core && !state.refreshing) { state.refreshing = true; Promise.resolve(refresh()).finally(() => { state.refreshing = false; }); } }, 5000);
requestAnimationFrame(frame);
