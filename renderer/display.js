/* Orrery display mode (company view): a big, read-only board for a TV or second monitor.
   Used inside the app (Display page) and on its own (display.html, opened with a display link). */
(function () {
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const tok = (n) => (n >= 1e6 ? (n / 1e6).toFixed(n >= 1e7 ? 0 : 1) + 'M' : n >= 1e3 ? Math.round(n / 1e3) + 'k' : String(n || 0));
  const time = (t) => new Date(t * 1000).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
  const day = (t) => { const d = new Date(t * 1000), n = new Date(); return d.toDateString() === n.toDateString() ? time(t) : d.toLocaleDateString([], { weekday: 'short' }) + ' ' + time(t); };
  const ago = (t) => { const s = Date.now() / 1000 - t; return s < 90 ? 'now' : s < 3600 ? Math.round(s / 60) + 'm ago' : s < 86400 ? Math.round(s / 3600) + 'h ago' : Math.round(s / 86400) + 'd ago'; };
  const cap = (n) => (n ? n[0].toUpperCase() + n.slice(1) : '');
  const HUES = ['#e9b872', '#8fb8ff', '#f29bb0', '#b9a3ff', '#7fe0c2', '#79b4ff', '#f3d9a4', '#ff9f7a', '#9be3a8'];
  const grade = (g) => (g === 'good' ? 'var(--mint,#7fe0c2)' : g === 'fair' ? 'var(--amber,#ffbf69)' : g === 'poor' ? 'var(--red,#e2715f)' : '#5d6580');

  // ---- the orbit: your agents as planets around you (same planets and rings as the app)
  const ORB = { el: null, d: null, planets: {}, raf: 0 };
  function orbitFrame(t) {
    const cv = ORB.el, d = ORB.d; if (!cv || !document.body.contains(cv)) { ORB.raf = 0; return; }
    ORB.raf = requestAnimationFrame(orbitFrame);
    const PL = window.OrreryPlanets, SH = window.OrreryShared; if (!PL || !SH || !d) return;
    const dpr = window.devicePixelRatio || 1, W = cv.clientWidth, H = cv.clientHeight;
    if (!W || !H) return;
    if (cv.width !== Math.round(W * dpr) || cv.height !== Math.round(H * dpr)) { cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr); }
    const ctx = cv.getContext('2d'); ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, W, H);
    const A = d.agents || [], TILT = 0.42, cx = W / 2, cy = H / 2 + 4, rx = Math.min(W * 0.46, (H * 0.36) / TILT);
    const RL = (d.rings && d.rings.length) ? d.rings : SH.DEFAULT_RINGS, NR = RL.length, orbit = d.orbit || {};
    // 1.0.1: the same sky as the app: stars, a soft nebula, rings with moving tick marks
    if (!ORB.stars || ORB.sw !== W || ORB.sh !== H) { ORB.sw = W; ORB.sh = H; ORB.stars = Array.from({ length: Math.round(W * H / 5200) }, (_, k) => ({ x: (Math.sin(k * 12.9898) * 43758.5453 % 1 + 1) % 1 * W, y: (Math.sin(k * 78.233) * 12543.123 % 1 + 1) % 1 * H, r: .4 + (k % 7) / 9, p: k * 1.7 })); }
    ORB.stars.forEach((st) => { ctx.fillStyle = `rgba(255,245,225,${.18 + .3 * (Math.sin(t / 1800 + st.p) + 1) / 2})`; ctx.beginPath(); ctx.arc(st.x, st.y, st.r, 0, 7); ctx.fill(); });
    const neb = ctx.createRadialGradient(cx, cy, 0, cx, cy, rx * 1.1);
    neb.addColorStop(0, 'rgba(120,110,200,.10)'); neb.addColorStop(.5, 'rgba(60,90,170,.05)'); neb.addColorStop(1, 'rgba(0,0,0,0)'); ctx.fillStyle = neb; ctx.fillRect(0, 0, W, H);
    RL.forEach((rg, k) => {
      const a = rx * SH.ringRadius(k, NR), b = a * TILT, spd = SH.ringSpeed(k, NR);
      const lg = ctx.createLinearGradient(cx - a, 0, cx + a, 0);
      lg.addColorStop(0, 'rgba(160,180,235,.06)'); lg.addColorStop(.5, 'rgba(190,205,245,.30)'); lg.addColorStop(1, 'rgba(160,180,235,.06)');
      ctx.strokeStyle = lg; ctx.lineWidth = 1.2; ctx.setLineDash(k === 1 ? [2, 6] : []); ctx.beginPath(); ctx.ellipse(cx, cy, a, b, 0, 0, Math.PI * 2); ctx.stroke(); ctx.setLineDash([]);
      for (let m = 0; m < 36; m++) { const ang = m / 36 * Math.PI * 2 + t * spd * .35; ctx.fillStyle = `rgba(200,212,250,${.08 + .18 * (Math.sin(ang) + 1) / 2})`; ctx.beginPath(); ctx.arc(cx + a * Math.cos(ang), cy + b * Math.sin(ang), .9, 0, 7); ctx.fill(); }
      ctx.fillStyle = 'rgba(139,146,168,.55)'; ctx.font = '600 10px Inter, sans-serif'; ctx.textAlign = 'center'; ctx.fillText(String(rg.name || '').toUpperCase(), cx, cy - b - 8);
    });
    // every agent on the ring the app puts it on (rings you set, and "Auto" the same way the app picks)
    const ringsOf = A.map((a, i) => SH.ringFor(i, A.length, orbit, a.name, RL));
    const P = [];
    A.forEach((a, i) => {
      const k = ringsOf[i], R = rx * SH.ringRadius(k, NR), sp = SH.ringSpeed(k, NR);
      const mates = SH.ringOrder(A.filter((_, j) => ringsOf[j] === k).map((b) => b.name), orbit[(RL[k] || {}).id]), j = mates.indexOf(a.name);
      const ang = (j / Math.max(1, mates.length)) * Math.PI * 2 + k * 1.1 + t * sp * (a.working ? 1.8 : 1);
      const x = cx + R * Math.cos(ang), y = cy + R * TILT * Math.sin(ang), depth = (Math.sin(ang) + 1) / 2;
      P.push({ a, i, R, ang, x, y, r: Math.max(10, Math.min(40, rx * 0.06)) * (0.72 + depth * 0.42) * (k === 0 ? 1.12 : k === NR - 1 && NR > 1 ? .9 : 1), depth });
    });
    const one = (q) => {
      const { a, i, R, ang, x, y, r } = q;
      const p = ORB.planets[a.name] || (ORB.planets[a.name] = PL.make(a.name, SH.colors(i), i)), col = SH.colors(i)[1];
      for (let k = 1; k <= 22; k++) { const aa = ang - k * 0.02 * (a.working ? 1.6 : 1); ctx.strokeStyle = col; ctx.globalAlpha = (1 - k / 22) * (a.working ? 0.5 : 0.2); ctx.lineWidth = r * 0.18; ctx.beginPath(); ctx.moveTo(cx + R * Math.cos(aa + 0.02), cy + R * TILT * Math.sin(aa + 0.02)); ctx.lineTo(cx + R * Math.cos(aa), cy + R * TILT * Math.sin(aa)); ctx.stroke(); }
      ctx.globalAlpha = 1;
      let lx = cx - x, ly = cy - y; const ll = Math.hypot(lx, ly) || 1; lx /= ll; ly /= ll;
      if (a.working) { const k = (t / 45) % 14; ctx.strokeStyle = col; ctx.globalAlpha = (1 - k / 14) * 0.7; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.arc(x, y, r * 1.35 + k * 1.6, 0, 7); ctx.stroke(); ctx.globalAlpha = 1; }
      PL.moons(ctx, p, x, y, r, t, false, lx, ly); PL.draw(ctx, p, x, y, r, t, lx, ly); PL.moons(ctx, p, x, y, r, t, true, lx, ly);
      ctx.textAlign = 'center'; ctx.shadowColor = 'rgba(0,0,0,.8)'; ctx.shadowBlur = 6;
      ctx.font = `600 ${Math.round(11 + q.depth * 3)}px Inter, sans-serif`; ctx.fillStyle = `rgba(236,232,222,${0.7 + q.depth * 0.3})`;
      ctx.fillText(a.title || cap(a.name), x, y + r * 1.15 + 15);
      if (a.working) { ctx.font = '600 9.5px Inter, sans-serif'; ctx.fillStyle = '#8fb8ff'; ctx.fillText('WORKING', x, y + r * 1.15 + 28); }
      ctx.shadowBlur = 0;
    };
    P.filter((q) => q.y < cy).sort((m, n) => m.y - n.y).forEach(one);
    const sunR = Math.max(20, Math.min(52, rx * 0.075)), pulse = 1 + Math.sin(t / 1400) * 0.04;
    const cor = ctx.createRadialGradient(cx, cy, sunR * 0.5, cx, cy, sunR * 4.2 * pulse);
    cor.addColorStop(0, 'rgba(255,226,160,.55)'); cor.addColorStop(0.25, 'rgba(255,200,120,.18)'); cor.addColorStop(1, 'rgba(255,190,110,0)');
    ctx.fillStyle = cor; ctx.beginPath(); ctx.arc(cx, cy, sunR * 4.2 * pulse, 0, 7); ctx.fill();
    ctx.save(); ctx.translate(cx, cy); ctx.rotate(t / 16000);
    for (let k = 0; k < 16; k++) { const a = k / 16 * Math.PI * 2, l = k % 2 ? 1.55 : 1.9; ctx.strokeStyle = 'rgba(255,222,160,.22)'; ctx.lineWidth = 1.6; ctx.lineCap = 'round'; ctx.beginPath(); ctx.moveTo(Math.cos(a) * sunR * 1.25, Math.sin(a) * sunR * 1.25); ctx.lineTo(Math.cos(a) * sunR * l, Math.sin(a) * sunR * l); ctx.stroke(); }
    ctx.restore(); ctx.lineCap = 'butt';
    const sg = ctx.createRadialGradient(cx - sunR * .25, cy - sunR * .3, sunR * .1, cx, cy, sunR);
    sg.addColorStop(0, '#fffaf0'); sg.addColorStop(.35, '#fbe6b8'); sg.addColorStop(.75, '#e9c27c'); sg.addColorStop(1, '#b8873f');
    ctx.fillStyle = sg; ctx.beginPath(); ctx.arc(cx, cy, sunR, 0, 7); ctx.fill();
    ctx.fillStyle = 'rgba(139,146,168,.9)'; ctx.font = '600 10px Inter, sans-serif'; ctx.textAlign = 'center'; ctx.fillText('Y O U', cx, cy + sunR * 1.9 + 14);
    P.filter((q) => q.y >= cy).sort((m, n) => m.y - n.y).forEach(one);
  }

  function render(el, d) {
    if (!el) return;
    if (!d || d.error) { el.innerHTML = `<div class="dsp-empty">${esc((d && d.error) || 'Connecting…')}</div>`; ORB.d = null; return; }
    if (!el.querySelector('.dsp')) {
      el.innerHTML = `<div class="dsp"><div class="dsp-head"><div><div class="dsp-kicker">Orrery · live</div><h1 data-f="title"></h1></div>
        <div class="dsp-clock"><b data-clock></b><span data-date></span></div></div>
        <div class="dsp-stats" data-f="stats"></div>
        <div class="dsp-grid"><div class="dsp-orbit"><canvas></canvas></div><div class="dsp-side" data-f="side"></div></div>
        <div class="dsp-agents" data-f="agents"></div><div data-f="alert"></div></div>`;
      ORB.el = el.querySelector('canvas'); ORB.planets = {};
    }
    ORB.d = d;
    if (!ORB.raf) ORB.raf = requestAnimationFrame(orbitFrame);
    const A = d.agents || [], f = (k) => el.querySelector(`[data-f="${k}"]`);
    const working = A.filter((a) => a.working).length, failed = (d.routines && d.routines.failed) || 0, issues = (d.health && d.health.issues) || 0;
    f('title').textContent = d.title || 'Apoji Group';
    el.querySelector('[data-clock]').textContent = new Date().toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
    el.querySelector('[data-date]').textContent = new Date().toLocaleDateString([], { weekday: 'long', month: 'long', day: 'numeric' });
    f('stats').innerHTML = `<div><span>Working now</span><b>${working}<small> of ${A.length}</small></b></div>
        <div><span>Tokens today</span><b>${tok(d.tokens_today)}</b></div>
        ${d.cost_today != null ? `<div><span>Cost today</span><b>$${Number(d.cost_today || 0).toFixed(2)}</b></div>` : ''}
        <div><span>Routines</span><b class="${failed ? 'bad' : ''}">${failed ? failed + ' failed' : 'all ok'}</b></div>
        <div><span>Handoffs open</span><b>${d.handoffs_open || 0}</b></div>
        <div><span>Gateway</span><b class="${d.gateway === false ? 'bad' : ''}">${d.gateway === false ? 'down' : 'online'}</b></div>`;
    f('side').innerHTML = `<div class="dsp-box"><h3>Coming up</h3>${(d.upcoming || []).slice(0, 5).map((r) => `<div class="dsp-row"><b>${day(r.at)}</b><span>${esc(cap(r.agent))} · ${esc(r.name)}</span></div>`).join('') || '<div class="dsp-row"><span>Nothing scheduled</span></div>'}</div>
        <div class="dsp-box"><h3>Just ran</h3>${(d.recent || []).slice(0, 5).map((r) => `<div class="dsp-row"><b class="${r.ok ? 'ok' : 'bad'}">${r.ok ? '✓' : '!'}</b><span>${esc(cap(r.agent))} · ${esc(r.name)} <i>${ago(r.at)}</i></span></div>`).join('') || '<div class="dsp-row"><span>No runs yet</span></div>'}</div>
        <div class="dsp-box"><h3>Activity</h3>${(d.activity || []).slice(0, 4).map((r) => `<div class="dsp-row"><b>${r.live ? '●' : '·'}</b><span>${esc(cap(r.agent))} · ${esc(r.title)} <i>${ago(r.at)}</i></span></div>`).join('') || '<div class="dsp-row"><span>Quiet so far</span></div>'}</div>`;
    const SH = window.OrreryShared;
    f('agents').innerHTML = A.map((a, i) => { const c = SH ? SH.colors(i) : ['#fff', HUES[i % HUES.length], '#000']; return `<div class="dsp-agent${a.working ? ' on' : ''}"><span class="dsp-ball" style="background:radial-gradient(circle at 34% 30%,${c[0]},${c[1]} 45%,${c[2]})"></span>
        <div class="dsp-an"><b>${esc(a.title || cap(a.name))}</b><span>${esc(a.status || (a.working ? 'working' : a.presence || ''))}</span></div>
        ${a.health != null ? `<span class="dsp-score" style="color:${grade(a.health_grade)}">${a.health}</span>` : ''}</div>`; }).join('');
    f('alert').innerHTML = issues ? `<div class="dsp-alert">${issues} health ${issues === 1 ? 'problem' : 'problems'}${d.health && d.health.top ? ': ' + esc(d.health.top) : ''}</div>` : '';
  }
  setInterval(() => document.querySelectorAll('[data-clock]').forEach((c) => { c.textContent = new Date().toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }); }), 15e3);
  window.OrreryDisplay = { render };

  // Standalone page: display.html#server=…&dk=…
  if (document.body && document.body.dataset.standalone === 'display') {
    const h = new URLSearchParams(location.hash.slice(1));
    let server = h.get('server'), dk = h.get('dk');
    try { if (server && dk) localStorage.setItem('orrery.display', JSON.stringify({ server, dk })); else ({ server, dk } = JSON.parse(localStorage.getItem('orrery.display') || '{}')); } catch (_) {}
    const el = document.getElementById('display');
    if (!server || !dk) { render(el, { error: 'Open this page with the display link from Orrery → Display.' }); return; }
    if (!/^https:\/\//.test(server)) server = 'https://' + server;
    const load = async () => {
      try { const r = await fetch(server.replace(/\/$/, '') + '/api/display?dk=' + encodeURIComponent(dk), { cache: 'no-store' }); const j = await r.json(); render(el, r.ok ? j : { error: j.error || 'Not allowed' }); }
      catch (_) { render(el, { error: 'Can’t reach Orrery. Is the computer awake, with Tailscale on here too?' }); }
    };
    load(); setInterval(load, 20e3);
    document.addEventListener('dblclick', () => { if (document.fullscreenElement) document.exitFullscreen(); else document.documentElement.requestFullscreen && document.documentElement.requestFullscreen(); });
  }
})();
