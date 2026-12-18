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

  function render(el, d) {
    if (!el) return;
    if (!d || d.error) { el.innerHTML = `<div class="dsp-empty">${esc((d && d.error) || 'Connecting…')}</div>`; return; }
    const A = d.agents || [];
    const working = A.filter((a) => a.working).length;
    const failed = (d.routines && d.routines.failed) || 0;
    const issues = (d.health && d.health.issues) || 0;
    el.innerHTML = `<div class="dsp">
      <div class="dsp-head"><div><div class="dsp-kicker">Orrery · live</div><h1>${esc(d.title || 'Apoji Group')}</h1></div>
        <div class="dsp-clock"><b data-clock>${new Date().toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}</b><span>${new Date().toLocaleDateString([], { weekday: 'long', month: 'long', day: 'numeric' })}</span></div></div>
      <div class="dsp-stats">
        <div><span>Working now</span><b>${working}<small> of ${A.length}</small></b></div>
        <div><span>Tokens today</span><b>${tok(d.tokens_today)}</b></div>
        ${d.cost_today != null ? `<div><span>Cost today</span><b>$${Number(d.cost_today || 0).toFixed(2)}</b></div>` : ''}
        <div><span>Routines</span><b class="${failed ? 'bad' : ''}">${failed ? failed + ' failed' : 'all ok'}</b></div>
        <div><span>Handoffs open</span><b>${d.handoffs_open || 0}</b></div>
        <div><span>Gateway</span><b class="${d.gateway === false ? 'bad' : ''}">${d.gateway === false ? 'down' : 'online'}</b></div>
      </div>
      <div class="dsp-grid">
        <div class="dsp-agents">${A.map((a, i) => `<div class="dsp-agent${a.working ? ' on' : ''}"><span class="dsp-ball" style="background:radial-gradient(circle at 34% 30%,#fff8,${HUES[i % HUES.length]} 45%,#0006)"></span>
          <div class="dsp-an"><b>${esc(a.title || cap(a.name))}</b><span>${esc(a.status || (a.working ? 'working' : a.presence || ''))}</span></div>
          ${a.health != null ? `<span class="dsp-score" style="color:${grade(a.health_grade)}">${a.health}</span>` : ''}</div>`).join('')}</div>
        <div class="dsp-side">
          <div class="dsp-box"><h3>Coming up</h3>${(d.upcoming || []).slice(0, 5).map((r) => `<div class="dsp-row"><b>${day(r.at)}</b><span>${esc(cap(r.agent))} · ${esc(r.name)}</span></div>`).join('') || '<div class="dsp-row"><span>Nothing scheduled</span></div>'}</div>
          <div class="dsp-box"><h3>Just ran</h3>${(d.recent || []).slice(0, 5).map((r) => `<div class="dsp-row"><b class="${r.ok ? 'ok' : 'bad'}">${r.ok ? '✓' : '!'}</b><span>${esc(cap(r.agent))} · ${esc(r.name)} <i>${ago(r.at)}</i></span></div>`).join('') || '<div class="dsp-row"><span>No runs yet</span></div>'}</div>
          <div class="dsp-box"><h3>Activity</h3>${(d.activity || []).slice(0, 5).map((r) => `<div class="dsp-row"><b>${r.live ? '●' : '·'}</b><span>${esc(cap(r.agent))} · ${esc(r.title)} <i>${ago(r.at)}</i></span></div>`).join('') || '<div class="dsp-row"><span>Quiet so far</span></div>'}</div>
        </div>
      </div>
      ${issues ? `<div class="dsp-alert">${issues} health ${issues === 1 ? 'problem' : 'problems'}${d.health && d.health.top ? ': ' + esc(d.health.top) : ''}</div>` : ''}
    </div>`;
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
