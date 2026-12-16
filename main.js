// Orrery desktop app. Starts the Orrery core (a small local API) and shows your agents.
// The core is the same one behind the `orrery` terminal app, so both always agree.
const { app, BrowserWindow, ipcMain, shell, nativeTheme } = require('electron');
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
ipcMain.handle('orrery:open', (_e, url) => { if (/^https:\/\//.test(url)) shell.openExternal(url); });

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
}

app.whenReady().then(async () => {
  app.setAboutPanelOptions({ applicationName: 'Orrery', applicationVersion: app.getVersion(), version: '',
    copyright: '© 2026 Apoji Group', credits: 'An Apoji Instruments project. Made by Apoji Delegraphics. Designed by Apoji Studios.' });
  createWindow();
  await startCore();
  if (win) win.webContents.send('orrery:ready');
});
app.on('window-all-closed', () => app.quit());
app.on('before-quit', () => { if (core && core.proc) core.proc.kill(); });
app.on('activate', () => { if (BrowserWindow.getAllWindows().length === 0) createWindow(); });
