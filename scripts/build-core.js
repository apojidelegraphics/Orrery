// Builds the Orrery core (the same engine as the `orrery` terminal app) into bin/ so the desktop app can ship it.
// Needs Python 3.10+ with: pip install ".[discord]" pyinstaller
const { spawnSync } = require('child_process');
const fs = require('fs');
const path = require('path');
const root = path.join(__dirname, '..');
const win = process.platform === 'win32';
const py = process.env.PYTHON || (win ? 'python' : 'python3');
const sep = ':'; // PyInstaller 6 accepts ':' on every platform
const args = ['-m', 'PyInstaller', '--onefile', '--noconfirm', '--name', 'orrery',
  '--collect-all', 'textual', '--collect-submodules', 'discord', '--collect-data', 'certifi', '--hidden-import', 'certifi', '--collect-submodules', 'cryptography',
  '--add-data', `${path.join(root, 'src', 'orrery', 'agent_plugin')}${sep}orrery/agent_plugin`,
  '--paths', path.join(root, 'src'), '--distpath', path.join(root, 'bin'),
  '--workpath', path.join(root, 'build', 'pyi'), '--specpath', path.join(root, 'build'),
  path.join(root, 'packaging', 'orrery_entry.py')];
console.log('▸ Building the Orrery core with PyInstaller…');
const r = spawnSync(py, args, { cwd: root, stdio: 'inherit' });
if (r.status !== 0) { console.error('✗ Core build failed. Install: pip install ".[discord]" pyinstaller'); process.exit(1); }
const out = path.join(root, 'bin', win ? 'orrery.exe' : 'orrery');
if (!fs.existsSync(out)) { console.error('✗ Built, but bin/orrery is missing'); process.exit(1); }
console.log(`✓ ${out}`);
