// Pure helpers shared by the app and its tests.
(function (root) {
  const PALETTE = [
    ['#ffe1a8', '#ffbf69', '#8a4b12'], ['#dceaff', '#8fb8ff', '#2b4f8f'], ['#ffd9e3', '#f29bb0', '#7d2f4a'],
    ['#ece4ff', '#b9a4ff', '#4b3a8f'], ['#dcfff3', '#7fe0c2', '#1c6a56'], ['#d6f0ff', '#6aa6ff', '#1d3d77'],
    ['#fff3c4', '#ffd166', '#8a6a12'], ['#fff0f4', '#f7b6c6', '#b25c78'], ['#e0fbff', '#9be7ff', '#21667a'],
    ['#f1ffd9', '#c3f584', '#4e7a1c'],
  ];
  const SHORT = { discord: 'DC', telegram: 'TG', slack: 'SL', imessage: 'iM', whatsapp: 'WA', signal: 'SG', matrix: 'MX', email: 'EM' };
  const WHERE = {
    discord: ['Discord · custom status', 'ok', 'live'], telegram: ['Telegram · bot bio', 'ok', 'yes'],
    slack: ['Slack · presence', 'pa', 'soon'], imessage: ['iMessage', 'no', 'no status'], whatsapp: ['WhatsApp', 'no', 'no status'],
    signal: ['Signal', 'no', 'no status'], matrix: ['Matrix', 'no', 'no status'], email: ['Email', 'no', 'no status'],
  };
  function colors(i) { return PALETTE[i % PALETTE.length]; }
  const DEFAULT_RINGS = [{ id: 'inner', name: 'Core' }, { id: 'middle', name: 'Specialists' }, { id: 'outer', name: 'Watch & guests' }];
  // Which ring an agent is on. cfg = { ringId: [names in order] }; rings = [{id, name}] inner to outer.
  function ringFor(i, n, cfg, name, rings) {
    cfg = cfg || {}; rings = rings && rings.length ? rings : DEFAULT_RINGS;
    for (let k = 0; k < rings.length; k++) if ((cfg[rings[k].id] || []).includes(name)) return k;
    const R = rings.length;
    if (R === 3) return n <= 3 ? Math.min(i, 2) : i < 2 ? 0 : i < 5 ? 1 : 2;
    return Math.min(R - 1, Math.floor((i * R) / Math.max(1, n)));
  }
  // Where an agent sits around its ring: placed agents in the order you set, then the rest.
  function ringOrder(names, cfgList) {
    const L = cfgList || [];
    return names.slice().sort((a, b) => { const x = L.indexOf(a), y = L.indexOf(b); return (x < 0 ? 1e6 : x) - (y < 0 ? 1e6 : y); });
  }
  // Ring size (fraction of the orbit radius) and speed, for any number of rings.
  function ringRadius(k, R) { return R <= 1 ? 0.66 : 0.36 + (0.97 - 0.36) * (k / (R - 1)); }
  function ringSpeed(k, R) { const f = R <= 1 ? 0.5 : k / (R - 1); return 0.00016 * Math.pow(0.65 / 1.6, f); }
  // Zoom easing for the planet you click.
  function ease(t) { t = Math.max(0, Math.min(1, t)); return t < .5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2; }
  function leftLabel(untilIso, now) {
    if (!untilIso) return 'no end';
    const s = Math.round((new Date(untilIso).getTime() - (now || Date.now())) / 1000);
    if (s <= 0) return 'expired';
    const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60);
    return h ? `${h}h ${String(m).padStart(2, '0')}m` : `${Math.max(m, 1)}m`;
  }
  function kindLabel(k) { return { task: 'working', custom: 'custom', default: 'default', none: '—' }[k] || k; }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])); }
  // Branding: Orrery is an Apoji Instruments project, built by Apoji Delegraphics, designed by Apoji Studios, part of Apoji Group.
  const BRAND = { group: 'Apoji Group', branch: 'Apoji Instruments', maker: 'Apoji Delegraphics', design: 'Apoji Studios', year: 2026 };
  const BRAND_LINE = 'An Apoji Instruments project · Made by Apoji Delegraphics · Designed by Apoji Studios · © 2026 Apoji Group';
  const BRAND_HTML = '<div class="brand"><div class="b-mark"><span>APOJI</span> <b>INSTRUMENTS</b></div>'
    + '<p>Orrery is an <b>Apoji Instruments</b> project: a tool that sits on top of something that already exists (Hermes) and makes it easier to see and steer.</p>'
    + '<p>Built by <b>Apoji Delegraphics</b> and designed by <b>Apoji Studios</b>, all part of <b>Apoji Group</b>.</p>'
    + '<p class="legal">© 2026 Apoji Group. Orrery is open source under the MIT License. Hermes Agent is made by Nous Research. Orrery isn\u2019t affiliated with Nous Research, Discord or the other platforms it connects to.</p></div>';
  const api = { BRAND, BRAND_LINE, BRAND_HTML, PALETTE, SHORT, WHERE, DEFAULT_RINGS, colors, ringFor, ringOrder, ringRadius, ringSpeed, ease, leftLabel, kindLabel, esc };
  if (typeof module !== 'undefined') module.exports = api; else root.OrreryShared = api;
})(this);
