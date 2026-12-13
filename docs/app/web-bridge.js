/* Web/phone version of the desktop bridge. Talks to your own Orrery over HTTPS (Tailscale) with your key.
   The key stays on this device (localStorage) and is only ever sent to the server you entered. */
(function () {
  const KEY = 'orrery.connection';
  let ready = null, conn = load(), demo = null, lastWhy = '';

  function load() { try { return JSON.parse(localStorage.getItem(KEY) || 'null'); } catch (_) { return null; } }
  function save(c) { conn = c; try { c ? localStorage.setItem(KEY, JSON.stringify(c)) : localStorage.removeItem(KEY); } catch (_) {} }
  function clean(u) { u = String(u || '').trim().replace(/\/+$/, ''); if (u && !/^https?:\/\//.test(u)) u = 'https://' + u; return u; }

  // a pairing link from the desktop app: #server=…&token=…  (read once, then removed from the address bar)
  function readHash() {
    if (location.hash.length <= 1) return false;
    const h = new URLSearchParams(location.hash.slice(1));
    let got = false;
    if (h.get('server') && h.get('token')) { save({ server: clean(h.get('server')), token: h.get('token') }); got = true; }
    if (h.get('demo') !== null) { demo = makeDemo(); got = true; }
    history.replaceState(null, '', location.pathname + location.search);
    return got;
  }
  readHash();
  addEventListener('hashchange', () => { if (readHash()) location.reload(); });

  async function api(path, body) {
    if (demo) return demo(path, body);
    if (!conn) return { error: 'not-connected' };
    try {
      const r = await fetch(conn.server + path, {
        method: body ? 'POST' : 'GET', mode: 'cors', cache: 'no-store',
        headers: { Authorization: `Bearer ${conn.token}`, 'X-Orrery-Key': conn.token, 'Content-Type': 'application/json' },
        body: body ? JSON.stringify(body) : undefined,
      });
      const data = await r.json().catch(() => ({}));
      if (r.status === 401) { lastWhy = data.why || ''; return { error: 'bad-key' }; }
      return r.ok ? { data } : { error: data.error || `HTTP ${r.status}`, data };
    } catch (e) { return { error: 'unreachable' }; }
  }

  function screen(msg) {
    let el = document.getElementById('connect');
    if (!el) {
      el = document.createElement('div'); el.id = 'connect'; el.className = 'overlay';
      el.innerHTML = `<div class="card glass"><h2>Connect to your Orrery</h2>
        <p>On your computer, open <b>Orrery → Phone</b> and scan the QR code with your phone's camera. Or enter it by hand:</p>
        <input class="input" id="cx-server" placeholder="https://your-mac.your-tailnet.ts.net" autocapitalize="off" autocorrect="off" spellcheck="false">
        <input class="input" id="cx-token" placeholder="Your Orrery key" style="margin-top:8px" autocapitalize="off" autocorrect="off" spellcheck="false" type="password">
        <p id="cx-msg" class="pa" style="min-height:1em"></p>
        <div class="btns"><button class="b b2" id="cx-demo">Try the demo</button><button class="b b1" id="cx-go">Connect</button></div>
        <p style="font-size:12px">Your key is kept on this device and only sent to the address above. New here? <a href="../" style="color:var(--gold)">What is Orrery?</a></p></div>`;
      document.body.appendChild(el);
      el.querySelector('#cx-go').onclick = () => {
        const server = clean(el.querySelector('#cx-server').value), token = el.querySelector('#cx-token').value.trim();
        if (!server || !token) { el.querySelector('#cx-msg').textContent = 'Enter both the address and the key.'; return; }
        save({ server, token }); demo = null; el.hidden = true; ready && ready();
      };
      el.querySelector('#cx-demo').onclick = () => { demo = makeDemo(); el.hidden = true; ready && ready(); };
    }
    if (conn) el.querySelector('#cx-server').value = conn.server;
    el.querySelector('#cx-msg').textContent = msg || '';
    el.hidden = false;
  }

  const MSG = { 'bad-key': 'Your computer answered, but refused this key. Scan the QR code in Orrery → Phone again.',
    unreachable: "Couldn't reach your computer. Is it awake, with Tailscale on and `tailscale serve` running?",
    'not-connected': '' };

  window.orrery = {
    api,
    info: async () => ({ web: true, core: (conn || demo) ? (demo ? 'demo' : 'web') : null, error: null, platform: 'web', version: '' }),
    retry: async () => ({ core: conn ? 'web' : null }),
    open: (url) => { if (/^https:\/\//.test(url)) window.open(url, '_blank', 'noopener'); },
    onReady: (cb) => { ready = cb; },
    problem: async (code) => {
      let msg = MSG[code] !== undefined ? MSG[code] : `Problem: ${code}`;
      if (code === 'bad-key' && lastWhy) msg += ` (${lastWhy})`;
      if (code === 'unreachable' && conn) {
        try { const r = await fetch(conn.server + '/api/ping', { mode: 'cors', cache: 'no-store' }); if (r.ok) msg = 'Your computer answered but the request was blocked by the browser. Update Orrery on your computer and try again.'; }
        catch (_) { msg = `Couldn't reach ${conn.server}. Is your computer awake, with Tailscale on (on both devices) and Orrery → Phone → Share turned on?`; }
      }
      screen(msg);
    },
    forget: () => { save(null); location.reload(); },
  };
  addEventListener('DOMContentLoaded', () => { if (!conn && !demo) screen(''); });

  // ---------- demo data (made-up agents) so anyone can try the app ----------
  function makeDemo() {
    const now = Date.now(), iso = (ms) => new Date(now + ms).toISOString();
    const A = [
      ['atlas', 'Atlas', ['discord', 'telegram'], 'task', 'Reviewing pull requests'],
      ['mira', 'Mira', ['discord'], 'custom', '🎧 Deep work until lunch', 50 * 60e3],
      ['juniper', 'Juniper', ['telegram'], 'default', 'Reading the docs'],
      ['archive', 'Archive', ['discord'], 'default', 'Every note in its place'],
      ['wren', 'Wren', ['discord'], 'task', 'Searching the web'],
      ['sentinel', 'Sentinel', ['discord', 'telegram'], 'default', 'Watching the logs'],
      ['guest', 'Guest', ['discord'], 'default', 'Come say hi'],
    ].map(([name, title, platforms, kind, text, left], i) => ({
      name, title, platforms, rotate_minutes: 20, live: { text, source: 'orrery' },
      role: ['orchestrator', 'assistant', 'coding', 'memory', 'news', 'security', 'public · guarded'][i],
      presence: kind === 'task' ? 'online' : 'idle', tokens_today: [42000, 61000, 87000, 9000, 118000, 14000, 3000][i],
      defaults: [text, 'On standby', 'Thinking it over'],
      status: { kind, text, until: left ? iso(left) : null, left: left ? '50m' : null, next_default: 'On standby', set_at: left ? iso(-70 * 60e3) : null },
      next_routine: name === 'mira' ? { name: 'Morning brief', at: iso(9 * 3600e3) } : null,
    }));
    const find = (n) => A.find((a) => a.name === n);
    return async (path, body) => {
      if (path === '/api/agents') return { data: A };
      const hourly = Array.from({ length: 24 }, (_, h) => (h <= new Date().getHours() ? Math.round(8000 + 30000 * Math.abs(Math.sin(h / 3))) : 0));
      if (path === '/api/overview') return { data: { version: 'demo', platforms: ['discord', 'telegram'], daemon: true, legacy_live_status: false, routines: 2, handoffs_open: 1,
        handoffs: [{ title: 'Fix the flaky CI test', sender: 'Atlas', receiver: 'Juniper', status: 'open' }, { title: 'File 3 articles', sender: 'Wren', receiver: 'Archive', status: 'done' }],
        alerts: [], gateway: { online: true, detail: '6h 12m' }, tokens_today: A.reduce((n, a) => n + a.tokens_today, 0), hourly, orbit: {} } };
      if (path === '/api/usage') return { data: { today: A.reduce((n, a) => n + a.tokens_today, 0), week: 2140000, cost_today: 1.84, hourly,
        daily: Array.from({ length: 7 }, (_, i) => ({ date: new Date(now - (6 - i) * 864e5).toISOString().slice(0, 10), tokens: 220000 + i * 31000 })),
        agents: Object.fromEntries(A.map((a) => [a.name, { today: a.tokens_today, week: a.tokens_today * 6, sessions_today: Math.ceil(a.tokens_today / 9000), cost_today: a.tokens_today * 0.000004, model: 'demo-model' }])) } };
      if (path === '/api/personas') return { data: A.map((a) => ({ name: a.name, title: a.title, role: a.role, model: 'demo-model', platforms: a.platforms, has_soul: true, soul: `# ${a.title}\n\nYou are ${a.title}, the team's ${a.role}.\nKeep replies short and kind.` })) };
      if (path.startsWith('/api/logs')) return { data: { sources: ['gateway'], source: 'gateway', lines: A.map((a, i) => `2026-12-12 09:0${i}:00 INFO gateway.discord: [${a.name}] ${a.status.text}`) } };
      if (path.startsWith('/api/limits')) return { data: { ok: true, provider: 'nous', plan: 'Hermes Plus', windows: [{ label: 'Today', used_percent: 26, resets_at: iso(11 * 3600e3) }, { label: 'This week', used_percent: 66, resets_at: iso(80 * 3600e3) }, { label: 'This month', used_percent: 22, resets_at: iso(655 * 3600e3) }], details: [{ label: 'Top-up credits', value: '$10.00' }] } };
      if (path === '/api/settings') return { data: { version: 'demo', orbit: {}, roles: {}, rotate_minutes: 20, presence: { working: 'online', idle: 'idle', idle_after: 25 }, handoffs_dir: '', api_port: 9230, allowed_origins: [], agents: A.map((a) => a.name) } };
      if (path.startsWith('/api/activity')) return { data: A.flatMap((a, i) => [0, 1, 2].map((k) => ({ agent: a.name, title: ['Release notes draft', 'Fix the flaky CI test', 'Plan the week', 'Summarise 14 feeds', 'Vault tidy-up', 'Check the logs', 'Say hi in #lounge'][(i + k) % 7], source: a.platforms[0], model: 'demo-model', at: now / 1000 - (i * 900 + k * 7200), messages: 6 + i * 3, tools: k * 4, tokens: 3000 + i * 1700, live: k === 0 && a.status.kind === 'task' }))).sort((x, y) => y.at - x.at) };
      if (path === '/api/routines') return { data: [{ agent: 'mira', name: 'Morning brief', schedule: '0 7 * * *', enabled: true, next_run: iso(9 * 3600e3), last_status: 'ok', deliver: 'discord', deliver_label: 'Discord · bot chat (mira)', id: '1' }, { agent: 'archive', name: 'Vault sync', schedule: '0 * * * *', enabled: true, next_run: iso(20 * 60e3), last_status: 'ok', deliver: 'local', deliver_label: 'saved locally', id: '2' }] };
      if (path === '/api/handoffs') return { data: [{ title: 'Write release notes', sender: 'Atlas', receiver: 'Mira', status: 'open', created: 'today' }] };
      if (path === '/api/health') return { data: [{ name: 'Demo mode', ok: true, detail: 'Made-up agents. Connect your own Orrery from the menu.' }] };
      if (path === '/api/phone') return { error: 'demo' };
      const a = body && find(body.agent);
      if (!a) return { error: 'demo: read-only here' };
      if (path === '/api/status') { const m = { '30m': 30, '1h': 60, '2h': 120, '4h': 240, tonight: 300 }[body.for] || 0; Object.assign(a.status, { kind: 'custom', text: body.text, until: m ? iso(m * 60e3) : null, left: m ? `${Math.floor(m / 60) ? Math.floor(m / 60) + 'h ' : ''}${m % 60}m` : null, set_at: iso(0) }); a.live.text = body.text; return { data: {} }; }
      if (path === '/api/clear') { Object.assign(a.status, { kind: 'default', text: a.defaults[0], until: null, left: null }); a.live.text = a.defaults[0]; return { data: {} }; }
      if (path === '/api/defaults') { a.defaults = body.defaults; return { data: {} }; }
      if (path === '/api/rotate') { a.rotate_minutes = body.minutes; return { data: {} }; }
      return { error: 'demo' };
    };
  }
})();
