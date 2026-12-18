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
    const rings = (d.rings && d.rings.length) ? d.rings : SH.DEFAULT_RINGS, NR = rings.length, orbit = d.orbit || {};
    const placed = new Set(Object.values(orbit).flat());
    rings.forEach((rg, k) => {
      const R = rx * SH.ringRadius(k, NR);
      ctx.strokeStyle = 'rgba(143,184,255,.13)'; ctx.lineWidth = 1; ctx.beginPath(); ctx.ellipse(cx, cy, R, R * TILT, 0, 0, Math.PI * 2); ctx.stroke();
      ctx.fillStyle = 'rgba(139,146,168,.5)'; ctx.font = '600 10px Inter, sans-serif'; ctx.textAlign = 'center'; ctx.fillText(String(rg.name || '').toUpperCase(), cx, cy - R * TILT - 7);
    });
    const P = [];
    rings.forEach((rg, k) => {
      let names = (orbit[rg.id] || []).filter((n) => A.some((a) => a.name === n));
      if (k === NR - 1) names = names.concat(A.map((a) => a.name).filter((n) => !placed.has(n)));
      const R = rx * SH.ringRadius(k, NR), sp = SH.ringSpeed(k, NR);
      names.forEach((n, j) => {
        const i = A.findIndex((a) => a.name === n), a = A[i];
        const ang = (j / Math.max(1, names.length)) * Math.PI * 2 + t * sp * (a.working ? 2.2 : 1) + k * 0.7;
        const x = cx + R * Math.cos(ang), y = cy + R * TILT * Math.sin(ang), depth = (Math.sin(ang) + 1) / 2;
        P.push({ a, i, R, ang, x, y, r: Math.max(9, rx * 0.045) * (0.78 + depth * 0.4), depth });
      });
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
    const sunR = Math.max(18, Math.min(48, rx * 0.075)), pulse = 1 + Math.sin(t / 1400) * 0.04;
    const cor = ctx.createRadialGradient(cx, cy, sunR * 0.5, cx, cy, sunR * 4 * pulse);
    cor.addColorStop(0, 'rgba(255,226,160,.55)'); cor.addColorStop(0.25, 'rgba(255,200,120,.18)'); cor.addColorStop(1, 'rgba(255,190,110,0)');
    ctx.fillStyle = cor; ctx.beginPath(); ctx.arc(cx, cy, sunR * 4 * pulse, 0, 7); ctx.fill();
    const sg = ctx.createRadialGradient(cx - sunR * 0.3, cy - sunR * 0.3, sunR * 0.1, cx, cy, sunR);
    sg.addColorStop(0, '#fff6d8'); sg.addColorStop(0.5, '#ffd27a'); sg.addColorStop(1, '#e08a2c'); ctx.fillStyle = sg; ctx.beginPath(); ctx.arc(cx, cy, sunR, 0, 7); ctx.fill();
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
