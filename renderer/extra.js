/* Orrery 0.10: budget guard, Away mode, run history, memory viewer, model switcher, handoff board,
   ring presets, Nexus alerts and phone notifications. Uses helpers from app.js. */
(function () {
  const X = { budget: null, away: null, mem: { agent: null, q: '', data: null, facts: null }, presets: null, nexus: null, push: null, models: null };
  const money = (v) => '$' + Number(v || 0).toFixed(2);
  const cap = (n) => (n ? n[0].toUpperCase() + n.slice(1) : '');
  const isDemo = () => !!(state.coreInfo && state.coreInfo.core === 'demo');
  const busy = (id) => { const a = document.activeElement; return !!(a && /^(INPUT|SELECT|TEXTAREA)$/.test(a.tagName) && a.closest('#' + id)); };   // typing pauses a redraw; a clicked button doesn't
  const pct = (a, b) => (b ? Math.min(100, (a / b) * 100) : 0);
  const barColor = (p) => (p >= 100 ? 'var(--red)' : p >= 80 ? 'var(--brass)' : 'var(--green)');
  const fmtSecs = (s) => (s == null ? '—' : s < 90 ? s + 's' : Math.round(s / 60) + 'm');
  const when = (iso) => (iso ? new Date(iso).toLocaleString([], { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }) : '—');

  // ================================================================ Away mode
  async function loadAway() { try { X.away = await call('/api/away'); } catch (_) { X.away = null; } drawAwayChip(); }
  function drawAwayChip() {
    const b = $('away-chip'); if (!b) return;
    const a = X.away; b.hidden = !a;
    if (!a) return;
    b.classList.toggle('on', !!a.on);
    b.innerHTML = a.on ? `<span class="pdot away"></span>Away · ${a.count} paused` : '<span class="pdot idle"></span>Away mode';
    b.title = a.on ? 'Every routine Orrery paused comes back when you turn this off' : 'Pause every routine until you come back';
  }
  async function toggleAway() {
    const a = X.away || {};
    if (!a.on && !(await modal('Turn on Away mode?', `<p>Orrery pauses every routine that's running on a schedule${a.set_status ? ` and sets everyone's status to “${S.esc(a.status)}”` : ''}. When you turn it off, only the routines it paused come back. Ones you paused yourself stay paused.</p>`, 'Go away'))) return;
    try { X.away = await call('/api/away', { on: !a.on }); toast(X.away.on ? `Away: paused ${X.away.count} routine(s)` : 'Welcome back, routines are running again'); } catch (e) { toast('Error: ' + e.message); }
    drawAwayChip(); refresh();
  }

  // ================================================================ budget (Usage page)
  async function budget() {
    const el = $('budget'); if (!el || busy('budget')) return;
    try { X.budget = await call('/api/budget'); } catch (_) { el.innerHTML = ''; return; }
    const b = X.budget, names = state.agents.map((a) => a.name);
    const row = (label, spent, lim, key) => { const p = pct(spent, lim); return `<div class="bg-row"><span class="bg-n">${S.esc(label)}</span><span class="bg-bar"><i style="width:${lim ? p : 0}%;background:${barColor(p)}"></i></span><span class="bg-v">${money(spent)}${lim ? ' / ' + money(lim) : ''}</span><input class="input bg-in" type="number" min="0" step="0.5" data-blim="${S.esc(key)}" value="${lim || ''}" placeholder="no limit"></div>`; };
    el.innerHTML = `<div class="lh" style="margin:22px 4px 8px">Budget guard</div><div class="glass budget">
      <div class="bg-head"><label class="tog only"><input type="checkbox" id="bg-on"${b.on ? ' checked' : ''}><span></span></label><div><b>${b.on ? 'Watching today’s spending' : 'Off'}</b><div class="sub2">Warns at <input class="input bg-in sm" type="number" min="10" max="100" id="bg-warn" value="${b.warn_at}">% · <label><input type="checkbox" id="bg-pause"${b.pause ? ' checked' : ''}> pause that agent’s routines until tomorrow when it goes over</label></div></div><span class="grow"></span>${Object.keys(b.paused || {}).length ? '<button class="b b2 sm" id="bg-resume">Resume paused routines</button>' : ''}<button class="b b1 sm" id="bg-save">Save</button></div>
      ${row('Whole team', b.team_spend, b.team, '_team')}
      ${names.map((n) => row(cap(n), b.spend[n] || 0, b.agents[n] || 0, n)).join('')}
      ${Object.keys(b.paused || {}).length ? `<div class="sub2 bg-note">Paused for today: ${Object.entries(b.paused).map(([k, v]) => `${S.esc(cap(k))} (${v.length})`).join(', ')}. They come back at midnight.</div>` : ''}
      <div class="sub2 bg-note">Costs are what Hermes estimates for each conversation and routine today.</div></div>`;
  }
  async function saveBudget() {
    const agents = {}; let team = 0;
    document.querySelectorAll('[data-blim]').forEach((i) => { const v = parseFloat(i.value) || 0; if (i.dataset.blim === '_team') team = v; else if (v > 0) agents[i.dataset.blim] = v; });
    try { await call('/api/budget', { on: $('bg-on').checked, pause: $('bg-pause').checked, warn_at: parseInt($('bg-warn').value, 10) || 80, team, agents }); toast('Budget saved'); } catch (e) { toast('Error: ' + e.message); }
    document.activeElement.blur(); budget();
  }

  // ================================================================ Nexus alerts + phone notifications (Usage / Settings)
  async function nexusAlerts() {
    const el = $('nexus-alerts'); if (!el || busy('nexus-alerts')) return;
    try { X.nexus = await call('/api/nexus-alerts'); } catch (_) { el.innerHTML = ''; return; }
    const n = X.nexus, f = (k, label, unit) => `<label class="na-f"><span>${label}</span><input class="input bg-in" type="number" min="0" id="na-${k}" value="${n[k] || ''}" placeholder="off"><small>${unit}</small></label>`;
    el.innerHTML = `<div class="glass na"><label class="tog only"><input type="checkbox" id="na-on"${n.on ? ' checked' : ''}><span></span></label><div><b>Nexus usage alerts</b><div class="sub2">Tell me when today passes…</div></div>
      ${f('messages', 'Messages', 'a day')}${f('voice_minutes', 'Voice', 'min a day')}${f('axiom_minutes', 'Axiom', 'min a day')}<button class="b b1 sm" id="na-save">Save</button></div>`;
  }
  async function saveNexus() {
    const v = (k) => parseInt($('na-' + k).value, 10) || 0;
    try { await call('/api/nexus-alerts', { on: $('na-on').checked, messages: v('messages'), voice_minutes: v('voice_minutes'), axiom_minutes: v('axiom_minutes') }); toast('Nexus alerts saved'); } catch (e) { toast('Error: ' + e.message); }
    document.activeElement.blur(); nexusAlerts();
  }
  async function settingsMore() {
    const el = $('settings-v10'); if (!el || busy('settings-v10')) return;
    try { [X.away, X.push] = await Promise.all([call('/api/away'), call('/api/phone-push')]); } catch (_) { el.innerHTML = ''; return; }
    const a = X.away, s = a.schedule, p = X.push;
    el.innerHTML = `<div class="lh" style="margin:22px 4px 8px">Away mode</div><div class="glass setbox">
      <div class="setrow"><div><b>Away every night</b><div class="sub2">Pauses every routine between these times, then brings back only what it paused.</div></div><label class="tog only"><input type="checkbox" id="aw-sch"${s.on ? ' checked' : ''}><span></span></label></div>
      <div class="setrow"><span>From</span><input class="input sm" type="time" id="aw-start" value="${S.esc(s.start)}"><span>to</span><input class="input sm" type="time" id="aw-end" value="${S.esc(s.end)}"></div>
      <div class="setrow"><div><b>Set everyone’s status while away</b></div><input class="input" id="aw-status" maxlength="80" value="${S.esc(a.status)}" style="max-width:220px"><label class="tog only"><input type="checkbox" id="aw-setst"${a.set_status ? ' checked' : ''}><span></span></label></div>
      <div class="setrow"><span class="grow"></span><button class="b b1 sm" id="aw-save">Save</button></div></div>
      <div class="lh" style="margin:22px 4px 8px">Phone notifications</div><div class="glass setbox" id="pp-box">${pushBox(p)}</div>`;
  }
  // ---- phone notifications: Web Push from this computer, like Nexus '28 (no extra app, no server)
  const web = () => !!(state.coreInfo && state.coreInfo.web);
  const ios = () => /iPhone|iPad|iPod/.test(navigator.userAgent);
  const standalone = () => (window.matchMedia && matchMedia('(display-mode: standalone)').matches) || navigator.standalone === true;
  const canPush = () => 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window;
  const mine = () => { try { return localStorage.getItem('orrery.push') || ''; } catch (_) { return ''; } };
  function pushBox(p) {
    const list = (p.phones || []).map((d, i) => `<div class="setrow"><span class="pdot"></span><div><b>${S.esc(d.device)}</b><div class="sub2">since ${d.added ? new Date(d.added * 1000).toLocaleDateString([], { month: 'short', day: 'numeric' }) : '—'}</div></div><button class="mini-b" data-pprm="${i}">Remove</button></div>`).join('');
    if (!p.ready) return '<div class="setrow"><div><b>Phone notifications need an update</b><div class="sub2">This copy of Orrery is missing its encryption library. Run the update again (npm run install-app).</div></div></div>';
    let here = '';
    if (web()) {
      here = !canPush() || (ios() && !standalone())
        ? `<div class="setrow"><div><b>Add Orrery to your Home Screen first</b><div class="sub2">${ios() ? 'In Safari tap Share → Add to Home Screen, then open Orrery from there and come back here.' : 'This browser can’t show notifications from a web app.'} That’s how iPhones allow notifications from web apps.</div></div></div>`
        : `<div class="setrow"><div><b>${mine() ? 'This phone gets notifications' : 'Get notifications on this phone'}</b><div class="sub2">Your computer sends them itself, encrypted for this phone only. Nothing goes through another app or server.</div></div>${mine() ? '<button class="b b2 sm" id="pp-off">Turn off here</button>' : '<button class="b b1 sm" id="pp-here">Turn on</button>'}</div>`;
    }
    return `${here}
      <div class="setrow"><div><b>Push to my phones</b><div class="sub2">${web() ? 'Routine results, budget and Away alerts, Nexus alerts and gateway problems.' : 'Routine results, budget and Away alerts, Nexus alerts and gateway problems, even when Orrery’s window is closed. To add a phone: open the Orrery phone app from its Home Screen icon → Settings → Turn on.'}</div></div><label class="tog only"><input type="checkbox" id="pp-on"${p.on ? ' checked' : ''}><span></span></label></div>
      ${list || '<div class="setrow"><span class="sub2">No phones yet.</span></div>'}
      <div class="setrow"><label><input type="checkbox" id="pp-quiet"${p.quiet ? ' checked' : ''}> Respect quiet hours</label><span class="grow"></span><button class="b b2 sm" id="pp-test"${(p.phones || []).length ? '' : ' disabled'}>Send a test</button><button class="b b1 sm" id="pp-save">Save</button></div>`;
  }
  const b64u = (s) => { const b = atob((s + '='.repeat((4 - (s.length % 4)) % 4)).replace(/-/g, '+').replace(/_/g, '/')); return Uint8Array.from(b, (c) => c.charCodeAt(0)); };
  async function pushHere(on) {
    try {
      const reg = await navigator.serviceWorker.register('sw.js'); await navigator.serviceWorker.ready;
      if (!on) { const sub = await reg.pushManager.getSubscription(); if (sub) { await call('/api/push/unsubscribe', { endpoint: sub.endpoint }).catch(() => {}); await sub.unsubscribe(); } try { localStorage.removeItem('orrery.push'); } catch (_) {} toast('Turned off on this phone'); return settingsMore(); }
      if ((await Notification.requestPermission()) !== 'granted') return toast('Notifications are off for Orrery in Settings → Notifications');
      const P = X.push || await call('/api/phone-push');
      let sub = await reg.pushManager.getSubscription();
      if (sub && mine() && mine() !== P.key) { await sub.unsubscribe(); sub = null; }
      sub = sub || await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: b64u(P.key) });
      const device = /iPad/.test(navigator.userAgent) ? 'iPad' : /iPhone/.test(navigator.userAgent) ? 'iPhone' : /Android/.test(navigator.userAgent) ? 'Android phone' : 'Browser';
      await call('/api/push/subscribe', { subscription: sub.toJSON(), device });
      try { localStorage.setItem('orrery.push', P.key); } catch (_) {}
      toast('Notifications are on for this phone'); settingsMore();
    } catch (e) { toast('Couldn’t turn on notifications: ' + e.message); }
  }
  if (navigator.serviceWorker) navigator.serviceWorker.addEventListener('message', (e) => { if (e.data && e.data.type === 'goto') { const v = (e.data.url.split('#')[1] || ''); if (v) goView(v); } });

  // ================================================================ run history (Routines)
  function addHistoryButtons() {
    document.querySelectorAll('#routines [data-redit]').forEach((b) => {
      if (b.parentNode.querySelector('[data-rhist]')) return;
      const h = document.createElement('button'); h.className = 'mini-b'; h.textContent = 'History';
      h.dataset.rhist = b.dataset.redit; h.dataset.agentR = b.dataset.agentR; b.parentNode.insertBefore(h, b);
    });
    if (isDemo()) (state.routines || []).forEach((r, i) => { const td = document.querySelectorAll('#routines tr')[i + 1]; if (td && !td.querySelector('[data-rhist]')) { const c = td.lastElementChild; c.innerHTML = `<button class="mini-b" data-rhist="${S.esc(r.id)}" data-agent-r="${S.esc(r.agent)}">History</button>`; } });
  }
  async function history(agent, id) {
    let r; try { r = await call(`/api/routine/history?agent=${encodeURIComponent(agent)}&id=${encodeURIComponent(id)}`); } catch (e) { return toast('Error: ' + e.message); }
    const name = ((state.routines || []).find((x) => x.id === id) || {}).name || id, s = r.summary;
    const maxS = Math.max(1, ...r.runs.map((x) => x.seconds || 0));
    modal(`${cap(agent)} · ${name}`, `<div class="hist">
      <div class="hist-sum"><div><b>${s.runs}</b><small>runs</small></div><div><b class="ok">${s.ok}</b><small>finished</small></div><div><b class="${s.failed ? 'pa' : ''}">${s.failed}</b><small>failed</small></div><div><b>${fmtSecs(s.avg_seconds)}</b><small>average</small></div><div><b>${money(s.cost)}</b><small>cost</small></div></div>
      <div class="hist-list">${r.runs.map((x) => `<div class="hrun ${x.status}"${x.output ? ` data-hout="${S.esc(x.output)}" data-hagent="${S.esc(agent)}" data-hid="${S.esc(id)}"` : ''}>
        <span class="hdot"></span><span class="hw">${when(x.started || x.finished)}</span>
        <span class="hbar"><i style="width:${((x.seconds || 0) / maxS) * 100}%"></i></span><span class="hs">${fmtSecs(x.seconds)}</span>
        <span class="ht">${x.tokens ? fmtTok(x.tokens) + ' tok' : ''}${x.cost ? ' · ' + money(x.cost) : ''}</span>
        <div class="hp">${S.esc(x.error || x.preview || (x.status === 'completed' ? '' : x.status))}${x.delivered && x.delivered !== 'delivered' ? ` <span class="no">(${S.esc(x.delivered)})</span>` : ''}</div></div>`).join('') || '<div class="empty">No runs recorded yet.</div>'}</div>
      <div class="hist-out" id="hist-out" hidden></div></div>`);
  }
  async function showOutput(el) {
    const box = $('hist-out'); if (!box) return;
    try { const o = await call(`/api/routine/output?agent=${encodeURIComponent(el.dataset.hagent)}&id=${encodeURIComponent(el.dataset.hid)}&run=${encodeURIComponent(el.dataset.hout)}`); box.hidden = false; box.innerHTML = `<div class="sub2">What it said · ${S.esc(el.dataset.hout.replace('_', ' '))}</div><pre>${S.esc(o.text || '(empty)')}</pre>`; box.scrollIntoView({ block: 'nearest' }); } catch (e) { toast('Error: ' + e.message); }
  }

  // ================================================================ memory
  async function memory() {
    const el = $('memory'); if (!el || (document.activeElement && document.activeElement.id === 'mem-q')) return;   // only typing pauses it; a clicked agent button has focus too
    if (!X.mem.list) { try { X.mem.list = (await call('/api/memory')).agents; } catch (e) { el.innerHTML = `<div class="empty">${S.esc(e.message)}</div>`; return; } }
    if (!X.mem.agent) X.mem.agent = '_shared';
    const ask = X.mem.agent, n = (X.mem.req = (X.mem.req || 0) + 1);
    if (X.mem.agent !== '_shared' && (!X.mem.data || X.mem.data.name !== ask)) { X.mem.data = { name: ask, files: [], loading: true }; drawMemory(); }
    try {
      if (ask === '_shared') { const f = await call('/api/memory/facts?q=' + encodeURIComponent(X.mem.q || '')); if (n === X.mem.req) X.mem.facts = f; }
      else { const d = await call('/api/memory?agent=' + encodeURIComponent(ask)); if (n === X.mem.req) X.mem.data = d; }
    } catch (e) { toast('Error: ' + e.message); }
    if (n === X.mem.req && X.mem.agent === ask) drawMemory();   // a slower, older answer never draws over a newer click
  }
  function drawMemory() {
    const el = $('memory'), L = X.mem.list || [], cur = X.mem.agent;
    const side = `<div class="chatlist glass"><button class="crow${cur === '_shared' ? ' on' : ''}" data-mem="_shared"><span class="memicon">✦</span><span><b>Shared memory</b><small>what the whole team knows</small></span></button>${L.map((a) => { const i = state.agents.findIndex((x) => x.name === a.name); return `<button class="crow${cur === a.name ? ' on' : ''}" data-mem="${S.esc(a.name)}"><span class="ball" style="width:26px;height:26px;${ballStyle(Math.max(0, i))}"></span><span><b>${S.esc(a.title)}</b><small>${a.files.length ? a.files.map((f) => f.name.replace('.md', '').toLowerCase()).join(' · ') : 'no notes yet'}</small></span></button>`; }).join('')}</div>`;
    let main;
    if (cur === '_shared') {
      const F = X.mem.facts || { facts: [], total: 0, categories: [] };
      main = `<div class="memh"><input class="input" id="mem-q" placeholder="Search ${F.total} facts…" value="${S.esc(X.mem.q || '')}"><span class="sub2">${F.facts.length} shown</span></div>
        <div class="facts">${F.facts.map((f) => `<div class="fact"><span class="fcat c-${S.esc(f.category)}">${S.esc(f.category)}</span><div>${S.esc(f.text)}${f.tags ? `<div class="sub2">${S.esc(f.tags.replace(/^keywords:\s*/, ''))}</div>` : ''}</div><span class="ftrust" title="How sure the team is">${Math.round(f.trust * 100)}%</span></div>`).join('') || `<div class="empty">${F.db ? 'Nothing matches.' : 'No shared memory store found.'}</div>`}</div>`;
    } else {
      const D = X.mem.data || { files: [] };
      main = D.loading ? '<div class="empty">Loading…</div>' : D.files.map((f) => `<div class="memfile"><div class="lh">${S.esc(f.what)} <span class="sub2">· ${S.esc(f.name)} · ${ago(f.updated)}</span></div>${f.entries.map((e) => `<div class="mement">${S.esc(e)}</div>`).join('')}</div>`).join('') || `<div class="empty">${S.esc(D.title || cap(cur))} hasn’t saved any memories yet.</div>`;
    }
    el.innerHTML = `<div class="chatwrap">${side}<div class="chatmain glass memmain">${main}<div class="sub2 chatnote">Read-only. Agents add and change these themselves.</div></div></div>`;
  }

  // ================================================================ model switcher (agent drawer)
  async function drawerModel(a) {
    const box = $('rp-today'); if (!box || !a) return;
    let c; try { c = X.models && X.models.at > Date.now() - 60e3 ? X.models : Object.assign(await call('/api/models'), { at: Date.now() }); X.models = c; } catch (_) { return; }
    const m = c.agents[a.name]; if (!m || box.querySelector('[data-model]')) return;
    box.insertAdjacentHTML('beforeend', `<span>Model</span><span><button class="mini-b mtag" data-model="${S.esc(a.name)}" title="Switch model">${S.esc((m.model || 'default').split('/').pop())} ▾</button></span>`);
  }
  async function switchModel(name) {
    const c = X.models || await call('/api/models'), m = c.agents[name] || {};
    const provs = Object.keys(c.providers);
    const opts = (p) => (c.providers[p] || []).map((x) => `<option value="${S.esc(x)}">`).join('');
    const ok = await modal(`Model for ${cap(name)}`, `<div class="redit"><p class="sub2">Now: <b>${S.esc(m.model || 'default')}</b>${m.provider ? ' on ' + S.esc(m.provider) : ''}</p>
      <label class="fld"><span>Provider</span><select class="sel" id="mm-prov">${provs.map((p) => `<option${p === m.provider ? ' selected' : ''}>${S.esc(p)}</option>`).join('')}</select></label>
      <label class="fld"><span>Model</span><input class="input" id="mm-model" list="mm-list" value="${S.esc(m.model || '')}" placeholder="Type to search the models Hermes has seen"><datalist id="mm-list">${opts(m.provider || provs[0])}</datalist></label>
      <p class="sub2">Saved with <code>hermes config set</code> after a backup of config.yaml. New conversations use it right away; restart the gateway to switch ones already running.</p></div>`, 'Switch');
    setTimeout(() => { const p = $('mm-prov'); if (p) p.onchange = () => { $('mm-list').innerHTML = opts(p.value); }; }, 0);
    if (!ok) return;
    const model = $('mm-model').value.trim(), provider = $('mm-prov').value;
    if (!model) return;
    try { const r = await call('/api/models', { agent: name, model, provider }); X.models = null; toast(`${cap(name)} now uses ${r.now.model}`); } catch (e) { toast('Error: ' + e.message); }
  }

  // ================================================================ handoff board (drag and drop)
  const COLS = [['open', 'Open'], ['done', 'Done'], ['declined', 'Declined']];
  function renderBoard() {
    const cols = { open: [], done: [], declined: [] };
    (state.handoffs || []).forEach((h) => (cols[h.status] || cols.open).push(h));
    $('handoffs').innerHTML = COLS.map(([k, t]) => `<div class="col" data-hcol="${k}"><h3>${t} · ${cols[k].length}</h3>${cols[k].map((h) => `<div class="card2" draggable="true" data-hcard="${S.esc(h.id)}"><div>${S.esc(h.title)}</div><div class="who">${S.esc(h.sender)} → ${S.esc(h.receiver)}${h.created ? ' · ' + S.esc(h.created) : ''}</div>
      <select class="sel hmove" data-hmove="${S.esc(h.id)}" title="Move to"><option value="">Move to…</option>${COLS.filter(([c]) => c !== k).map(([c, ct]) => `<option value="${c}">${ct}</option>`).join('')}</select></div>`).join('') || '<div class="empty">Drop here</div>'}</div>`).join('');
  }
  async function moveHandoff(id, status) {
    const h = (state.handoffs || []).find((x) => x.id === id); if (!h || h.status === status) return;
    const was = h.status; h.status = status; renderBoard();
    try { await call('/api/handoffs/move', { id, status }); toast(`Moved to ${status}`); } catch (e) { h.status = was; renderBoard(); toast('Error: ' + e.message); }
  }
  let dragId = null;
  document.addEventListener('dragstart', (e) => { const c = e.target.closest && e.target.closest('[data-hcard]'); if (!c) return; dragId = c.dataset.hcard; c.classList.add('drag'); e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', dragId); });
  document.addEventListener('dragend', (e) => { const c = e.target.closest && e.target.closest('[data-hcard]'); if (c) c.classList.remove('drag'); document.querySelectorAll('.col.over').forEach((x) => x.classList.remove('over')); });
  document.addEventListener('dragover', (e) => { const col = e.target.closest && e.target.closest('[data-hcol]'); if (!col || !dragId) return; e.preventDefault(); document.querySelectorAll('.col.over').forEach((x) => x !== col && x.classList.remove('over')); col.classList.add('over'); });
  document.addEventListener('drop', (e) => { const col = e.target.closest && e.target.closest('[data-hcol]'); if (!col || !dragId) return; e.preventDefault(); col.classList.remove('over'); const id = dragId; dragId = null; moveHandoff(id, col.dataset.hcol); });

  // ================================================================ ring presets (Statuses)
  async function ringPresets() {
    const el = $('ring-presets'); if (!el || busy('ring-presets')) return;
    try { X.presets = await call('/api/ring-presets'); } catch (_) { el.innerHTML = ''; return; }
    const P = X.presets, title = (n) => (state.agents.find((a) => a.name === n) || {}).title || cap(n);
    el.innerHTML = `<div class="glass rings">${P.rings.map((r) => { const who = P.orbit[r.id] || []; return `<div class="rpr"><span class="bl">${S.esc(r.name)}</span><span class="rwho">${who.length ? who.map((n) => S.esc(title(n))).join(', ') : '<span class="no">nobody</span>'}</span>
      <span class="rp">${P.presets.map((p, i) => `<button class="chip2" data-rp="${i}" data-ring="${S.esc(r.id)}"${who.length ? '' : ' disabled'}>${S.esc(p.text)}${p.minutes ? ` <small>${p.minutes >= 60 ? p.minutes / 60 + 'h' : p.minutes + 'm'}</small>` : ''}</button>`).join('')}<button class="chip2 clr" data-rp="clear" data-ring="${S.esc(r.id)}"${who.length ? '' : ' disabled'}>Clear</button></span></div>`; }).join('')}
      <div class="rpr"><span class="bl">Presets</span><input class="input small" id="rp-newtext" maxlength="128" placeholder="New preset, e.g. 📚 Studying"><select class="sel" id="rp-newmin"><option value="30">30m</option><option value="60">1h</option><option value="120" selected>2h</option><option value="0">no end</option></select><button class="mini-b go" id="rp-add">Add</button>${P.presets.length ? `<select class="sel" id="rp-del"><option value="">Remove…</option>${P.presets.map((p, i) => `<option value="${i}">${S.esc(p.text)}</option>`).join('')}</select>` : ''}</div></div>`;
  }
  async function applyPreset(ring, i) {
    const p = i === 'clear' ? null : X.presets.presets[+i];
    try { const r = await call('/api/status/ring', { ring, text: p ? p.text : '', minutes: p ? p.minutes : 0 }); toast(p ? `${r.agents.length} agent(s): ${p.text}` : `Cleared ${r.agents.length} agent(s)`); } catch (e) { toast('Error: ' + e.message); }
    refresh();
  }
  async function savePresets(list) { try { await call('/api/ring-presets', { presets: list }); } catch (e) { toast('Error: ' + e.message); } document.activeElement.blur(); ringPresets(); }

  // ================================================================ wiring
  document.addEventListener('click', (e) => {
    const t = e.target.closest && e.target.closest('button, [data-hout], [data-mem]'); if (!t) return;
    if (t.id === 'away-chip') return toggleAway();
    if (t.id === 'bg-save') return saveBudget();
    if (t.id === 'bg-resume') return call('/api/budget/resume', {}).then((r) => { toast(`Resumed ${r.resumed} routine(s)`); budget(); }).catch((er) => toast('Error: ' + er.message));
    if (t.id === 'na-save') return saveNexus();
    if (t.dataset.rhist) return history(t.dataset.agentR, t.dataset.rhist);
    if (t.dataset.hout) return showOutput(t);
    if (t.dataset.mem) { X.mem.agent = t.dataset.mem; X.mem.data = null; return memory(); }
    if (t.dataset.model) return switchModel(t.dataset.model);
    if (t.dataset.rp !== undefined && t.dataset.ring) return applyPreset(t.dataset.ring, t.dataset.rp);
    if (t.id === 'rp-add') { const v = $('rp-newtext').value.trim(); if (v) savePresets(X.presets.presets.concat([{ text: v, minutes: +$('rp-newmin').value }])); return; }
    if (t.id === 'aw-save') return call('/api/away', { schedule: { on: $('aw-sch').checked, start: $('aw-start').value, end: $('aw-end').value }, status: $('aw-status').value, set_status: $('aw-setst').checked }).then(() => { toast('Away mode saved'); document.activeElement.blur(); settingsMore(); loadAway(); }).catch((er) => toast('Error: ' + er.message));
    if (t.id === 'pp-save') return call('/api/phone-push', { on: $('pp-on').checked, quiet: $('pp-quiet').checked }).then(() => { toast('Saved'); document.activeElement.blur(); settingsMore(); }).catch((er) => toast('Error: ' + er.message));
    if (t.id === 'pp-here') return pushHere(true);
    if (t.id === 'pp-off') return pushHere(false);
    if (t.dataset.pprm !== undefined) return call('/api/phone-push', { remove: +t.dataset.pprm }).then(() => { toast('Removed'); settingsMore(); });
    if (t.id === 'pp-test') return call('/api/phone-push', { test: true }).then((r) => toast(`Sent to ${r.sent} phone(s)`)).catch((er) => toast(er.message));
  });
  document.addEventListener('change', (e) => {
    const t = e.target;
    if (t.dataset && t.dataset.hmove && t.value) moveHandoff(t.dataset.hmove, t.value);
    if (t.id === 'rp-del' && t.value !== '') savePresets(X.presets.presets.filter((_, i) => i !== +t.value));
  });
  document.addEventListener('input', (e) => {
    if (e.target.id !== 'mem-q') return;
    clearTimeout(X.mem.t); X.mem.q = e.target.value;
    X.mem.t = setTimeout(async () => { try { X.mem.facts = await call('/api/memory/facts?q=' + encodeURIComponent(X.mem.q)); } catch (_) {} const pos = e.target.selectionStart; drawMemory(); const i = $('mem-q'); if (i) { i.focus(); i.setSelectionRange(pos, pos); } }, 250);
  });

  // Hook into app.js's views.
  const _load = loadView;
  loadView = async function (v) {   // eslint-disable-line no-global-assign
    await _load(v);
    if (v === 'usage') { budget(); nexusAlerts(); }
    if (v === 'routines') addHistoryButtons();
    if (v === 'statuses') ringPresets();
    if (v === 'settings') settingsMore();
    if (v === 'memory') memory();
  };
  const _routines = renderRoutines;
  renderRoutines = function () { _routines(); addHistoryButtons(); };   // eslint-disable-line no-global-assign
  renderHandoffs = renderBoard;                                          // eslint-disable-line no-global-assign
  const _drawer = renderDrawerExtras;
  renderDrawerExtras = async function (a) { await _drawer(a); };   // the model now sits under the agent's name (v11.js)   // eslint-disable-line no-global-assign
  const _refresh = refresh;
  refresh = async function () { await _refresh(); loadAway(); };   // eslint-disable-line no-global-assign
  loadAway();
  window.OrreryExtra = { X, budget, memory, history, ringPresets, loadAway };
})();
