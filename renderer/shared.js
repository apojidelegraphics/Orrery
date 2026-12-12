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
  function ringFor(i, n, cfg, name) {
    cfg = cfg || {};
    if ((cfg.inner || []).includes(name)) return 0;
    if ((cfg.middle || []).includes(name)) return 1;
    if ((cfg.outer || []).includes(name)) return 2;
    if (n <= 3) return Math.min(i, 2);
    return i < 2 ? 0 : i < 5 ? 1 : 2;
  }
  function leftLabel(untilIso, now) {
    if (!untilIso) return 'no end';
    const s = Math.round((new Date(untilIso).getTime() - (now || Date.now())) / 1000);
    if (s <= 0) return 'expired';
    const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60);
    return h ? `${h}h ${String(m).padStart(2, '0')}m` : `${Math.max(m, 1)}m`;
  }
  function kindLabel(k) { return { task: 'working', custom: 'custom', default: 'default', none: '—' }[k] || k; }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])); }
  const api = { PALETTE, SHORT, WHERE, colors, ringFor, leftLabel, kindLabel, esc };
  if (typeof module !== 'undefined') module.exports = api; else root.OrreryShared = api;
})(this);
