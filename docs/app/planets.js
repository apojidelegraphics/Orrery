/* Planet rendering for the orbit view: each agent gets its own textured, lit, slowly spinning world.
   Textures are drawn once per agent (seeded by name, so a planet always looks the same) and reused every frame. */
(function (root) {
  const TYPES = ['gas', 'rocky', 'ringed', 'ice', 'storm'];
  const T = 192;               // texture height; width is 2T and wraps seamlessly so the planet can spin

  function hash(s) { let h = 2166136261; for (const c of String(s)) { h ^= c.charCodeAt(0); h = Math.imul(h, 16777619); } return h >>> 0; }
  function rng(seed) { let s = seed || 1; return () => ((s = Math.imul(s ^ (s >>> 15), 2246822507) ^ Math.imul(s ^ (s >>> 13), 3266489909)) >>> 0) / 4294967296; }
  function hex(c) { const n = parseInt(c.slice(1), 16); return [(n >> 16) & 255, (n >> 8) & 255, n & 255]; }
  function mix(a, b, t) { const A = hex(a), B = hex(b); return A.map((v, i) => Math.round(v + (B[i] - v) * t)); }
  function rgba(c, a) { return `rgba(${c[0]},${c[1]},${c[2]},${a})`; }

  function canvas(w, h) {
    if (typeof OffscreenCanvas !== 'undefined') return new OffscreenCanvas(w, h);
    const c = document.createElement('canvas'); c.width = w; c.height = h; return c;
  }

  // draw something at x and at x±W so the texture wraps around the planet without a seam
  function wrap(W, fn) { fn(0); fn(-W); fn(W); }

  function texture(name, colors, type) {
    const W = T * 2, c = canvas(W, T), x = c.getContext('2d'), r = rng(hash(name));
    const [light, mid, dark] = colors;
    if (type === 'gas' || type === 'ringed' || type === 'storm') {
      x.fillStyle = rgba(mix(mid, dark, .2), 1); x.fillRect(0, 0, W, T);
      let y = 0;
      while (y < T) {
        const h = 4 + r() * 18, t = r(), col = t < .45 ? mix(light, mid, r()) : t < .8 ? mix(mid, dark, r() * .8) : mix(light, '#ffffff', .3);
        const amp = 1 + r() * 3.5, k = 1 + Math.floor(r() * 3), ph = r() * 7;
        x.fillStyle = rgba(col, .35 + r() * .5);
        x.beginPath(); x.moveTo(0, y);
        for (let px = 0; px <= W; px += 8) x.lineTo(px, y + Math.sin(px / W * Math.PI * 2 * k + ph) * amp);
        for (let px = W; px >= 0; px -= 8) x.lineTo(px, y + h + Math.sin(px / W * Math.PI * 2 * k + ph + 1) * amp);
        x.closePath(); x.fill();
        y += h * (.6 + r() * .6);
      }
      // fine streaks
      for (let i = 0; i < 70; i++) { const yy = r() * T; x.fillStyle = rgba(r() < .5 ? hex(light) : hex(dark), .08 + r() * .12); x.fillRect(0, yy, W, .6 + r() * 1.4); }
      if (type === 'storm' || r() < .5) {
        const sx = r() * W, sy = T * (.3 + r() * .4), rx = T * (.09 + r() * .07), ry = rx * .55;
        wrap(W, (o) => {
          const g = x.createRadialGradient(sx + o, sy, 1, sx + o, sy, rx);
          g.addColorStop(0, rgba(mix(light, '#ffffff', .4), .95)); g.addColorStop(.5, rgba(mix(mid, light, .3), .7)); g.addColorStop(1, rgba(hex(mid), 0));
          x.fillStyle = g; x.beginPath(); x.ellipse(sx + o, sy, rx, ry, 0, 0, 7); x.fill();
        });
      }
    } else if (type === 'rocky') {
      x.fillStyle = rgba(mix(mid, dark, .35), 1); x.fillRect(0, 0, W, T);
      for (let i = 0; i < 260; i++) {       // continents / dust
        const px = r() * W, py = r() * T, rr = 4 + r() * 26, col = r() < .5 ? mix(light, mid, r()) : mix(dark, '#000000', r() * .3), al = .07 + r() * .12;
        wrap(W, (o) => { x.fillStyle = rgba(col, al); x.beginPath(); x.ellipse(px + o, py, rr * 1.6, rr, 0, 0, 7); x.fill(); });
      }
      for (let i = 0; i < 26; i++) {        // craters
        const px = r() * W, py = T * (.12 + r() * .76), rr = 2 + r() * 9;
        wrap(W, (o) => {
          x.fillStyle = rgba(mix(dark, '#000000', .35), .45); x.beginPath(); x.arc(px + o, py, rr, 0, 7); x.fill();
          x.strokeStyle = rgba(mix(light, '#ffffff', .3), .35); x.lineWidth = 1.2; x.beginPath(); x.arc(px + o + rr * .15, py + rr * .15, rr, Math.PI * .9, Math.PI * 1.9); x.stroke();
        });
      }
    } else {                                 // ice
      x.fillStyle = rgba(mix(light, '#ffffff', .25), 1); x.fillRect(0, 0, W, T);
      for (let i = 0; i < 120; i++) {
        const yy = r() * T, col = mix(mid, light, r());
        x.strokeStyle = rgba(col, .12 + r() * .25); x.lineWidth = .8 + r() * 3;
        x.beginPath(); const k = 1 + Math.floor(r() * 3), ph = r() * 7, amp = r() * 6;
        for (let px = 0; px <= W; px += 8) { const yv = yy + Math.sin(px / W * Math.PI * 2 * k + ph) * amp; px ? x.lineTo(px, yv) : x.moveTo(px, yv); }
        x.stroke();
      }
      for (const cy of [0, T]) {             // polar caps
        const g = x.createLinearGradient(0, cy, 0, cy === 0 ? T * .22 : T * .78);
        g.addColorStop(0, 'rgba(255,255,255,.95)'); g.addColorStop(1, 'rgba(255,255,255,0)');
        x.fillStyle = g; x.fillRect(0, cy === 0 ? 0 : T * .78, W, T * .22);
      }
    }
    return { c, W, H: T };
  }

  function make(name, colors, index) {
    const type = TYPES[(index + (hash(name) % 2)) % TYPES.length];
    const r = rng(hash(name) ^ 0x9e3779b9);
    return {
      type, colors, tex: texture(name, colors, type),
      spin: (0.012 + r() * 0.02) * (r() < .2 ? -1 : 1),     // texture widths per second
      tilt: (r() - .5) * .5,                                // axial tilt of the ring
      ringed: type === 'ringed',
      moons: 1 + Math.floor(r() * 2),
      moonPhase: r() * 7,
    };
  }

  function ring(ctx, p, x, y, r, front) {
    const [light, mid] = p.colors;
    ctx.save(); ctx.translate(x, y); ctx.rotate(p.tilt - .28);
    ctx.beginPath(); front ? ctx.rect(-r * 4, 0, r * 8, r * 4) : ctx.rect(-r * 4, -r * 4, r * 8, r * 4); ctx.clip();
    for (let k = 0; k < 7; k++) {
      const rr = r * (1.38 + k * .13);
      ctx.strokeStyle = rgba(mix(light, mid, k / 7), [.55, .35, .7, .25, .5, .18, .3][k] * (front ? 1 : .7));
      ctx.lineWidth = r * (k === 2 ? .12 : .07);
      ctx.beginPath(); ctx.ellipse(0, 0, rr, rr * .3, 0, 0, Math.PI * 2); ctx.stroke();
    }
    ctx.restore();
  }

  // Draw one planet. (lx, ly) is the unit direction toward the light (the sun).
  function draw(ctx, p, x, y, r, t, lx, ly) {
    const [light, mid, dark] = p.colors, M = hex(mid);
    // atmosphere glow
    const ag = ctx.createRadialGradient(x, y, r * .85, x, y, r * 1.55);
    ag.addColorStop(0, rgba(M, .45)); ag.addColorStop(.4, rgba(M, .12)); ag.addColorStop(1, rgba(M, 0));
    ctx.fillStyle = ag; ctx.beginPath(); ctx.arc(x, y, r * 1.55, 0, Math.PI * 2); ctx.fill();
    if (p.ringed) ring(ctx, p, x, y, r, false);
    // surface (spinning texture, clipped to the disc)
    ctx.save(); ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.clip();
    const tx = p.tex, sw = tx.H, off = ((t / 1000 * p.spin * tx.W) % tx.W + tx.W) % tx.W, k = (2 * r) / sw;
    const first = Math.min(sw, tx.W - off);
    ctx.drawImage(tx.c, off, 0, first, tx.H, x - r, y - r, first * k, 2 * r);
    if (first < sw) ctx.drawImage(tx.c, 0, 0, sw - first, tx.H, x - r + first * k, y - r, (sw - first) * k, 2 * r);
    // limb darkening (makes it read as a sphere)
    const lg = ctx.createRadialGradient(x, y, r * .2, x, y, r);
    lg.addColorStop(0, 'rgba(0,0,0,0)'); lg.addColorStop(.75, 'rgba(0,0,0,.08)'); lg.addColorStop(1, 'rgba(0,0,0,.45)');
    ctx.fillStyle = lg; ctx.fillRect(x - r, y - r, 2 * r, 2 * r);
    // night side, facing away from the sun
    const sg = ctx.createRadialGradient(x + lx * r * .55, y + ly * r * .55, r * .25, x + lx * r * .3, y + ly * r * .3, r * 1.75);
    sg.addColorStop(0, 'rgba(4,6,14,0)'); sg.addColorStop(.45, 'rgba(4,6,14,.12)'); sg.addColorStop(.8, 'rgba(4,6,14,.78)'); sg.addColorStop(1, 'rgba(4,6,14,.94)');
    ctx.fillStyle = sg; ctx.fillRect(x - r, y - r, 2 * r, 2 * r);
    // highlight
    const hg = ctx.createRadialGradient(x + lx * r * .45, y + ly * r * .45 - r * .1, 0, x + lx * r * .45, y + ly * r * .45, r * .9);
    hg.addColorStop(0, 'rgba(255,250,235,.32)'); hg.addColorStop(1, 'rgba(255,250,235,0)');
    ctx.fillStyle = hg; ctx.fillRect(x - r, y - r, 2 * r, 2 * r);
    ctx.restore();
    // lit rim
    ctx.save(); ctx.beginPath(); ctx.arc(x, y, r - .6, 0, Math.PI * 2);
    const rg = ctx.createLinearGradient(x + lx * r, y + ly * r, x - lx * r, y - ly * r);
    rg.addColorStop(0, rgba(hex(light), .85)); rg.addColorStop(.5, rgba(hex(light), 0));
    ctx.strokeStyle = rg; ctx.lineWidth = Math.max(1, r * .06); ctx.stroke(); ctx.restore();
    if (p.ringed) ring(ctx, p, x, y, r, true);
  }

  function moons(ctx, p, x, y, r, t, front, lx, ly) {
    for (let m = 0; m < p.moons; m++) {
      const a = p.moonPhase + m * 2.4 + t / (2600 + m * 1300), d = r * (1.9 + m * .55), mx = x + Math.cos(a) * d, my = y + Math.sin(a) * d * .35;
      if ((Math.sin(a) > 0) !== front) continue;
      const mr = Math.max(1.6, r * (.16 - m * .03));
      const g = ctx.createRadialGradient(mx + lx * mr * .5, my + ly * mr * .5, 0, mx, my, mr * 1.2);
      g.addColorStop(0, '#f2efe6'); g.addColorStop(.6, '#9aa0b4'); g.addColorStop(1, '#2a2f40');
      ctx.fillStyle = g; ctx.beginPath(); ctx.arc(mx, my, mr, 0, Math.PI * 2); ctx.fill();
    }
  }

  const api = { make, draw, moons, hash, TYPES };
  if (typeof module !== 'undefined') module.exports = api; else root.OrreryPlanets = api;
})(this);
