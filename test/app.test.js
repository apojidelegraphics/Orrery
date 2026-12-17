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
  for (const f of ['main.js', 'preload.js', 'renderer/index.html', 'renderer/app.js', 'renderer/setup.js', 'renderer/more.js', 'renderer/app.css', 'assets/trayTemplate.png', 'assets/trayTemplate@2x.png', 'assets/tray-color.png', 'renderer/shared.js', 'renderer/planets.js', 'renderer/web-bridge.js', 'renderer/fonts.css', 'renderer/fonts/inter-latin-400-normal.woff2', 'assets/icon.png']) {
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
  for (const f of ['index.html', 'app.js', 'setup.js', 'more.js', 'app.css', 'planets.js', 'shared.js', 'web-bridge.js', 'manifest.webmanifest']) {
    if (!fs.existsSync(path.join(root, 'docs/app', f))) throw new Error('docs/app/' + f + ' missing (run npm run web)');
  }
  for (const f of ['app.js', 'setup.js', 'more.js', 'app.css', 'planets.js', 'shared.js', 'web-bridge.js']) {
    if (fs.readFileSync(path.join(root, 'docs/app', f), 'utf8') !== fs.readFileSync(path.join(root, 'renderer', f), 'utf8')) throw new Error('docs/app/' + f + ' is out of date (run npm run web)');
  }
  const html = fs.readFileSync(path.join(root, 'docs/app/index.html'), 'utf8');
  if (!html.includes('web-bridge.js') || /<script>(?!<)/.test(html)) throw new Error('web index');
});
t('renderer scripts parse', () => {
  for (const f of ['renderer/app.js', 'renderer/setup.js', 'renderer/more.js', 'renderer/shared.js', 'renderer/planets.js', 'renderer/web-bridge.js', 'main.js', 'preload.js', 'scripts/build-web.js']) new Function(fs.readFileSync(path.join(root, f), 'utf8').replace(/^#!.*\n/, ''));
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
t('custom rings: any number, names, order around the ring', () => {
  const R = [{ id: 'a' }, { id: 'b' }, { id: 'c' }, { id: 'd' }, { id: 'e' }];
  assert.equal(S.ringFor(0, 5, { d: ['x'] }, 'x', R), 3);
  assert.equal(S.ringFor(4, 5, {}, 'y', R), 4);
  assert.equal(S.ringFor(0, 1, {}, 'y', [{ id: 'only' }]), 0);
  assert.deepEqual(S.ringOrder(['m', 'k', 'z'], ['z', 'm']), ['z', 'm', 'k']);
  assert.equal(S.ringRadius(0, 5), 0.36); assert.ok(Math.abs(S.ringRadius(4, 5) - 0.97) < 1e-9);
  assert.ok(S.ringSpeed(0, 4) > S.ringSpeed(3, 4));
  assert.equal(S.ease(0), 0); assert.equal(S.ease(1), 1); assert.ok(S.ease(.5) > .4 && S.ease(.5) < .6);
});
t('branding: Apoji Instruments project, made by Apoji Delegraphics, Apoji Group copyright', () => {
  assert.ok(/Apoji Instruments/.test(S.BRAND_LINE) && /Apoji Delegraphics/.test(S.BRAND_LINE) && /© 2026 Apoji Group/.test(S.BRAND_LINE));
  const pkg = require(path.join(root, 'package.json'));
  assert.ok(/Apoji Group/.test(pkg.build.copyright));
  assert.ok(/Apoji Group/.test(fs.readFileSync(path.join(root, 'LICENSE'), 'utf8')));
});
t('the setup screen never keeps tokens after saving, and the phone can\'t add agents', () => {
  const js = fs.readFileSync(path.join(root, 'renderer/setup.js'), 'utf8');
  assert.ok(/wz\.values = \{\};\s+\/\/ forget the tokens/.test(js));
  assert.ok(/autocomplete="off"/.test(js));
  const api = fs.readFileSync(path.join(root, 'src/orrery/api.py'), 'utf8');
  assert.ok(/Tailscale-User-Login/.test(api) && /403/.test(api));
});
t('0.7.1: Agents and Personas are one page, Apoji Studios credited, small windows keep the sidebar reachable', () => {
  const html = fs.readFileSync(path.join(root, 'renderer/index.html'), 'utf8');
  assert.ok(!/data-view="personas"/.test(html) && !/id="view-personas"/.test(html) && /data-view="agents"/.test(html));
  assert.ok(/Designed by Apoji Studios/.test(S.BRAND_LINE));
  const js = fs.readFileSync(path.join(root, 'renderer/app.js'), 'utf8');
  assert.ok(/function isSmall\(\)/.test(js) && /#side-foot/.test(js));
});
t('0.8: menu bar, notifications and chat are wired up', () => {
  const main = fs.readFileSync(path.join(root, 'main.js'), 'utf8');
  assert.ok(/new Tray\(/.test(main) && /setTemplateImage\(true\)/.test(main) && /\/api\/events/.test(main));
  const pkg = require(path.join(root, 'package.json'));
  assert.ok(pkg.build.files.includes('assets/trayTemplate.png') && pkg.build.files.includes('assets/tray-color.png'));
  const html = fs.readFileSync(path.join(root, 'renderer/index.html'), 'utf8');
  assert.ok(/data-view="chat"/.test(html) && /id="checkups"/.test(html) && /id="rt-new"/.test(html) && /more\.js/.test(html));
});
t('0.10: budget, away, history, memory, models, board, ring presets and alerts are wired up', () => {
  const html = fs.readFileSync(path.join(root, 'renderer/index.html'), 'utf8');
  for (const id of ['away-chip', 'budget', 'nexus-alerts', 'ring-presets', 'settings-more', 'memory']) assert.ok(html.includes(`id="${id}"`), id);
  assert.ok(/data-view="memory"/.test(html) && /extra\.js/.test(html));
  const x = fs.readFileSync(path.join(root, 'renderer/extra.js'), 'utf8');
  for (const api of ['/api/budget', '/api/away', '/api/routine/history', '/api/memory', '/api/models', '/api/handoffs/move', '/api/status/ring', '/api/nexus-alerts', '/api/phone-push']) assert.ok(x.includes(api), api);
  assert.ok(/draggable="true"/.test(x) && /data-hmove/.test(x), 'handoffs move by drag and by a menu (touch)');
  const main = fs.readFileSync(path.join(root, 'main.js'), 'utf8');
  assert.ok(/api\/events\?since=/.test(main) && /Away mode/.test(main));
  const web = fs.readFileSync(path.join(root, 'scripts/build-web.js'), 'utf8');
  assert.ok(web.includes("'extra.js'"));
});
t('escaping', () => assert.equal(S.esc('<b>"x"</b>'), '&lt;b&gt;&quot;x&quot;&lt;/b&gt;'));
console.log(`\n${n} app checks passed`);
