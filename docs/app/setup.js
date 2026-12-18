/* Orrery: the Agents page. Set up the agents Hermes already has, or add a new one, step by step.
   Uses the helpers from app.js ($, S, call, toast, modal, state, refresh, ballStyle, select).
   Tokens you type stay in this window until you save; they go straight to the agent's own .env and
   are never shown again. */
(function () {
  const ROLE_IDEAS = ['Orchestrator', 'Researcher', 'Coder', 'Writer', 'Ops & monitoring', 'Assistant', 'Archivist'];
  const STATUS_IDEAS = {
    orchestrator: ['🧭 Keeping the team on track', '📋 Sorting today’s tasks', '🛰 Watching the board'],
    researcher: ['📚 Reading up', '🔎 Digging into sources', '🧪 Testing a theory'],
    coder: ['🛠 Building something', '🐛 Squashing bugs', '🧪 Running the tests'],
    writer: ['✍️ Drafting', '📝 Polishing a paragraph', '📰 Reading the news'],
    ops: ['🛰 On watch', '📈 Checking the dashboards', '🧰 Tidying up logs'],
    any: ['☕ Between tasks', '🌙 Quiet for now', '👋 Say hi any time', '💤 Recharging'],
  };
  const STEPS = [['who', 'Who it is'], ['where', 'Where it talks'], ['statuses', 'Statuses'], ['orbit', 'Orbit'], ['review', 'Review']];
  const ST = { found: null, rings: null, local: true, plats: null, personas: null };
  let wz = null;                     // the open wizard

  // ---------------------------------------------------------------- page
  async function load() {
    try {
      const [r, plats, pers] = await Promise.all([call('/api/setup/agents'), ST.plats ? Promise.resolve(ST.plats) : call('/api/platforms'), call('/api/personas').catch(() => [])]);
      ST.personas = pers; state.personas = pers;                    // Personas live on this page now
      ST.found = r.agents; ST.rings = r.rings; ST.local = r.local !== false && !(state.coreInfo && state.coreInfo.web && state.coreInfo.core !== 'demo'); ST.plats = plats;
      render();
    } catch (e) { ST.lastHtml = null; $('agents').innerHTML = `<div class="empty">Couldn’t load your agents (${S.esc(e.message)}).</div>`; }
  }
  function ringName(id) { const r = (ST.rings || []).find((x) => x.id === id); return r ? r.name : 'Auto'; }
  const CHECKS = [['platform', 'Talks on a platform'], ['role', 'Has a role'], ['soul', 'Has a persona'], ['statuses', 'Default statuses'], ['orbit', 'In orbit'], ['plugin', 'Orrery plugin installed']];

  function render() {
    const F = ST.found || [];
    const unfinished = F.filter((a) => a.done < a.total).length;      // agents that still need something
    $('n-setup').textContent = unfinished ? String(unfinished) : '';
    const off = !ST.local;
    const html = `
      <div class="newcard glass">
        <div class="nc-art" aria-hidden="true"><span class="ring r1"></span><span class="ring r2"></span><span class="pl"></span><span class="sun"></span></div>
        <div class="nc-txt"><h3>Add a new agent</h3><p>Orrery makes the Hermes profile, connects it to Discord or any of the ${(ST.plats || []).length || 'many'} platforms Hermes supports, gives it statuses, and puts it in orbit.</p>
        <button class="b b1" id="wz-new"${off ? ' disabled' : ''}>+ New agent</button>${off ? '<div class="sub2" style="margin-top:8px">Adding agents and saving bot tokens works in the Orrery app on your computer, not on the phone.</div>' : ''}</div>
      </div>
      <div class="lh" style="margin:22px 4px 10px">Your agents · ${F.length}${F.length ? ' · roles save as you type, click a persona to edit it' : ''}</div>
      <div class="foundgrid">${F.map((a) => {
        const i = state.agents.findIndex((x) => x.name === a.name), pct = Math.round(a.done / a.total * 100);
        const p = (ST.personas || []).find((x) => x.name === a.name) || {}, soul = String(p.soul || '').split('\n').slice(0, 9).join('\n');
        return `<div class="fcard glass">
          <div class="h"><span class="ball" style="${ballStyle(Math.max(0, i))}"></span><div style="min-width:0;flex:1"><h3>${S.esc(a.title)}</h3>
            <input class="role" data-role="${S.esc(a.name)}" data-saved="${S.esc(a.role)}" value="${S.esc(a.role)}" placeholder="Add a role (e.g. orchestrator)" maxlength="40"><span class="role-note"></span></div>
            <div class="prog" title="${a.done} of ${a.total} set up"><svg viewBox="0 0 36 36"><circle cx="18" cy="18" r="15" class="bg"/><circle cx="18" cy="18" r="15" class="fg" style="stroke-dasharray:${pct * .9425} 94.25"/></svg><span>${a.done}/${a.total}</span></div></div>
          <div class="meta"><button class="mtag-big" data-model="${S.esc(a.name)}" title="Change ${S.esc(a.title)}\u2019s model">◇ ${S.esc(p.model || 'Pick a model')} <span class="sub2">Change</span></button>${a.platforms.length ? a.platforms.map((x) => `<span class="tag${x.configured ? ' ok' : ' pa'}">${x.configured ? '✓' : '!'} ${S.esc(x.label)}</span>`).join('') : '<span class="tag pa">No platform</span>'}<span class="ring-l">◎ ${S.esc(ringName(a.ring))} ring</span></div>
          <pre class="soul" data-soul="${S.esc(a.name)}" title="Edit ${S.esc(a.title)}\u2019s persona">${S.esc(soul || 'No SOUL.md yet. Click to write one.')}</pre>
          ${a.done < a.total ? `<ul class="checks2">${CHECKS.map(([k, t]) => `<li class="${a.checks[k] ? 'ok' : ''}">${a.checks[k] ? '✓' : '○'} ${t}</li>`).join('')}</ul>` : ''}
          <div class="btns" style="justify-content:flex-start"><button class="b b2 sm" data-soul="${S.esc(a.name)}">Edit persona</button>${off ? '' : `<button class="b b2 sm" data-tpl-save="${S.esc(a.name)}" title="Save its role, persona, statuses and ring to start new agents from">Save as template</button>`}<button class="b ${a.done < a.total ? 'b1' : 'b2'} sm" data-wz-edit="${S.esc(a.name)}"${off ? ' disabled' : ''}>${a.done < a.total ? 'Finish setting up' : 'Edit setup'}</button></div>
        </div>`; }).join('') || '<div class="empty">Hermes has no agents yet. Add your first one above.</div>'}</div>
      <div class="sub2" style="margin:16px 4px">${S.esc(S.BRAND_LINE)}</div>`;
    // the page reloads every few seconds: only touch it when something changed, so the planet keeps orbiting
    if (html === ST.lastHtml && $('agents').firstElementChild) return;
    ST.lastHtml = html; $('agents').innerHTML = html;
  }

  // ---------------------------------------------------------------- wizard
  async function open(mode, name) {
    const a = mode === 'edit' ? (ST.found || []).find((x) => x.name === name) : null;
    wz = { mode, step: 0, name: a ? a.name : '', title: a ? a.title : '', role: a ? a.role : '', description: '', clone_from: '', soul: '', soulOrig: '',
      platform: '', values: {}, show: {}, copy_from: '', verify: null, defaults: a ? a.defaults.slice() : [], defaultsOrig: a ? JSON.stringify(a.defaults) : '[]',
      rotate: a ? a.rotate_minutes : 20, ring: a ? (a.ring || '') : '', position: a && a.position != null ? a.position : '', orbitOrig: a ? `${a.ring || ''}:${a.position}` : '',
      restart: mode === 'new', nameOk: mode === 'edit', nameMsg: '', busy: false, done: null, existing: a };
    if (a) {
      if (!ST.personas) ST.personas = await call('/api/personas').catch(() => []);
      const p = (ST.personas || []).find((x) => x.name === a.name);
      wz.soul = wz.soulOrig = p ? (p.soul || '') : '';
      const first = a.platforms.find((x) => x.configured) || a.platforms[0];
      if (first && !a.checks.platform) wz.platform = first.key;
    }
    if (mode === 'new') ST.tpls = await call('/api/templates').catch(() => []);
    $('wiz').hidden = false; draw();
    setTimeout(() => { const f = $('wiz').querySelector('input:not([disabled]),textarea'); if (f) f.focus(); }, 60);
  }
  function close() { wz = null; $('wiz').hidden = true; $('wiz-body').innerHTML = ''; }

  function stepsBar() {
    return STEPS.map(([k, t], i) => `<button class="wstep${i === wz.step ? ' on' : ''}${i < wz.step ? ' done' : ''}" data-wz-go="${i}"${wz.mode === 'new' && i > wz.step && !wz.nameOk ? ' disabled' : ''}><span class="n">${i < wz.step ? '✓' : i + 1}</span>${t}</button>`).join('');
  }

  function draw() {
    if (!wz) return;
    const k = STEPS[wz.step][0];
    const head = wz.done ? '' : `<div class="wz-h"><div><div class="sub2">${wz.mode === 'new' ? 'New agent' : 'Set up'}</div><h2>${S.esc(wz.mode === 'new' ? (cap(wz.name) || 'Your new agent') : wz.title)}</h2></div><button class="x" data-wz-close title="Close (Esc)">×</button></div>`;
    $('wiz-steps').innerHTML = wz.done ? '' : stepsBar();
    $('wiz-body').innerHTML = head + (wz.done ? doneView() : ({ who, where, statuses, orbitStep, review }[k === 'orbit' ? 'orbitStep' : k])());
    $('wiz-foot').innerHTML = wz.done ? '' : `<span class="sub2">${S.esc(S.BRAND_LINE)}</span><span class="grow"></span>${wz.step ? '<button class="b b2" data-wz-back>Back</button>' : '<button class="b b2" data-wz-close>Cancel</button>'}${wz.step < STEPS.length - 1 ? `<button class="b b1" data-wz-next${canNext() ? '' : ' disabled'}>Next</button>` : `<button class="b b1" data-wz-finish${wz.busy ? ' disabled' : ''}>${wz.busy ? 'Working…' : wz.mode === 'new' ? 'Create ' + S.esc(cap(wz.name)) : 'Save'}</button>`}`;
  }
  const cap = (n) => n ? n[0].toUpperCase() + n.slice(1) : '';
  function canNext() { return wz.step !== 0 || wz.mode === 'edit' || wz.nameOk; }

  function who() {
    const others = state.agents.filter((a) => a.name !== wz.name);
    const T = wz.mode === 'new' ? (ST.tpls || []) : [];
    return `${T.length ? `<div class="tplrow"><span class="sub2">Start from</span><button class="chip2${!wz.tpl ? ' on' : ''}" data-wz-tpl="">Blank</button>${T.map((t) => `<button class="chip2${wz.tpl === t.id ? ' on' : ''}" data-wz-tpl="${S.esc(t.id)}" title="${S.esc(t.description || '')}">${t.builtin ? '' : '★ '}${S.esc(t.name)}</button>`).join('')}</div>` : ''}<div class="wz-grid">
      ${wz.mode === 'new' ? `<label class="fld"><span>Name</span><input class="input" id="wz-name" value="${S.esc(wz.name)}" maxlength="32" placeholder="e.g. juniper" autocomplete="off" spellcheck="false"><em class="${wz.nameOk ? 'ok' : 'pa'}" id="wz-namemsg">${S.esc(wz.nameMsg || 'Lowercase letters, numbers, - or _. This is also its Hermes profile name.')}</em></label>` : ''}
      <label class="fld"><span>Role</span><input class="input" id="wz-role" value="${S.esc(wz.role)}" maxlength="40" placeholder="What it does, in a few words"><span class="chips2">${ROLE_IDEAS.map((r) => `<button class="chip2${wz.role === r ? ' on' : ''}" data-wz-role="${S.esc(r)}">${S.esc(r)}</button>`).join('')}</span></label>
      ${wz.mode === 'new' ? `<label class="fld"><span>What it’s good at <i>(optional)</i></span><input class="input" id="wz-desc" value="${S.esc(wz.description)}" maxlength="300" placeholder="One or two sentences. Hermes uses this to route tasks to it."></label>
      <label class="fld"><span>Copy model and settings from</span><select class="sel" id="wz-clone"><option value="">Nothing, start fresh</option>${others.map((a) => `<option value="${S.esc(a.name)}"${wz.clone_from === a.name ? ' selected' : ''}>${S.esc(a.title)}</option>`).join('')}</select><em>Bot tokens and chat connections are never copied, so two agents never share one bot.</em></label>` : ''}
      <label class="fld wide"><span>Persona <i>(SOUL.md)</i></span><textarea class="input soul-ed" id="wz-soul" rows="9" spellcheck="false" placeholder="${wz.mode === 'new' ? 'Leave empty and Orrery writes a simple starter persona from the name and role.' : 'Who this agent is and how it should behave.'}">${S.esc(wz.soul)}</textarea>${wz.mode === 'edit' ? '<em>The current SOUL.md is kept as a backup when you save a change.</em>' : ''}</label>
    </div>`;
  }

  function where() {
    const P = ST.plats || [], cur = P.find((p) => p.key === wz.platform), have = wz.existing ? wz.existing.platforms : [];
    const top = P.slice(0, 6), rest = P.slice(6);
    const tile = (p) => { const h = have.find((x) => x.key === p.key); return `<button class="ptile${p.key === wz.platform ? ' on' : ''}" data-wz-plat="${S.esc(p.key)}"><b>${S.esc(p.label)}</b><small>${h ? (h.configured ? '✓ connected' : 'needs settings') : p.status ? 'shows statuses' : 'chat only'}</small></button>`; };
    let form = '';
    if (cur) {
      const filled = have.find((x) => x.key === cur.key);
      const fields = cur.fields.map((f) => {
        const saved = filled && filled.filled.includes(f.name), v = wz.values[f.name] || '';
        return `<label class="fld${f.required ? '' : ' opt'}"><span>${S.esc(f.prompt)}${f.required ? '' : ' <i>(optional)</i>'}</span>
          <span class="inrow"><input class="input" data-wz-val="${S.esc(f.name)}" type="${f.secret && !wz.show[f.name] ? 'password' : 'text'}" value="${S.esc(v)}" autocomplete="off" spellcheck="false" placeholder="${saved ? 'Saved. Leave empty to keep it' : S.esc(f.help && f.help !== f.prompt ? f.help : '')}">${f.secret ? `<button class="mini-b" data-wz-show="${S.esc(f.name)}">${wz.show[f.name] ? 'Hide' : 'Show'}</button>` : ''}${f.url && /^https:\/\//.test(f.url) ? `<button class="mini-b" data-wz-url="${S.esc(f.url)}">Open site</button>` : ''}</span></label>`;
      }).join('');
      const others = state.agents.filter((a) => a.name !== wz.name && a.platforms.includes(cur.key === 'bluebubbles' ? 'imessage' : cur.key));
      const vr = wz.verify;
      form = `<div class="pform glass">
        <div class="pf-h"><h3>${S.esc(cur.label)}</h3><span class="sub2">${cur.status ? 'Orrery can show: ' + S.esc(cur.status) : 'Chat only: this platform has no status for Orrery to set'}</span></div>
        ${cur.guide.length ? `<ol class="guide">${cur.guide.map((g) => `<li>${g}</li>`).join('')}</ol>` : `<p class="sub2">Fill in the settings below. Hermes’ own guide: <code>hermes gateway setup</code>.</p>`}
        <div class="wz-grid">${fields}</div>
        ${others.length ? `<label class="fld"><span>Same allowed users and home channel as</span><select class="sel" id="wz-copy"><option value="">Don’t copy</option>${others.map((a) => `<option value="${S.esc(a.name)}"${wz.copy_from === a.name ? ' selected' : ''}>${S.esc(a.title)}</option>`).join('')}</select><em>Fills in only the ones you leave empty. Tokens are never copied.</em></label>` : ''}
        ${cur.verify ? `<div class="vrow"><button class="b b2 sm" data-wz-verify>Check</button>${vr ? (vr.ok ? `<span class="ok">✓ This token belongs to <b>${S.esc(vr.name)}</b></span>${vr.invite ? ` <button class="b b1 sm" data-wz-url="${S.esc(vr.invite)}">${cur.key === 'discord' ? 'Invite it to your server' : 'Open the bot'}</button>` : ''}` : `<span class="pa">${S.esc(vr.error || 'Couldn’t check')}</span>`) : '<span class="sub2">Checks the token with ' + S.esc(cur.label) + ' before you save it.</span>'}</div>` : ''}
      </div>`;
    }
    return `<p class="sub2" style="margin-top:0">${have.length ? 'Connected now: ' + have.map((h) => `${h.configured ? '✓' : '!'} ${S.esc(h.label)}`).join(', ') + '. Pick one to change it, or add another.' : 'Pick where people will talk to it. You can skip this and connect it later.'}</p>
      <div class="ptiles">${top.map(tile).join('')}${rest.length ? `<details class="more"${rest.some((p) => p.key === wz.platform) ? ' open' : ''}><summary>All ${P.length} platforms Hermes supports</summary><div class="ptiles">${rest.map(tile).join('')}</div></details>` : ''}</div>
      ${wz.platform ? `${form}<button class="linkb" data-wz-plat="">Don’t connect a platform now</button>` : ''}`;
  }

  function statuses() {
    const r = (wz.role || '').toLowerCase(), key = /orch|lead|manag/.test(r) ? 'orchestrator' : /research|read|study/.test(r) ? 'researcher' : /cod|dev|build|engineer/.test(r) ? 'coder' : /writ|edit|news|press/.test(r) ? 'writer' : /ops|monitor|watch|sentinel|health/.test(r) ? 'ops' : '';
    const ideas = (STATUS_IDEAS[key] || []).concat(STATUS_IDEAS.any).filter((x) => !wz.defaults.includes(x));
    return `<p class="sub2" style="margin-top:0">What ${S.esc(cap(wz.name) || 'it')} shows when it isn’t working on something. Orrery moves to the next line every few minutes. While it works, the status shows the task instead.</p>
      <div class="deflist">${wz.defaults.map((d, i) => `<div class="drow"><span class="txt">${S.esc(d)}</span><button data-wz-dup="${i}" title="Move up">↑</button><button data-wz-ddel="${i}" title="Remove">×</button></div>`).join('') || '<div class="drow" style="color:var(--dim)">No default statuses yet.</div>'}</div>
      <div class="addrow"><input class="input small" id="wz-dadd" maxlength="128" placeholder="+ Type a status and press Enter"></div>
      <div class="chips2" style="margin:10px 0 14px">${ideas.map((x) => `<button class="chip2" data-wz-idea="${S.esc(x)}">+ ${S.esc(x)}</button>`).join('')}</div>
      <label class="fld" style="max-width:260px"><span>Next line every</span><span class="inrow"><input class="input small" id="wz-rotate" type="number" min="1" max="1440" value="${wz.rotate}"> minutes</span></label>`;
  }

  function orbitStep() {
    const RL = ST.rings || S.DEFAULT_RINGS, NR = RL.length;
    const mates = wz.ring ? ((state.orbitCfg[wz.ring] || []).filter((n) => n !== wz.name)) : [];
    const svg = (k) => `<svg viewBox="0 0 120 60">${RL.map((r, j) => { const a = 12 + 46 * (NR <= 1 ? .6 : j / (NR - 1)); return `<ellipse cx="60" cy="30" rx="${a}" ry="${a * .42}" class="${j === k ? 'on' : ''}"/>`; }).join('')}<circle cx="60" cy="30" r="4" class="sun"/>${k >= 0 ? `<circle cx="${60 + (12 + 46 * (NR <= 1 ? .6 : k / (NR - 1)))}" cy="30" r="3.6" class="pl"/>` : ''}</svg>`;
    return `<p class="sub2" style="margin-top:0">Which ring ${S.esc(cap(wz.name) || 'it')} circles on. Rename rings or add more in Settings → Orbit.</p>
      <div class="ringpick">${[{ id: '', name: 'Auto' }].concat(RL).map((r, k) => `<button class="rcard${wz.ring === r.id ? ' on' : ''}" data-wz-ring="${S.esc(r.id)}">${svg(k - 1)}<b>${S.esc(r.name)}</b><small>${r.id ? `${(state.orbitCfg[r.id] || []).filter((n) => n !== wz.name).length} there now` : 'Orrery picks'}</small></button>`).join('')}</div>
      ${wz.ring && mates.length ? `<label class="fld" style="max-width:320px"><span>Where around the ring</span><select class="sel" id="wz-pos"><option value="">After everyone else</option>${mates.map((n, i) => `<option value="${i}"${String(wz.position) === String(i) ? ' selected' : ''}>Before ${S.esc(cap(n))}</option>`).join('')}</select></label>` : ''}`;
  }

  function changes() {
    const out = [];
    if (wz.mode === 'new') out.push(['Name', cap(wz.name)]);
    if (wz.mode === 'new' || wz.role !== (wz.existing || {}).role) out.push(['Role', wz.role || '(none)']);
    if (wz.mode === 'new' && wz.clone_from) out.push(['Model and settings', 'Copied from ' + cap(wz.clone_from)]);
    if (wz.soul !== wz.soulOrig) out.push(['Persona', wz.soul ? `${wz.soul.split('\n').length} lines` : 'Starter persona']);
    else if (wz.mode === 'new') out.push(['Persona', 'Starter persona from the name and role']);
    const p = (ST.plats || []).find((x) => x.key === wz.platform), n = Object.values(wz.values).filter((v) => v && v.trim()).length;
    if (p && (n || wz.copy_from)) out.push(['Platform', `${p.label} · ${n} setting${n === 1 ? '' : 's'}${wz.copy_from ? ', rest copied from ' + cap(wz.copy_from) : ''}`]);
    if (JSON.stringify(wz.defaults) !== wz.defaultsOrig || wz.mode === 'new') out.push(['Default statuses', `${wz.defaults.length} · next one every ${wz.rotate} min`]);
    if (`${wz.ring}:${wz.position}` !== wz.orbitOrig || wz.mode === 'new') out.push(['Orbit', wz.ring ? ringName(wz.ring) + ' ring' : 'Auto']);
    return out;
  }
  function review() {
    const ch = changes(), plat = (ST.plats || []).find((x) => x.key === wz.platform), needsRestart = wz.mode === 'new' || (plat && Object.values(wz.values).some((v) => v && v.trim()));
    if (needsRestart && !wz.restartTouched) wz.restart = true;
    return `<p class="sub2" style="margin-top:0">${wz.mode === 'new' ? 'Here’s the new agent. Nothing is made until you press Create.' : 'These are the changes. Nothing is saved until you press Save.'}</p>
      <div class="pt rev">${ch.map(([k, v]) => `<span>${S.esc(k)}</span><span>${S.esc(v)}</span>`).join('') || '<span>No changes</span><span></span>'}</div>
      <label class="chk" style="margin-top:16px"><input type="checkbox" id="wz-restart"${wz.restart ? ' checked' : ''}> Restart my agents afterwards so ${wz.mode === 'new' ? S.esc(cap(wz.name)) + ' comes online' : 'the changes take effect'} <span class="sub2">(everyone disconnects for a few seconds)</span></label>
      ${wz.error ? `<div class="pa" style="margin-top:12px">${S.esc(wz.error)}</div>` : ''}`;
  }
  function doneView() {
    const d = wz.done;
    return `<div class="wz-done"><div class="big">✓</div><h2>${S.esc(d.title)}</h2><ul>${d.lines.map((l) => `<li>${S.esc(l)}</li>`).join('')}</ul>
      <div class="btns" style="justify-content:center"><button class="b b2" data-wz-close>Close</button><button class="b b1" data-wz-orbit="${S.esc(d.agent)}">See it in orbit</button></div></div>`;
  }

  // ---------------------------------------------------------------- actions
  async function finish() {
    wz.busy = true; wz.error = ''; draw();
    const body = { agent: wz.name, restart: !!wz.restart };
    if (wz.mode === 'new') Object.assign(body, { name: wz.name, description: wz.description, clone_from: wz.clone_from });
    if (wz.mode === 'new' || wz.role !== (wz.existing || {}).role) body.role = wz.role;
    if (wz.soul && wz.soul !== wz.soulOrig) body.soul = wz.soul.replace(/\{title\}/g, cap(wz.name) || wz.title);
    const vals = {}; for (const [k, v] of Object.entries(wz.values)) if (v && v.trim()) vals[k] = v.trim();
    if (wz.platform && (Object.keys(vals).length || wz.copy_from)) Object.assign(body, { platform: wz.platform, values: vals, copy_from: wz.copy_from });
    if (JSON.stringify(wz.defaults) !== wz.defaultsOrig || wz.mode === 'new') { body.defaults = wz.defaults; body.rotate_minutes = wz.rotate; }
    if (`${wz.ring}:${wz.position}` !== wz.orbitOrig || wz.mode === 'new') { body.ring = wz.ring; body.position = wz.position; }
    try {
      const r = await call(wz.mode === 'new' ? '/api/setup/create' : '/api/setup/save', body);
      wz.values = {};                                     // forget the tokens as soon as they're saved
      wz.done = { title: wz.mode === 'new' ? `${cap(wz.name)} is ready` : `${wz.title} is set up`, lines: r.lines || [], agent: r.agent || wz.name };
      ST.personas = null; await refresh(); load();
    } catch (e) { wz.error = e.message + (e.data && e.data.lines && e.data.lines.length ? ' (done so far: ' + e.data.lines.join('; ') + ')' : ''); }
    wz.busy = false; draw();
  }
  let nameT = null;
  function checkName(v) {
    clearTimeout(nameT);
    wz.name = v.trim().toLowerCase(); wz.nameOk = false;
    if (!wz.name) { wz.nameMsg = ''; const m = $('wz-namemsg'); if (m) { m.textContent = 'Lowercase letters, numbers, - or _.'; m.className = 'pa'; } const nx = document.querySelector('[data-wz-next]'); if (nx) nx.disabled = true; return; }
    nameT = setTimeout(async () => {
      try { await call('/api/setup/check-name', { name: wz.name }); wz.nameOk = true; wz.nameMsg = `✓ ${cap(wz.name)} is free`; } catch (e) { wz.nameOk = false; wz.nameMsg = e.message; }
      const m = $('wz-namemsg'); if (m) { m.textContent = wz.nameMsg; m.className = wz.nameOk ? 'ok' : 'pa'; }
      const nx = document.querySelector('[data-wz-next]'); if (nx) nx.disabled = !canNext();
      const h = document.querySelector('.wz-h h2'); if (h) h.textContent = cap(wz.name) || 'Your new agent';
    }, 350);
  }

  document.addEventListener('click', async (e) => {
    const t = e.target;
    if (t.closest('#wz-new')) return open('new');
    const ed = t.closest('[data-wz-edit]'); if (ed) return open('edit', ed.dataset.wzEdit);
    if (!wz) return;
    if (t.closest('[data-wz-close]') || t.id === 'wiz') return close();
    if (t.closest('[data-wz-next]')) { wz.step = Math.min(STEPS.length - 1, wz.step + 1); return draw(); }
    if (t.closest('[data-wz-back]')) { wz.step = Math.max(0, wz.step - 1); return draw(); }
    const go = t.closest('[data-wz-go]'); if (go && !go.disabled) { wz.step = +go.dataset.wzGo; return draw(); }
    if (t.closest('[data-wz-finish]')) return finish();
    const tp = t.closest('[data-wz-tpl]');
    if (tp) {
      const tpl = (ST.tpls || []).find((x) => x.id === tp.dataset.wzTpl);
      wz.tpl = tpl ? tpl.id : '';
      if (tpl) Object.assign(wz, { role: tpl.role || wz.role, soul: tpl.soul || '', defaults: (tpl.defaults || []).slice(), rotate: tpl.rotate_minutes || 20, ring: (ST.rings || []).some((r) => r.id === tpl.ring) ? tpl.ring : '', description: tpl.description && !tpl.description.startsWith('Made from') ? tpl.description : wz.description });
      else Object.assign(wz, { soul: '', defaults: [], ring: '' });
      return draw();
    }
    const ro = t.closest('[data-wz-role]'); if (ro) { wz.role = ro.dataset.wzRole; return draw(); }
    const pl = t.closest('[data-wz-plat]'); if (pl) { if (wz.platform !== pl.dataset.wzPlat) { wz.platform = pl.dataset.wzPlat; wz.values = {}; wz.verify = null; wz.copy_from = ''; } return draw(); }
    const sh = t.closest('[data-wz-show]'); if (sh) { wz.show[sh.dataset.wzShow] = !wz.show[sh.dataset.wzShow]; return draw(); }
    const u = t.closest('[data-wz-url]'); if (u) { window.orrery.open(u.dataset.wzUrl); return; }
    if (t.closest('[data-wz-verify]')) { wz.verify = { ok: null, error: 'Checking…' }; draw(); try { wz.verify = await call('/api/setup/verify', { platform: wz.platform, values: wz.values }); } catch (err) { wz.verify = { ok: false, error: err.message }; } return draw(); }
    const idea = t.closest('[data-wz-idea]'); if (idea) { wz.defaults.push(idea.dataset.wzIdea); return draw(); }
    const dd = t.closest('[data-wz-ddel]'); if (dd) { wz.defaults.splice(+dd.dataset.wzDdel, 1); return draw(); }
    const du = t.closest('[data-wz-dup]'); if (du) { const k = +du.dataset.wzDup; if (k > 0) [wz.defaults[k - 1], wz.defaults[k]] = [wz.defaults[k], wz.defaults[k - 1]]; return draw(); }
    const rg = t.closest('[data-wz-ring]'); if (rg) { wz.ring = rg.dataset.wzRing; wz.position = ''; return draw(); }
    const ob = t.closest('[data-wz-orbit]'); if (ob) { const n = ob.dataset.wzOrbit; close(); document.querySelector('.nav[data-view="system"]').click(); setTimeout(() => select(n), 250); }
  });
  document.addEventListener('input', (e) => {
    if (!wz) return;
    const t = e.target;
    if (t.id === 'wz-name') return checkName(t.value);
    if (t.id === 'wz-role') wz.role = t.value;
    if (t.id === 'wz-desc') wz.description = t.value;
    if (t.id === 'wz-soul') wz.soul = t.value;
    if (t.id === 'wz-rotate') wz.rotate = Math.max(1, parseInt(t.value, 10) || 20);
    if (t.dataset && t.dataset.wzVal) { wz.values[t.dataset.wzVal] = t.value; wz.verify = null; }
  });
  document.addEventListener('change', (e) => {
    if (!wz) return;
    const t = e.target;
    if (t.id === 'wz-clone') wz.clone_from = t.value;
    if (t.id === 'wz-copy') wz.copy_from = t.value;
    if (t.id === 'wz-pos') wz.position = t.value;
    if (t.id === 'wz-restart') { wz.restart = t.checked; wz.restartTouched = true; }
  });
  document.addEventListener('keydown', (e) => {
    if (!wz) return;
    if (e.key === 'Escape') { e.stopPropagation(); return close(); }
    if (e.key === 'Enter' && e.target.id === 'wz-dadd' && e.target.value.trim()) { wz.defaults.push(e.target.value.trim().slice(0, 128)); draw(); setTimeout(() => $('wz-dadd') && $('wz-dadd').focus(), 0); }
  }, true);

  window.OrrerySetup = { load, open, close, isOpen: () => !!wz };
})();
