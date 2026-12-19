// Builds the phone/web version of the app into docs/app/ (served by GitHub Pages).
// Same screens as the desktop app; web-bridge.js stands in for the desktop bridge.
const fs = require('fs');
const path = require('path');
const root = path.join(__dirname, '..');
const src = path.join(root, 'renderer');
const out = path.join(root, 'docs', 'app');

fs.rmSync(out, { recursive: true, force: true });
fs.mkdirSync(path.join(out, 'fonts'), { recursive: true });
fs.mkdirSync(path.join(out, 'vendor'), { recursive: true });
for (const f of fs.readdirSync(path.join(src, 'vendor'))) fs.copyFileSync(path.join(src, 'vendor', f), path.join(out, 'vendor', f));
for (const f of ['app.js', 'setup.js', 'more.js', 'extra.js', 'v11.js', 'v110.js', 'v111.js', 'v112.js', 'display.js', 'sw.js', 'app.css', 'shared.js', 'planets.js', 'fonts.css', 'web-bridge.js']) fs.copyFileSync(path.join(src, f), path.join(out, f));
for (const f of fs.readdirSync(path.join(src, 'fonts'))) fs.copyFileSync(path.join(src, 'fonts', f), path.join(out, 'fonts', f));
fs.copyFileSync(path.join(root, 'assets', 'icon.png'), path.join(out, 'icon.png'));
fs.copyFileSync(path.join(root, 'assets', 'icon-square.png'), path.join(out, 'icon-square.png'));  // full-bleed: iPhone rounds the corners itself

let html = fs.readFileSync(path.join(src, 'index.html'), 'utf8');
html = html
  .replace(/<meta http-equiv="Content-Security-Policy"[^>]*>/,
    `<meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; font-src 'self'; img-src 'self' data: https://yzbnxpkuhlxsuwzbjifx.supabase.co; connect-src 'self' https: http://127.0.0.1:* http://localhost:*">`)
  .replace('<title>Orrery</title>', `<title>Orrery</title>
<meta name="theme-color" content="#070a11">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="Orrery">
<meta name="referrer" content="no-referrer">
<meta name="orrery-version" content="${require(path.join(root, 'package.json')).version}">
<link rel="manifest" href="manifest.webmanifest">
<link rel="icon" href="icon.png">
<link rel="apple-touch-icon" href="icon-square.png">`)
  .replace('<script src="shared.js"></script>', '<script src="web-bridge.js"></script>\n<script src="shared.js"></script>');
const ver = require(path.join(root, 'package.json')).version;
html = html.replace(/(href|src)="((?:app|setup|more|extra|v11|display|shared|planets|web-bridge|fonts)\.(?:js|css)|vendor\/qrcode\.js)"/g, (m, a, f) => `${a}="${f}?v=${ver}"`);
html = html.replace('<!DOCTYPE html>', '<!DOCTYPE html>\n<!-- Built from renderer/ by scripts/build-web.js. Edit renderer/, then run: npm run web -->');
fs.writeFileSync(path.join(out, 'index.html'), html);
// display.html: the read-only company board, opened with a display link (no key, only /api/display)
fs.writeFileSync(path.join(out, 'display.html'), `<!DOCTYPE html>
<!-- Built by scripts/build-web.js -->
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; font-src 'self'; img-src 'self' data:; connect-src https:">
<meta name="referrer" content="no-referrer"><title>Orrery display</title><link rel="icon" href="icon.png">
<link rel="stylesheet" href="fonts.css?v=${ver}"><link rel="stylesheet" href="app.css?v=${ver}"></head>
<body data-standalone="display" class="dsp-page"><div id="display"></div><script src="shared.js?v=${ver}"></script><script src="planets.js?v=${ver}"></script><script src="display.js?v=${ver}"></script></body></html>
`);
fs.writeFileSync(path.join(out, 'manifest.webmanifest'), JSON.stringify({
  // no start_url: the home-screen icon opens the address you added it from, which carries your connection (#c=…)
  name: 'Orrery', short_name: 'Orrery', scope: './', display: 'standalone',
  background_color: '#070a11', theme_color: '#070a11', description: 'Your Hermes agents, in orbit.',
  icons: [{ src: 'icon.png', sizes: '1024x1024', type: 'image/png', purpose: 'any' }, { src: 'icon-square.png', sizes: '1024x1024', type: 'image/png', purpose: 'maskable' }],
}, null, 2) + '\n');
// The website's version pill always shows this version (the page also asks GitHub for the newest release).
const site = path.join(root, 'docs', 'index.html');
if (fs.existsSync(site)) {
  const page = fs.readFileSync(site, 'utf8').replace(/(<span id="vertext">)v[0-9][^ <]* /, `$1v${ver} `);
  fs.writeFileSync(site, page);
}
console.log('✓ docs/app built');
