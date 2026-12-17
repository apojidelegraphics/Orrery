// Orrery desktop app. Starts the Orrery core (a small local API) and shows your agents.
// The core is the same one behind the `orrery` terminal app, so both always agree.
const { app, BrowserWindow, ipcMain, shell, nativeTheme, Tray, Menu, Notification, nativeImage } = require('electron');
const { spawn, spawnSync } = require('child_process');
const fs = require('fs');
const net = require('net');
const os = require('os');
const path = require('path');

let win = null;
let core = null;           // { proc, port, token, how }
let coreError = null;
const logDir = path.join(app.getPath('logs'));
const logFile = path.join(logDir, 'main.log');

function log(...a) {
  try { fs.mkdirSync(logDir, { recursive: true }); fs.appendFileSync(logFile, `${new Date().toISOString()} ${a.join(' ')}\n`); } catch (_) {}
}

function hermesRoot() {
  if (process.env.ORRERY_HERMES_HOME) return process.env.ORRERY_HERMES_HOME;
  if (process.env.HERMES_ROOT) return process.env.HERMES_ROOT;
  return path.join(os.homedir(), '.hermes');
}
function orreryHome() { return process.env.ORRERY_HOME || path.join(hermesRoot(), 'orrery'); }

function freePort() {
  return new Promise((resolve, reject) => {
    const s = net.createServer();
    s.unref();
    s.on('error', reject);
    s.listen(0, '127.0.0.1', () => { const p = s.address().port; s.close(() => resolve(p)); });
  });
}

function which(cmd) {
  const r = spawnSync(process.platform === 'win32' ? 'where' : 'which', [cmd], { encoding: 'utf8' });
  return r.status === 0 ? r.stdout.split(/\r?\n/)[0].trim() : null;
}

// Where to find the core, best first.
function findCore(port) {
  const exe = process.platform === 'win32' ? 'orrery.exe' : 'orrery';
  const serveArgs = ['serve', '--port', String(port)];
  const candidates = [];
  if (process.env.ORRERY_CORE) candidates.push({ how: 'ORRERY_CORE', cmd: process.env.ORRERY_CORE, args: serveArgs });
  // 1) packaged app: bundled core next to the app
  if (app.isPackaged) candidates.push({ how: 'bundled', cmd: path.join(process.resourcesPath, 'bin', exe), args: serveArgs });
  // 2) running from the repo (npm start): use the Python source, so code changes show up immediately
  const src = path.join(__dirname, 'src');
  if (!app.isPackaged && fs.existsSync(path.join(src, 'orrery', 'api.py'))) {
    const py = process.platform === 'win32' ? (which('py') || which('python')) : (which('python3') || '/usr/bin/python3');
    if (py && fs.existsSync(py)) {
      candidates.push({ how: 'source', cmd: py, args: ['-c', `import sys; sys.path.insert(0, r"${src}"); from orrery.api import serve; serve("127.0.0.1", ${port})`] });
    }
  }
  // 3) an installed `orrery` command (GUI apps don't get your shell PATH, so look in the usual places too)
  const home = os.homedir();
  for (const p of [which(exe), path.join(home, '.local', 'bin', exe), '/opt/homebrew/bin/orrery', '/usr/local/bin/orrery',
    path.join(home, '.orrery-venv', process.platform === 'win32' ? 'Scripts' : 'bin', exe)]) {
    if (p) candidates.push({ how: 'installed', cmd: p, args: serveArgs });
  }
  return candidates.find((c) => c.cmd && fs.existsSync(c.cmd)) || null;
}

async function startCore() {
  const port = await freePort();
  const c = findCore(port);
  if (!c) {
    coreError = 'core-missing';
    log('core not found');
    return;
  }
  log('starting core:', c.how, c.cmd);
  const home = os.homedir(), sep = process.platform === 'win32' ? ';' : ':';
  const extra = [path.join(home, '.local', 'bin'), '/opt/homebrew/bin', '/usr/local/bin'].join(sep);
  const env = { ...process.env, PYTHONIOENCODING: 'utf-8', HERMES_ROOT: hermesRoot(), PATH: `${process.env.PATH || ''}${sep}${extra}` };
  const proc = spawn(c.cmd, c.args, { env, windowsHide: true });
  proc.stdout.on('data', (d) => log('core:', String(d).trim()));
  proc.stderr.on('data', (d) => log('core!', String(d).trim()));
  proc.on('exit', (code) => { log('core exited', code); if (core && core.proc === proc) { core = null; coreError = coreError || 'core-exited'; } });
  // wait for it to answer
  const tokenPath = path.join(orreryHome(), 'token');
  for (let i = 0; i < 60; i++) {
    await new Promise((r) => setTimeout(r, 250));
    if (proc.exitCode !== null) { coreError = 'core-exited'; return; }
    try {
      const token = fs.readFileSync(tokenPath, 'utf8').trim();
      const r = await fetch(`http://127.0.0.1:${port}/api/version`, { headers: { Authorization: `Bearer ${token}` } });
      if (r.ok) { core = { proc, port, token, how: c.how }; coreError = null; log('core ready on', port); return; }
    } catch (_) { /* not up yet */ }
  }
  coreError = 'core-timeout';
}

async function api(p, body, retried) {
  if (!core) return { error: coreError || 'starting' };
  try {
    const r = await fetch(`http://127.0.0.1:${core.port}${p}`, {
      method: body ? 'POST' : 'GET',
      headers: { Authorization: `Bearer ${core.token}`, 'Content-Type': 'application/json' },
      body: body ? JSON.stringify(body) : undefined,
    });
    if (r.status === 401 && !retried) {             // the key was changed (e.g. "sign out all phones"): read it again
      try { core.token = fs.readFileSync(path.join(orreryHome(), 'token'), 'utf8').trim(); } catch (_) {}
      return api(p, body, true);
    }
    const data = await r.json();
    return r.ok ? { data } : { error: data.error || `HTTP ${r.status}` };
  } catch (e) {
    return { error: 'unreachable' };
  }
}

ipcMain.handle('orrery:api', (_e, p, body) => api(p, body));
ipcMain.handle('orrery:info', () => ({ core: core ? core.how : null, error: coreError, version: app.getVersion(),
  platform: process.platform, hermes: hermesRoot(), log: logFile }));
ipcMain.handle('orrery:retry', async () => { if (!core) await startCore(); return { core: core ? core.how : null, error: coreError }; });
const FDA = 'x-apple.systempreferences:com.apple.preference.security?Privacy_AllFiles';
ipcMain.handle('orrery:open', (_e, url) => { if (/^https:\/\//.test(url) || url === FDA) shell.openExternal(url); });
ipcMain.handle('orrery:notify', (_e, title, body) => { notify({ title: String(title || 'Orrery'), body: String(body || ''), view: 'settings' }); return true; });

// ---------------------------------------------------------------- notifications
// The core works out what's new (routine finished or failed, gateway down/up, a handoff for you, a new
// check-up problem); the app just shows it. Asked every 30 s while Orrery runs, window open or not.
function notify(ev) {
  if (!Notification.isSupported()) return;
  const n = new Notification({ title: ev.title, body: ev.body || '', silent: false });
  n.on('click', () => { showWindow(); if (win && ev.view) win.webContents.send('orrery:goto', ev.view); });
  n.show();
}
// 0.10: a cursor into Orrery's event log, so budget, Away and Nexus alerts (made by the service, not by
// this poll) show up too, and nothing is announced twice.
let evCursor = null;
async function pollEvents() {
  const r = await api('/api/events?since=' + (evCursor === null ? -1 : evCursor));
  if (!r.data) return;
  if (Array.isArray(r.data)) { for (const ev of r.data.slice(0, 5)) notify(ev); return; }   // an older core
  if (evCursor !== null) for (const ev of (r.data.events || []).slice(-5)) notify(ev);
  evCursor = r.data.cursor;
}

// ---------------------------------------------------------------- menu bar
let tray = null, keepInMenuBar = true, quitting = false;
const PRESETS = [['🎧 Focus mode', '1h'], ['🛠 Building', '2h'], ['🌙 Away for now', 'tonight']];
function showWindow() { if (!win || win.isDestroyed()) createWindow(); else { win.show(); win.focus(); } if (app.dock) app.dock.show(); }
function trayIcon() {
  if (process.platform === 'darwin') { const i = nativeImage.createFromPath(path.join(__dirname, 'assets', 'trayTemplate.png')); i.setTemplateImage(true); return i; }
  return nativeImage.createFromPath(path.join(__dirname, 'assets', 'tray-color.png')).resize({ width: 18, height: 18 });
}
async function refreshTray() {
  const prefs = await api('/api/notifications');
  keepInMenuBar = !(prefs.data && prefs.data.menubar === false);
  if (!keepInMenuBar) { if (tray) { tray.destroy(); tray = null; } return; }
  if (!tray) { tray = new Tray(trayIcon()); tray.setToolTip('Orrery'); tray.on('click', () => { if (process.platform !== 'darwin') showWindow(); }); }
  const r = await api('/api/agents'), A = r.data || [];
  const working = A.filter((a) => a.status && a.status.kind === 'task');
  if (process.platform === 'darwin') tray.setTitle(working.length ? ` ${working.length}` : '');
  const set = async (a, text, dur) => { await api('/api/status', { agent: a.name, text, for: dur }); refreshTray(); if (win) win.webContents.send('orrery:refresh'); };
  const clear = async (a) => { await api('/api/clear', { agent: a.name }); refreshTray(); if (win) win.webContents.send('orrery:refresh'); };
  const dot = (a) => (a.status.kind === 'task' ? '● ' : a.status.kind === 'custom' ? '◐ ' : '○ ');
  const aw = (await api('/api/away')).data;
  const awayItem = aw ? { label: aw.on ? `Away mode is on (${aw.count} paused) — turn off` : 'Away mode: pause every routine', type: 'checkbox', checked: !!aw.on,
    click: async () => { await api('/api/away', { on: !aw.on }); refreshTray(); if (win) win.webContents.send('orrery:refresh'); pollEvents(); } } : { label: 'Away mode', enabled: false };
  const items = [
    { label: r.error ? 'Orrery core isn’t running' : working.length ? `${working.length} working · ${A.length} agents` : `${A.length} agents · all quiet`, enabled: false },
    { type: 'separator' },
    ...A.map((a) => ({ label: `${dot(a)}${a.title}  —  ${(a.status.text || 'nothing set').slice(0, 42)}`, submenu: [
      { label: a.status.kind === 'task' ? `Working: ${a.status.text}` : a.status.kind === 'custom' ? `Custom${a.status.left ? ' · ' + a.status.left + ' left' : ''}` : 'Default status', enabled: false },
      { type: 'separator' },
      ...PRESETS.map(([t, d]) => ({ label: `${t} (${d === 'tonight' ? 'until tonight' : d})`, click: () => set(a, t, d) })),
      { label: 'Clear custom status', enabled: a.status.kind === 'custom', click: () => clear(a) },
      { type: 'separator' },
      { label: 'Chat…', click: () => { showWindow(); win.webContents.send('orrery:goto', 'chat:' + a.name); } },
      { label: 'Open in Orrery', click: () => { showWindow(); win.webContents.send('orrery:goto', 'agent:' + a.name); } },
    ] })),
    { type: 'separator' },
    { label: 'Everyone', submenu: [
      ...PRESETS.map(([t, d]) => ({ label: `${t} (${d === 'tonight' ? 'until tonight' : d})`, click: async () => { for (const a of A) await api('/api/status', { agent: a.name, text: t, for: d }); refreshTray(); } })),
      { label: 'Clear every custom status', click: async () => { for (const a of A) await api('/api/clear', { agent: a.name }); refreshTray(); } },
    ] },
    awayItem,
    { label: 'Restart the Hermes gateway', click: async () => { const g = await api('/api/gateway/restart', {}); notify({ title: 'Hermes gateway', body: g.data ? (g.data.message || 'Restarted') : (g.error || 'Didn’t restart'), view: 'health' }); } },
    { type: 'separator' },
    { label: 'Open Orrery', accelerator: 'CommandOrControl+O', click: showWindow },
    { label: 'Quit Orrery', accelerator: 'CommandOrControl+Q', click: () => { quitting = true; app.quit(); } },
  ];
  tray.setContextMenu(Menu.buildFromTemplate(items));
}

function createWindow() {
  nativeTheme.themeSource = 'dark';
  win = new BrowserWindow({
    width: 1440, height: 900, minWidth: 1100, minHeight: 700,
    backgroundColor: '#070a11', title: 'Orrery', show: false,
    titleBarStyle: process.platform === 'darwin' ? 'hiddenInset' : 'default',
    icon: path.join(__dirname, 'assets', 'icon.png'),
    webPreferences: { preload: path.join(__dirname, 'preload.js'), contextIsolation: true, nodeIntegration: false, sandbox: true },
  });
  win.removeMenu?.();
  win.loadFile(path.join(__dirname, 'renderer', 'index.html'));
  win.once('ready-to-show', () => win.show());
  win.webContents.setWindowOpenHandler(({ url }) => { if (/^https:\/\//.test(url)) shell.openExternal(url); return { action: 'deny' }; });
  // With the menu bar on, closing the window keeps Orrery running there (statuses, notifications).
  win.on('close', (e) => { if (keepInMenuBar && tray && !quitting) { e.preventDefault(); win.hide(); if (app.dock) app.dock.hide(); } });
}

app.whenReady().then(async () => {
  app.setAboutPanelOptions({ applicationName: 'Orrery', applicationVersion: app.getVersion(), version: '',
    copyright: '© 2026 Apoji Group', credits: 'An Apoji Instruments project. Made by Apoji Delegraphics. Designed by Apoji Studios.' });
  if (process.platform === 'win32') app.setAppUserModelId('com.apoji.orrery');
  createWindow();
  await startCore();
  if (win) win.webContents.send('orrery:ready');
  await api('/api/events');                       // first call only remembers what's there
  await pollEvents();                             // sets the cursor
  refreshTray(); setInterval(refreshTray, 20e3);
  setInterval(pollEvents, 30e3);
});
app.on('before-quit', () => { quitting = true; });
app.on('window-all-closed', () => { if (!(keepInMenuBar && tray)) app.quit(); });
app.on('before-quit', () => { if (core && core.proc) core.proc.kill(); });
app.on('activate', () => showWindow());
