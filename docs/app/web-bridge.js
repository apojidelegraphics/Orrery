/* Web/phone version of the desktop bridge. Talks to your own Orrery over HTTPS (Tailscale) with your key.
   The key stays on this device (localStorage) and is only ever sent to the server you entered. */
(function () {
  const KEY = 'orrery.connection';
  let ready = null, demo = null, lastWhy = '', conn = load();

  // The connection is kept in three places so it survives closing the app, iOS clearing one of them,
  // and "Add to Home Screen" (which starts from the page's address): local storage, a cookie, and
  // a short #c=… code in this page's own address. All of them stay on this phone.
  function enc(c) { return btoa(unescape(encodeURIComponent(c.server + '\n' + c.token))).replace(/=+$/, ''); }
  function dec(v) { try { const [server, token] = decodeURIComponent(escape(atob(v))).split('\n'); return server && token ? { server, token } : null; } catch (_) { return null; } }
  function load() {
    try { const c = JSON.parse(localStorage.getItem(KEY) || 'null'); if (c && c.server && c.token) return c; } catch (_) {}
    const m = document.cookie.match(/(?:^|; )orrery_c=([^;]+)/);
    if (m) { const c = dec(decodeURIComponent(m[1])); if (c) return c; }
    const h = new URLSearchParams(location.hash.slice(1)).get('c');
    return h ? dec(h) : null;
  }
  function save(c) {
    conn = c;
    try { c ? localStorage.setItem(KEY, JSON.stringify(c)) : localStorage.removeItem(KEY); } catch (_) {}
    try { document.cookie = c ? `orrery_c=${encodeURIComponent(enc(c))}; max-age=${60 * 60 * 24 * 400}; path=/; secure; samesite=strict` : 'orrery_c=; max-age=0; path=/'; } catch (_) {}
    try { history.replaceState(null, '', location.pathname + location.search + (c ? '#c=' + enc(c) : '')); } catch (_) {}
  }
  function clean(u) { u = String(u || '').trim().replace(/\/+$/, ''); if (u && !/^https?:\/\//.test(u)) u = 'https://' + u; return u; }

  // a pairing link from the desktop app: #server=…&token=…  (read once, then removed from the address bar)
  function readHash() {
    if (location.hash.length <= 1) return false;
    const h = new URLSearchParams(location.hash.slice(1));
    let got = false;
    if (h.get('server') && h.get('token')) { save({ server: clean(h.get('server')), token: h.get('token') }); got = true; }
    else if (h.get('c')) { const c = dec(h.get('c')); if (c) { save(c); got = true; } }
    if (h.get('demo') !== null) { demo = makeDemo(); got = true; history.replaceState(null, '', location.pathname + location.search); }
    return got;
  }
  readHash();
  if (conn) save(conn);              // write it back everywhere (and into the address, for Add to Home Screen)
  addEventListener('hashchange', () => { const before = conn && enc(conn); if (readHash() && (!conn || enc(conn) !== before)) location.reload(); });

  async function api(path, body) {
    if (demo) return demo(path, body);
    if (!conn) return { error: 'not-connected' };
    // 1.1.2: a request that never answers (phone asleep, network switch) gives up instead of hanging the app.
    // Chat and Ask wait for the agent, so they get much longer.
    const slow = /^\/api\/(chat\/send|ask)/.test(path), ms = body ? (slow ? 11 * 60e3 : 60e3) : 20e3;
    const ctl = window.AbortController ? new AbortController() : null, tm = ctl ? setTimeout(() => ctl.abort(), ms) : null;
    try {
      const r = await fetch(conn.server + path, {
        signal: ctl ? ctl.signal : undefined,
        method: body ? 'POST' : 'GET', mode: 'cors', cache: 'no-store',
        headers: { Authorization: `Bearer ${conn.token}`, 'X-Orrery-Key': conn.token, 'Content-Type': 'application/json' },
        body: body ? JSON.stringify(body) : undefined,
      });
      const data = await r.json().catch(() => ({}));
      if (r.status === 401) { lastWhy = data.why || ''; return { error: 'bad-key' }; }
      return r.ok ? { data } : { error: data.error || `HTTP ${r.status}`, data };
    } catch (e) { return { error: 'unreachable' }; } finally { if (tm) clearTimeout(tm); }
  }

  function screen(msg) {
    let el = document.getElementById('connect');
    if (!el) {
      el = document.createElement('div'); el.id = 'connect'; el.className = 'overlay';
      el.innerHTML = `<div class="card glass"><h2>Connect to your Orrery</h2>
        <div class="nexus-in"><b>Sign in with your Nexus account</b><p style="margin:4px 0 8px">Works once your computer has <b>Settings → Nexus account → Let my phone connect by signing in</b> turned on.</p>
        <input class="input" id="cx-email" type="email" placeholder="Email" autocomplete="username" autocapitalize="off"><input class="input" id="cx-pass" type="password" placeholder="Password" autocomplete="current-password" style="margin-top:6px">
        <div class="btns" style="margin-top:8px"><button class="b b1" id="cx-nexus">Sign in and connect</button></div></div>
        <p style="margin-top:16px"><b>Or scan:</b> on your computer, open <b>Orrery → Phone</b> and scan the QR code with your phone's camera. You only do this once.</p>
        <p style="margin-bottom:6px"><b>Or type what Orrery → Phone shows you</b> under “Or type these on your phone”:</p>
        <label class="cx-l">Address</label>
        <input class="input" id="cx-server" placeholder="something.ts.net" autocapitalize="off" autocorrect="off" spellcheck="false" inputmode="url">
        <label class="cx-l">Key</label>
        <input class="input" id="cx-token" placeholder="the key shown on your computer" autocapitalize="off" autocorrect="off" spellcheck="false">
        <label class="cx-l">…or paste the whole phone link</label>
        <input class="input" id="cx-link" placeholder="https://apojidelegraphics.github.io/Orrery/app/#…" autocapitalize="off" autocorrect="off" spellcheck="false">
        <p id="cx-msg" class="pa" style="min-height:1em"></p>
        <div class="btns"><button class="b b2" id="cx-demo">Try the demo</button><button class="b b1" id="cx-go">Connect</button></div>
        <p style="font-size:12px">Your key is kept on this device and only sent to the address above. New here? <a href="../" style="color:var(--gold)">What is Orrery?</a></p></div>`;
      document.body.appendChild(el);
      el.querySelector('#cx-go').onclick = () => {
        const link = el.querySelector('#cx-link').value.trim();
        if (link && link.includes('#')) {
          const h = new URLSearchParams(link.slice(link.indexOf('#') + 1));
          const c = h.get('server') && h.get('token') ? { server: clean(h.get('server')), token: h.get('token') } : (h.get('c') ? dec(h.get('c')) : null);
          if (!c) { el.querySelector('#cx-msg').textContent = "That link doesn't look like an Orrery phone link."; return; }
          save(c); demo = null; el.hidden = true; ready && ready(); return;
        }
        const server = clean(el.querySelector('#cx-server').value), token = el.querySelector('#cx-token').value.replace(/\s+/g, '');
        if (!server || !token) { el.querySelector('#cx-msg').textContent = 'Enter both the address and the key (or paste the whole link).'; return; }
        save({ server, token }); demo = null; el.hidden = true; ready && ready();
      };
      el.querySelector('#cx-demo').onclick = () => { demo = makeDemo(); el.hidden = true; ready && ready(); };
      el.querySelector('#cx-nexus').onclick = async () => {
        const msg = el.querySelector('#cx-msg'), email = el.querySelector('#cx-email').value.trim(), pass = el.querySelector('#cx-pass').value;
        if (!email || !pass) { msg.textContent = 'Enter your Nexus email and password.'; return; }
        msg.textContent = 'Signing in…';
        try {
          const c = await nexusConnect(email, pass);
          el.querySelector('#cx-pass').value = '';
          save(c); demo = null; el.hidden = true; ready && ready();
        } catch (e) { msg.textContent = e.message; }
      };
    }
    if (conn) el.querySelector('#cx-server').value = conn.server.replace(/^https:\/\//, '');
    el.querySelector('#cx-msg').textContent = msg || '';
    el.hidden = false;
  }

  // Sign in with a Nexus account (Apoji Group): read this account's own Orrery phone connection.
  // The publishable key is public by design; row level security means you only ever see your own row.
  const NEXUS = { url: 'https://yzbnxpkuhlxsuwzbjifx.supabase.co', key: 'sb_publishable_LY-EZORCvEQqW6AeQC5a8w_Z7wmeyjn' };
  async function nexusConnect(email, password) {
    const r = await fetch(NEXUS.url + '/auth/v1/token?grant_type=password', { method: 'POST', headers: { apikey: NEXUS.key, 'Content-Type': 'application/json' }, body: JSON.stringify({ email, password }) });
    const s = await r.json().catch(() => ({}));
    if (!r.ok || !s.access_token) throw new Error("That email and password didn't match a Nexus account.");
    const q = await fetch(NEXUS.url + '/rest/v1/orrery_sync?select=phone&user_id=eq.' + encodeURIComponent(s.user.id), { headers: { apikey: NEXUS.key, Authorization: 'Bearer ' + s.access_token } });
    const rows = q.ok ? await q.json() : [];
    fetch(NEXUS.url + '/auth/v1/logout', { method: 'POST', headers: { apikey: NEXUS.key, Authorization: 'Bearer ' + s.access_token } }).catch(() => {});
    const ph = rows[0] && rows[0].phone;
    if (!ph || !ph.url || !ph.key) throw new Error('Signed in, but your computer hasn’t shared its connection yet. On your computer: Settings → Nexus account → Let my phone connect by signing in.');
    return { server: clean(ph.url), token: ph.key };
  }

  const MSG = { 'bad-key': 'Your computer answered, but refused this key. Scan the QR code in Orrery → Phone again.',
    unreachable: "Couldn't reach your computer. Is it awake, with Tailscale on (on both devices) and Orrery → Phone → Share turned on?",
    'not-connected': '' };

  window.orrery = {
    api,
    info: async () => ({ web: true, core: (conn || demo) ? (demo ? 'demo' : 'web') : null, error: null, platform: 'web', version: '' }),
    retry: async () => ({ core: conn ? 'web' : null }),
    open: (url) => { if (/^https:\/\//.test(url)) window.open(url, '_blank', 'noopener'); },
    onReady: (cb) => { ready = cb; },
    problem: async (code) => {
      if (code === 'unreachable' && conn) return reconnecting();   // keep the connection; just try again
      hideBanner();
      let msg = MSG[code] !== undefined ? MSG[code] : `Problem: ${code}`;
      if (code === 'bad-key' && lastWhy) msg += ` (${lastWhy})`;
      if (code === 'unreachable' && conn) {
        try { const r = await fetch(conn.server + '/api/ping', { mode: 'cors', cache: 'no-store' }); if (r.ok) msg = 'Your computer answered but the request was blocked by the browser. Update Orrery on your computer and try again.'; }
        catch (_) { msg = `Couldn't reach ${conn.server}. Is your computer awake, with Tailscale on (on both devices) and Orrery → Phone → Share turned on?`; }
      }
      screen(msg);
    },
    forget: () => { save(null); location.reload(); },
    connection: () => (conn ? { server: conn.server } : demo ? { server: 'demo' } : null),   // 1.1.2: for Settings → This phone (never the key)
    ok: () => { hideBanner(); tries = 0; },
  };

  // ---------- quiet reconnecting (phones drop the connection whenever the app is in the background) ----------
  let tries = 0, timer = null;
  function banner(text) {
    let b = document.getElementById('cx-banner');
    if (!b) { b = document.createElement('div'); b.id = 'cx-banner'; b.className = 'cx-banner'; document.body.appendChild(b); }
    b.innerHTML = text; b.hidden = false;
  }
  function hideBanner() { const b = document.getElementById('cx-banner'); if (b) b.hidden = true; clearTimeout(timer); }
  async function reconnecting() {
    tries += 1;
    let why = 'Reconnecting to your computer…';
    if (tries > 3) {
      try { const r = await fetch(conn.server + '/api/ping', { mode: 'cors', cache: 'no-store' }); why = r.ok ? 'Your computer answered but something blocked the request. Update Orrery on your computer.' : why; }
      catch (_) { why = 'Can’t reach your computer right now. Is it awake, with Tailscale on? Retrying…'; }
    }
    banner(`<span class="spin"></span>${why}`);
    clearTimeout(timer);
    timer = setTimeout(() => ready && ready(), Math.min(15000, 2000 * tries));
  }
  document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible' && conn) { tries = 0; ready && ready(); } });
  addEventListener('online', () => { if (conn) { tries = 0; ready && ready(); } });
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
      presence: kind === 'task' ? 'online' : 'idle', working: kind === 'task', tokens_today: [42000, 61000, 87000, 9000, 118000, 14000, 3000][i],
      defaults: [text, 'On standby', 'Thinking it over'],
      status: { kind, text, until: left ? iso(left) : null, left: left ? '50m' : null, next_default: 'On standby', set_at: left ? iso(-70 * 60e3) : null },
      next_routine: name === 'mira' ? { name: 'Morning brief', at: iso(9 * 3600e3) } : null,
    }));
    const find = (n) => A.find((a) => a.name === n);
    // 0.10 demo state
    const HO = [{ id: 'H-104', title: 'Write release notes', sender: 'Atlas', receiver: 'Mira', status: 'open', created: 'today' },
      { id: 'H-103', title: 'Fix the flaky CI test', sender: 'Atlas', receiver: 'Juniper', status: 'open', created: 'today' },
      { id: 'H-102', title: 'File 3 articles', sender: 'Wren', receiver: 'Archive', status: 'done', created: 'yesterday' },
      { id: 'H-101', title: 'Rotate the old webhook', sender: 'Sentinel', receiver: 'Atlas', status: 'declined', created: 'Mon' }];
    const BUD = { on: true, team: 8, agents: { wren: 1.5, juniper: 2 }, warn_at: 80, pause: true };
    const AWAY = { on: false, status: '🌙 Away', set_status: true, schedule: { on: true, start: '23:00', end: '07:00' } };
    let PRE = [{ text: 'Heads down — back soon', minutes: 120 }, { text: '🌙 Off for the night', minutes: 0 }, { text: 'On a break', minutes: 30 }];
    const NXA = { on: true, messages: 60, voice_minutes: 30, axiom_minutes: 0 };
    const MODELS = { agents: Object.fromEntries(A.map((a, i) => [a.name, { model: ['demo/large', 'demo/large', 'demo/coder', 'demo/small', 'demo/fast', 'demo/small', 'demo/small'][i], provider: 'demo-cloud' }])), providers: { 'demo-cloud': ['demo/large', 'demo/coder', 'demo/small', 'demo/fast'], 'local-lab': ['lab/tiny', 'lab/medium'] } };
    const MEM = { atlas: [['MEMORY.md', 'what it has learned', ['Runs the Monday planning thread in #team.', 'Release notes go in docs/releases, newest first.', 'Juniper owns CI; hand flaky tests to Juniper.']], ['USER.md', 'what it knows about you', ['Likes short answers with the decision first.', 'Works late; no pings after 23:00.']]],
      mira: [['MEMORY.md', 'what it has learned', ['Morning brief: weather, calendar, three headlines.', 'Keeps a reading list in Notes/Reading.']]], archive: [['MEMORY.md', 'what it has learned', ['Every note gets a date and a type in its frontmatter.']]] };
    const FACTS = [['project', 'The demo app ships a new version every Friday.', 'release, schedule'], ['team', 'Juniper handles CI and test fixes.', 'ci, owner'], ['general', 'Handoffs live in the Handoffs folder of the vault.', 'handoffs, vault'], ['user_pref', 'Prefers summaries under 100 words.', 'style'], ['project', 'Sentinel checks the logs every 30 minutes.', 'logs, watch'], ['team', 'Wren files articles; Archive sorts them.', 'news, archive']].map(([c, t, g], i) => ({ id: 20 - i, text: t, category: c, tags: g, trust: 0.9 - i * 0.07 }));
    const runsOf = (id) => Array.from({ length: 9 }, (_, i) => { const st = i === 2 ? 'failed' : 'completed', t = now - (i + 1) * 864e5 + 7 * 3600e3, sec = 40 + ((i * 37) % 90);
      return { started: new Date(t).toISOString(), finished: new Date(t + sec * 1000).toISOString(), seconds: sec, status: st, error: st === 'failed' ? 'Timed out waiting for the calendar' : null, delivered: st === 'failed' ? null : 'delivered', tokens: 9000 + i * 610, cost: 0.03 + i * 0.002, output: st === 'failed' ? null : new Date(t).toISOString().slice(0, 16).replace('T', '_').replace(':', '-') + '-00', preview: st === 'failed' ? null : 'Good morning. Clear skies, 3 meetings, and the build is green.' }; });
    const RINGS = [{ id: 'inner', name: 'Core' }, { id: 'middle', name: 'Specialists' }, { id: 'outer', name: 'Watch & guests' }];
    const ORBIT = { inner: ['atlas', 'mira'], middle: ['juniper', 'archive', 'wren'], outer: ['sentinel', 'guest'] };
    const PLATS = [
      { key: 'discord', label: 'Discord', status: 'Custom status and the green/idle dot', verify: true, guide: ['Open the Discord Developer Portal and click <b>New Application</b>. The name you give it is the bot\u2019s name.', 'Go to <b>Bot</b> → <b>Reset Token</b>, then copy the token.', 'Turn on <b>Message Content Intent</b>, then save.', 'Paste the token below and press <b>Check</b>.'],
        fields: [{ name: 'DISCORD_BOT_TOKEN', prompt: 'Discord bot token', secret: true, required: true, url: 'https://discord.com/developers/applications' }, { name: 'DISCORD_ALLOWED_USERS', prompt: 'Allowed users (comma-separated)', required: false }, { name: 'DISCORD_HOME_CHANNEL', prompt: 'Home channel ID', required: false }] },
      { key: 'telegram', label: 'Telegram', status: 'Bot bio', verify: true, guide: ['In Telegram, open <b>@BotFather</b> and send <code>/newbot</code>.', 'Paste the token below and press <b>Check</b>.'], fields: [{ name: 'TELEGRAM_BOT_TOKEN', prompt: 'Telegram bot token', secret: true, required: true }, { name: 'TELEGRAM_ALLOWED_USERS', prompt: 'Allowed users', required: false }] },
      { key: 'slack', label: 'Slack', status: '', verify: false, guide: [], fields: [{ name: 'SLACK_BOT_TOKEN', prompt: 'Slack bot token', secret: true, required: true }, { name: 'SLACK_APP_TOKEN', prompt: 'Slack app token', secret: true, required: true }] },
      ...['WhatsApp', 'BlueBubbles (iMessage)', 'Signal', 'Matrix', 'Email', 'Microsoft Teams', 'Google Chat', 'Mattermost', 'SMS (Twilio)', 'LINE', 'IRC', 'ntfy'].map((l) => ({ key: l.toLowerCase().replace(/[^a-z]+/g, '_'), label: l, status: '', verify: false, guide: [], fields: [{ name: 'DEMO_SETTING', prompt: 'Setting', required: true }] })),
    ];
    const found = () => A.map((a) => { const rid = RINGS.find((r) => ORBIT[r.id].includes(a.name)); const checks = { platform: true, role: !!a.role, soul: a.name !== 'guest', statuses: a.defaults.length > 0, orbit: !!rid, plugin: a.name !== 'wren' };
      return { name: a.name, title: a.title, role: a.role, platforms: a.platforms.map((p) => ({ key: p, label: p[0].toUpperCase() + p.slice(1), configured: true, missing: [], filled: [] })), ring: rid ? rid.id : null, position: rid ? ORBIT[rid.id].indexOf(a.name) : null, defaults: a.defaults, rotate_minutes: a.rotate_minutes, checks, done: Object.values(checks).filter(Boolean).length, total: 6 }; });
    return async (path, body) => {
      if (path === '/api/platforms') return { data: PLATS };
      if (path.startsWith('/api/chat?')) return { data: { agent: 'atlas', messages: [{ role: 'you', text: 'What did the team get done today?', at: now / 1000 - 600 }, { role: 'agent', text: 'Three things: **Juniper** fixed the flaky CI test, **Wren** filed 14 feeds into the vault, and **Mira** drafted tomorrow\u2019s brief. Nothing is waiting on you.', at: now / 1000 - 560, ok: true, seconds: 38, tokens: 5200, cost: 0.012 }] } };
      if (path.startsWith('/api/costs')) return { data: { days: 7, total: { tokens: 2140000, cost: 6.42, prev_tokens: 1900000, prev_cost: 5.1 }, agents: A.map((a, i) => ({ agent: a.name, tokens: a.tokens_today * 6, cost: +(a.tokens_today * 6 * 0.0000031).toFixed(2), sessions: 20 - i, routine_tokens: a.tokens_today * 2 })).sort((x, y) => y.cost - x.cost), routines: [{ agent: 'mira', id: '1', name: 'Morning brief', runs: 7, tokens: 61000, cost: 0.42, avg_tokens: 8700, avg_cost: 0.06 }, { agent: 'archive', id: '2', name: 'Vault sync', runs: 168, tokens: 240000, cost: 0.71, avg_tokens: 1400, avg_cost: 0.004 }] } };
      if (path.startsWith('/api/checkups')) return { data: [{ id: 'plugin-missing', level: 'warn', title: 'The Orrery plugin is missing from wren', detail: 'Without it, live tasks and plan limits don\u2019t show for those agents.', fix: { action: 'install_plugin', label: 'Install it' } }] };
      if (path === '/api/templates') return { data: [{ id: 'researcher', name: 'Researcher', role: 'Researcher', builtin: true, ring: 'middle', defaults: ['📚 Reading up'], soul: '# {title}\n\nYou are {title}, the team\u2019s researcher.' }, { id: 'coder', name: 'Coder', role: 'Coder', builtin: true, ring: 'middle', defaults: ['🛠 Building something'], soul: '# {title}\n\nYou are {title}, the team\u2019s coder.' }] };
      if (path === '/api/setup/agents') return { data: { agents: found(), rings: RINGS, local: true } };
      if (path === '/api/setup/check-name') return find(String(body.name)) ? { error: `There's already an agent called ${body.name}` } : /^[a-z][a-z0-9_-]{0,31}$/.test(String(body.name)) ? { data: { ok: true } } : { error: 'Use a short lowercase name' };
      if (path === '/api/setup/verify') return { data: { ok: true, name: 'Juniper', id: '0', invite: 'https://discord.com/developers/applications' } };
      if (path === '/api/setup/create' || path === '/api/setup/save') return { data: { ok: true, agent: body.agent || body.name, lines: ['Demo: nothing was changed. In the app on your computer this makes the agent for real.'] } };
      if (path === '/api/agents') return { data: A };
      const hourly = Array.from({ length: 24 }, (_, h) => (h <= new Date().getHours() ? Math.round(8000 + 30000 * Math.abs(Math.sin(h / 3))) : 0));
      if (path === '/api/overview') return { data: { version: 'demo', platforms: ['discord', 'telegram'], daemon: true, legacy_live_status: false, routines: 2, handoffs_open: 1,
        handoffs: [{ title: 'Fix the flaky CI test', sender: 'Atlas', receiver: 'Juniper', status: 'open' }, { title: 'File 3 articles', sender: 'Wren', receiver: 'Archive', status: 'done' }],
        alerts: [], gateway: { online: true, detail: '6h 12m' }, tokens_today: A.reduce((n, a) => n + a.tokens_today, 0), hourly, orbit: ORBIT, rings: RINGS } };
      if (path === '/api/usage') return { data: { today: A.reduce((n, a) => n + a.tokens_today, 0), week: 2140000, cost_today: 1.84, hourly,
        daily: Array.from({ length: 7 }, (_, i) => ({ date: new Date(now - (6 - i) * 864e5).toISOString().slice(0, 10), tokens: 220000 + i * 31000 })),
        agents: Object.fromEntries(A.map((a) => [a.name, { today: a.tokens_today, week: a.tokens_today * 6, sessions_today: Math.ceil(a.tokens_today / 9000), cost_today: a.tokens_today * 0.000004, model: 'demo-model' }])) } };
      if (path === '/api/personas') return { data: A.map((a) => ({ name: a.name, title: a.title, role: a.role, model: 'demo-model', platforms: a.platforms, has_soul: true, soul: `# ${a.title}\n\nYou are ${a.title}, the team's ${a.role}.\nKeep replies short and kind.` })) };
      if (path.startsWith('/api/logs')) return { data: { sources: ['gateway'], source: 'gateway', lines: A.map((a, i) => `2026-12-12 09:0${i}:00 INFO gateway.discord: [${a.name}] ${a.status.text}`) } };
      if (path.startsWith('/api/limits')) return { data: { ok: true, provider: 'nous', plan: 'Hermes Plus', windows: [{ label: 'Today', used_percent: 26, resets_at: iso(11 * 3600e3) }, { label: 'This week', used_percent: 66, resets_at: iso(80 * 3600e3) }, { label: 'This month', used_percent: 22, resets_at: iso(655 * 3600e3) }], details: [{ label: 'Top-up credits', value: '$10.00' }] } };
      if (path === '/api/settings') return { data: { version: 'demo', orbit: ORBIT, rings: RINGS, roles: {}, rotate_minutes: 20, presence: { working: 'online', idle: 'idle', idle_after: 25 }, handoffs_dir: '', api_port: 9230, allowed_origins: [], agents: A.map((a) => a.name) } };
      if (path.startsWith('/api/activity')) return { data: A.flatMap((a, i) => [0, 1, 2].map((k) => ({ agent: a.name, title: ['Release notes draft', 'Fix the flaky CI test', 'Plan the week', 'Summarise 14 feeds', 'Vault tidy-up', 'Check the logs', 'Say hi in #lounge'][(i + k) % 7], source: a.platforms[0], model: 'demo-model', at: now / 1000 - (i * 900 + k * 7200), messages: 6 + i * 3, tools: k * 4, tokens: 3000 + i * 1700, live: k === 0 && a.status.kind === 'task' }))).sort((x, y) => y.at - x.at) };
      if (path === '/api/routines') return { data: [{ agent: 'mira', name: 'Morning brief', schedule: '0 7 * * *', enabled: true, next_run: iso(9 * 3600e3), last_status: 'ok', deliver: 'discord', deliver_label: 'Discord · bot chat (mira)', id: '1' }, { agent: 'archive', name: 'Vault sync', schedule: '0 * * * *', enabled: true, next_run: iso(20 * 60e3), last_status: 'ok', deliver: 'local', deliver_label: 'saved locally', id: '2' }] };
      if (path === '/api/handoffs') return { data: HO };
      if (path === '/api/health') return { data: [{ name: 'Demo mode', ok: true, detail: 'Made-up agents. Connect your own Orrery from the menu.' }] };
      if (path === '/api/phone') return { error: 'demo' };
      if (path.startsWith('/api/nexus-usage')) { const D = Array.from({ length: 30 }, (_, i) => { const on = (i * 7) % 5 !== 0; return { date: new Date(now - (29 - i) * 864e5).toISOString().slice(0, 10), messages: on ? 4 + ((i * 13) % 17) : 0, voice_s: on ? (i * 37) % 300 : 0, axiom_s: on ? (i * 53) % 600 : 0, active: on }; });
        const w = D.slice(-7); return { data: { signed_in: true, days: 30, today: { messages: D[29].messages, voice_s: D[29].voice_s, axiom_s: D[29].axiom_s, active: true }, week: { messages: w.reduce((n, d) => n + d.messages, 0), voice_s: w.reduce((n, d) => n + d.voice_s, 0), axiom_s: w.reduce((n, d) => n + d.axiom_s, 0), active_days: w.filter((d) => d.active).length }, daily: D,
          models: [{ name: 'Demo Model Pro', count: 212 }, { name: 'Demo Model Mini', count: 96 }, { name: 'Demo Model Fast', count: 41 }], apps: [{ source: 'desktop', days: 24, last: D[29].date, version: '4.8.5' }, { source: 'phone', days: 9, last: D[28].date, version: '3.0.1' }], totals: { chats: 349, typed: 250, voice: 99, points: 1800, streak: 6, best_streak: 12 }, devices: 1 } }; }
      const spendNow = () => Object.fromEntries(A.map((x) => [x.name, +(x.tokens_today * 0.000012).toFixed(2)]));
      if (path === '/api/budget') { if (body) Object.assign(BUD, body); const sp = spendNow(); return { data: { ...BUD, spend: sp, team_spend: +Object.values(sp).reduce((n, v) => n + v, 0).toFixed(2), paused: { wren: ['demo-1'] }, day: new Date().toISOString().slice(0, 10) } }; }
      if (path === '/api/budget/resume') return { data: { resumed: 1, ...BUD, spend: spendNow(), team_spend: 4.2, paused: {} } };
      if (path === '/api/away') { if (body) { if ('on' in body) AWAY.on = !!body.on; if (body.schedule) Object.assign(AWAY.schedule, body.schedule); if ('status' in body) AWAY.status = body.status; if ('set_status' in body) AWAY.set_status = body.set_status; } return { data: { ...AWAY, paused: AWAY.on ? { mira: ['m1'], wren: ['w1', 'w2'] } : {}, count: AWAY.on ? 3 : 0 } }; }
      if (path === '/api/nexus-alerts') { if (body) Object.assign(NXA, body); return { data: NXA }; }
      if (path === '/api/phone-push') { if (body && body.test) return { error: 'Demo: nothing is sent' }; return { data: { on: true, quiet: true, ready: true, key: 'demo', phones: [{ device: 'iPhone', added: now / 1000 - 86400 * 3, service: 'web.push.apple.com' }] } }; }
      if (path.startsWith('/api/routine/history')) { const R = runsOf(); return { data: { runs: R, summary: { runs: R.length, ok: R.length - 1, failed: 1, avg_seconds: Math.round(R.reduce((n, r) => n + r.seconds, 0) / R.length), cost: +R.reduce((n, r) => n + r.cost, 0).toFixed(2) } } }; }
      if (path.startsWith('/api/routine/output')) return { data: { text: 'Good morning.\n\n**Weather:** clear, 3°C, light wind.\n**Calendar:** standup 9:30, design review 13:00, 1:1 at 16:00.\n**Headlines:** the demo team shipped 0.10; CI is green; two handoffs are open.' } };
      if (path === '/api/memory') return { data: { agents: A.map((x) => ({ name: x.name, title: x.title, files: (MEM[x.name] || []).map(([n]) => ({ name: n, bytes: 400, updated: now / 1000 - 7200 })) })) } };
      if (path.startsWith('/api/memory?agent=')) { const n = decodeURIComponent(path.split('=')[1]), x = find(n) || {}; return { data: { name: n, title: x.title, files: (MEM[n] || []).map(([f, w, e]) => ({ name: f, what: w, entries: e, text: e.join('\n§\n'), updated: now / 1000 - 7200 })) } }; }
      if (path.startsWith('/api/memory/facts')) { const q = decodeURIComponent((path.split('q=')[1] || '')).toLowerCase(); const F = FACTS.filter((f) => !q || f.text.toLowerCase().includes(q) || f.tags.includes(q)); return { data: { db: true, facts: F, total: FACTS.length, categories: ['general', 'project', 'team', 'user_pref'] } }; }
      if (path.startsWith('/api/models')) { if (body && body.model) { const was = { ...MODELS.agents[body.agent] }; MODELS.agents[body.agent] = { model: body.model, provider: body.provider }; return { data: { agent: body.agent, before: was, now: MODELS.agents[body.agent], note: 'Demo: nothing changed on a real agent.' } }; } return { data: MODELS }; }
      if (path === '/api/handoffs/move') { const h = HO.find((x) => x.id === body.id); if (h) h.status = body.status; return { data: { id: body.id, status: body.status } }; }
      if (path === '/api/ring-presets') { if (body) PRE = body.presets; return { data: { presets: PRE, rings: RINGS, orbit: ORBIT } }; }
      if (path === '/api/status/ring') { const who = ORBIT[body.ring] || []; who.forEach((n) => { const x = find(n); if (body.text) { Object.assign(x.status, { kind: 'custom', text: body.text, left: body.minutes ? body.minutes + 'm' : null }); x.live.text = body.text; } else { Object.assign(x.status, { kind: 'default', text: x.defaults[0], left: null }); x.live.text = x.defaults[0]; } }); return { data: { ring: body.ring, agents: who, text: body.text || null } }; }
      if (path.startsWith('/api/events')) return { data: { events: [], cursor: 0 } };
      const SC = { atlas: [96, ['all good']], mira: [88, ['1 of 9 routine runs failed this week']], juniper: [74, ['3 errors in Hermes\' log today', 'close to today\'s budget']], archive: [100, ['all good']], wren: [61, ['over today\'s budget (routines paused)', '2 of 6 routine runs failed this week']], sentinel: [92, ['all good']], guest: [83, ['hasn\'t done anything for 3+ days']] };
      if (path.startsWith('/api/health-scores')) return { data: Object.fromEntries(Object.entries(SC).map(([n, [s, why]]) => [n, { score: s, grade: s >= 85 ? 'good' : s >= 60 ? 'fair' : 'poor', why, runs_ok: 8, runs_failed: s < 90 ? 1 : 0, errors_today: n === 'juniper' ? 3 : 0 }])) };
      if (path === '/api/ask') return { data: { agent: 'atlas', items: [{ q: 'Why did Mira\'s brief fail on Monday?', a: '**The calendar timed out.** Mira\'s Morning brief waited for the calendar for 60s, then stopped.\n- It worked every other day this week.\n- Nothing changed in its routine.\n- If it happens again, check Health → Mira.', ok: true, agent: 'atlas', seconds: 14, tokens: 9100 }] } };
      if (path === '/api/chains') return { data: { chains: [{ id: 'c1', after: { agent: 'sentinel', job: 's1' }, then: { agent: 'wren', job: 'w1' }, when: 'ok', when_label: 'if it worked', after_name: 'Log sweep', then_name: 'Morning headlines', last: { result: 'started', at: now / 1000 - 5 * 3600 } }], log: [] } };
      if (path === '/api/memory/conflicts') return { data: [{ a: FACTS[0], b: { id: 9, text: 'The demo app ships a new version every Tuesday.', category: 'project' }, similar: 0.8, differs: ['Friday', 'Tuesday'] }] };
      if (path === '/api/memory/flags') return { data: { 17: { kind: 'outdated', to: 'archive', at: now / 1000 } } };
      if (path.startsWith('/api/inbox')) return { data: [{ agent: 'atlas', title: 'Atlas', where: 'Demo Hub / #team', platform: 'discord', chat_id: '1', thread_id: '', message: 'Can someone check why the build is slow today?', at: now / 1000 - 900, answered: false, reply: null },
        { agent: 'guest', title: 'Guest', where: 'Demo Hub / #lounge', platform: 'discord', chat_id: '2', thread_id: '', message: 'hi! what does this server do?', at: now / 1000 - 4000, answered: true, reply: 'Welcome! We build little apps and test AI agents together.' }] };
      if (path === '/api/snapshots') return { data: [{ name: 'demo-1.zip', at: now / 1000 - 3600, note: 'daily', auto: true, agents: A.map((a) => a.name), files: 64 }, { name: 'demo-2.zip', at: now / 1000 - 86400 * 2, note: 'before new routines', auto: false, agents: A.map((a) => a.name), files: 61 }] };
      if (path === '/api/display/settings') return { data: { shared: false, key: null, title: 'Demo Co.', show_costs: true } };
      if (path === '/api/display') return { data: { title: 'Demo Co.', agents: A.map((a) => ({ name: a.name, title: a.title, working: a.status.kind === 'task', status: a.status.text, presence: a.presence, health: SC[a.name][0], health_grade: SC[a.name][0] >= 85 ? 'good' : SC[a.name][0] >= 60 ? 'fair' : 'poor' })),
        tokens_today: A.reduce((n, a) => n + a.tokens_today, 0), cost_today: 1.84, routines: { failed: 0 }, gateway: true, handoffs_open: 2, health: { issues: 0 },
        upcoming: [{ agent: 'mira', name: 'Morning brief', at: now / 1000 + 9 * 3600 }, { agent: 'archive', name: 'Vault sync', at: now / 1000 + 1800 }], recent: [{ agent: 'sentinel', name: 'Log sweep', at: now / 1000 - 1200, ok: true }, { agent: 'wren', name: 'Morning headlines', at: now / 1000 - 5 * 3600, ok: true }],
        activity: [{ agent: 'atlas', title: 'Reviewing pull requests', at: now / 1000 - 60, live: true }, { agent: 'wren', title: 'Summarise 14 feeds', at: now / 1000 - 3000 }] } };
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
