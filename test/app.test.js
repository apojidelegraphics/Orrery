// Desktop app checks that run without opening a window (CI runs these on macOS, Windows and Linux).
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const root = path.join(__dirname, '..');
const S = require(path.join(root, 'renderer', 'shared.js'));
let n = 0; const t = (name, fn) => { fn(); n++; console.log('✓', name); };

t('package.json builds for mac, windows and linux', () => {
  const pkg = require(path.join(root, 'package.json'));
  assert.equal(pkg.main, 'main.js');
  for (const k of ['mac', 'win', 'linux']) assert.ok(pkg.build[k], `build.${k} missing`);
  assert.equal(pkg.build.mac.identity, null, 'mac builds are ad-hoc signed');
  assert.ok(pkg.build.extraResources.some((r) => r.from === 'bin/'), 'core binary is bundled');
});
t('app files exist and have no inline scripts', () => {
  for (const f of ['main.js', 'preload.js', 'renderer/index.html', 'renderer/app.js', 'renderer/app.css', 'renderer/shared.js', 'renderer/planets.js', 'renderer/web-bridge.js', 'renderer/fonts.css', 'renderer/fonts/inter-latin-400-normal.woff2', 'assets/icon.png']) {
    assert.ok(fs.existsSync(path.join(root, f)), `${f} missing`);
  }
  const html = fs.readFileSync(path.join(root, 'renderer/index.html'), 'utf8');
  assert.ok(!/<script>(?!<\/script>)/.test(html.replace(/<script src=[^>]+><\/script>/g, '')), 'inline <script> blocked by CSP');
  assert.ok(html.includes("script-src 'self'"));
  assert.ok(!/googleapis|gstatic/.test(html), 'fonts are bundled, no network needed');
});
t('planets: every agent gets a stable look', () => {
  const P = require(path.join(root, 'renderer', 'planets.js'));
  if (P.hash('atlas') !== P.hash('atlas') || P.hash('atlas') === P.hash('mira')) throw new Error('hash');
  if (P.TYPES.length < 4) throw new Error('types');
});
t('phone/web app is built from the same screens', () => {
  for (const f of ['index.html', 'app.js', 'app.css', 'planets.js', 'shared.js', 'web-bridge.js', 'manifest.webmanifest']) {
    if (!fs.existsSync(path.join(root, 'docs/app', f))) throw new Error('docs/app/' + f + ' missing (run npm run web)');
  }
  for (const f of ['app.js', 'app.css', 'planets.js', 'shared.js', 'web-bridge.js']) {
    if (fs.readFileSync(path.join(root, 'docs/app', f), 'utf8') !== fs.readFileSync(path.join(root, 'renderer', f), 'utf8')) throw new Error('docs/app/' + f + ' is out of date (run npm run web)');
  }
  const html = fs.readFileSync(path.join(root, 'docs/app/index.html'), 'utf8');
  if (!html.includes('web-bridge.js') || /<script>(?!<)/.test(html)) throw new Error('web index');
});
t('renderer scripts parse', () => {
  for (const f of ['renderer/app.js', 'renderer/shared.js', 'renderer/planets.js', 'renderer/web-bridge.js', 'main.js', 'preload.js', 'scripts/build-web.js']) new Function(fs.readFileSync(path.join(root, f), 'utf8').replace(/^#!.*\n/, ''));
});
t('time left labels', () => {
  const now = Date.parse('2026-12-11T16:00:00');
  assert.equal(S.leftLabel('2026-12-11T17:48:00', now), '1h 48m');
  assert.equal(S.leftLabel('2026-12-11T16:20:00', now), '20m');
  assert.equal(S.leftLabel('2026-12-11T15:00:00', now), 'expired');
  assert.equal(S.leftLabel(null, now), 'no end');
});
t('rings: config wins, then order', () => {
  assert.equal(S.ringFor(0, 7, {}, 'a'), 0);
  assert.equal(S.ringFor(3, 7, {}, 'a'), 1);
  assert.equal(S.ringFor(6, 7, {}, 'a'), 2);
  assert.equal(S.ringFor(6, 7, { inner: ['boss'] }, 'boss'), 0);
});
t('escaping', () => assert.equal(S.esc('<b>"x"</b>'), '&lt;b&gt;&quot;x&quot;&lt;/b&gt;'));
console.log(`\n${n} app checks passed`);
