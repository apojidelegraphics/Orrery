/* Orrery 0.11: Ask Orrery, routine chains, health scores, memory tools, inbox, snapshots, display mode,
   plus layout fixes (routine buttons, About at the bottom of Settings). Uses helpers from app.js. */
(function () {
  const V = { ask: null, chains: null, scores: null, inbox: null, snaps: null, conflicts: null, flags: {}, dset: null };
  const cap = (n) => (n ? n[0].toUpperCase() + n.slice(1) : '');
  const isWeb = () => !!(state.coreInfo && state.coreInfo.web);
  const isDemo = () => !!(state.coreInfo && state.coreInfo.core === 'demo');
  const typing = (id) => { const a = document.activeElement; return !!(a && /^(INPUT|SELECT|TEXTAREA)$/.test(a.tagName) && a.closest('#' + id)); };
  const gradeColor = (g) => (g === 'good' ? 'var(--mint)' : g === 'fair' ? 'var(--amber)' : 'var(--red)');
  const md = (t) => S.esc(t || '').replace(/\*\*([^*\n]+)\*\*/g, '<b>$1</b>').replace(/`([^`\n]+)`/g, '<code>$1</code>').replace(/\n/g, '<br>');
  const ballOf = (n, size) => { const i = state.agents.findIndex((a) => a.name === n); return `<span class="ball" style="width:${size}px;height:${size}px;${ballStyle(Math.max(0, i))}"></span>`; };
  const title = (n) => (state.agents.find((a) => a.name === n) || {}).title || cap(n);
  const when = (t) => new Date(t * 1000).toLocaleString([], { weekday: 'short', hour: 'numeric', minute: '2-digit' });

  // ================================================================ routines: button row + chains
  function tidyRoutineButtons() {
    document.querySelectorAll('#routines tr td:last-child').forEach((td) => {
      if (td.querySelector('.rbtns') || !td.querySelector('button')) return;
      const box = document.createElement('div'); box.className = 'rbtns';
      [...td.querySelectorAll('button')].forEach((b) => box.appendChild(b));
      td.textContent = ''; td.appendChild(box);
    });
  }
  async function chains() {
    const el = $('chains'); if (!el || typing('chains')) return;
    try { V.chains = await call('/api/chains'); } catch (_) { el.innerHTML = ''; return; }
    const C = V.chains.chains || [];
    el.innerHTML = `<div class="glass chainsbox"><div class="ch-head"><div><b>Chains</b><div class="sub2">Run one routine right after another finishes. The second one only runs then; its own schedule is paused while the chain exists.</div></div><button class="b b2 sm" id="ch-add">+ Add chain</button></div>
      ${C.map((x) => `<div class="ch-row${x.missing ? ' gone' : ''}">${ballOf(x.after.agent, 18)}<span><b>${S.esc(title(x.after.agent))}</b> · ${S.esc(x.after_name)}</span>
        <span class="ch-arrow">→ <small>${S.esc(x.when_label)}</small> →</span>${ballOf(x.then.agent, 18)}<span><b>${S.esc(title(x.then.agent))}</b> · ${S.esc(x.then_name)}</span>
        <span class="grow"></span><span class="sub2">${x.last ? S.esc(x.last.result) + ' · ' + when(x.last.at) : 'waiting for the first run'}</span><button class="mini-b" data-chrm="${S.esc(x.id)}">Remove</button></div>`).join('') || ''}</div>`;
  }
  async function addChain() {
    const R = state.routines || await call('/api/routines');
    const opt = R.map((r) => `<option value="${S.esc(r.agent + '|' + r.id)}">${S.esc(title(r.agent))} · ${S.esc(r.name)}</option>`).join('');
    const ok = await modal('Add a chain', `<div class="redit"><label class="fld"><span>When this finishes</span><select class="sel" id="ch-a">${opt}</select></label>
      <label class="fld"><span>Run this</span><select class="sel" id="ch-b">${opt}</select></label>
      <label class="fld"><span>Only</span><select class="sel" id="ch-w"><option value="ok">if it worked</option><option value="failed">if it failed</option><option value="always">whatever happened</option></select></label>
      <p class="sub2">Orrery pauses the second routine's own schedule, so it only runs after the first. Removing the chain gives its schedule back.</p></div>`, 'Add chain');
    if (!ok) return;
    const [aa, aj] = $('ch-a').value.split('|'), [ba, bj] = $('ch-b').value.split('|');
    try { await call('/api/chains', { after_agent: aa, after_job: aj, then_agent: ba, then_job: bj, when: $('ch-w').value }); toast('Chain added'); } catch (e) { toast('Error: ' + e.message); }
    chains(); loadView('routines');
  }

  // ================================================================ health: scores + snapshots
  async function healthMore() {
    const el = $('hscores'); if (!el) return;
    try { V.scores = await call('/api/health-scores'); } catch (_) { el.innerHTML = ''; return; }
    const E = Object.entries(V.scores).sort((a, b) => a[1].score - b[1].score);
    const avg = E.length ? Math.round(E.reduce((n, [, v]) => n + v.score, 0) / E.length) : 0;
    const runsOk = E.reduce((n, [, v]) => n + v.runs_ok, 0), runsBad = E.reduce((n, [, v]) => n + v.runs_failed, 0), errs = E.reduce((n, [, v]) => n + v.errors_today, 0);
    el.innerHTML = `<div class="hs-top"><div class="hs-big glass"><span>Team health</span><b style="color:${gradeColor(avg >= 85 ? 'good' : avg >= 60 ? 'fair' : 'poor')}">${avg}</b><small>average of ${E.length} agents</small></div>
      <div class="hs-big glass"><span>Routine runs, 7 days</span><b>${runsOk}<small> ok</small> ${runsBad ? `<em>${runsBad} failed</em>` : ''}</b><small>${runsOk + runsBad ? Math.round((runsOk / (runsOk + runsBad)) * 100) + '% worked' : 'no runs yet'}</small></div>
      <div class="hs-big glass"><span>Errors in Hermes' log today</span><b class="${errs ? 'pa' : ''}">${errs}</b><small>${errs ? 'see Logs → errors' : 'nothing new'}</small></div></div>
      <div class="hs-grid">${E.map(([n, v]) => `<div class="hs-card glass" data-agent="${S.esc(n)}"><div class="hs-h">${ballOf(n, 26)}<b>${S.esc(title(n))}</b><span class="grow"></span><span class="hs-score" style="color:${gradeColor(v.grade)}">${v.score}</span></div>
        <div class="hs-bar"><i style="width:${v.score}%;background:${gradeColor(v.grade)}"></i></div><ul>${v.why.map((w) => `<li>${S.esc(w)}</li>`).join('')}</ul></div>`).join('')}</div>`;
    snapshots();
  }
  async function snapshots() {
    const el = $('snapshots'); if (!el || typing('snapshots')) return;
    try { V.snaps = await call('/api/snapshots'); } catch (_) { el.innerHTML = ''; return; }
    el.innerHTML = `<div class="glass setbox"><div class="setrow"><div><b>Snapshots</b><div class="sub2">Every agent's config, persona, routines, memory notes and skills, plus Orrery's settings. Never tokens or .env files. One is taken automatically every day and before every restore.</div></div>${isWeb() ? '' : '<button class="b b1 sm" id="sn-take">Take one now</button>'}</div>
      ${V.snaps.slice(0, 12).map((s) => `<div class="setrow"><div><b>${new Date(s.at * 1000).toLocaleString([], { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })}</b> <span class="sub2">${s.auto ? 'automatic' : 'by you'}${s.note ? ' · ' + S.esc(s.note) : ''} · ${s.agents.length} agents · ${s.files} files</span></div>${isWeb() ? '' : `<button class="mini-b" data-snchk="${S.esc(s.name)}">What changed</button><button class="mini-b" data-snres="${S.esc(s.name)}">Restore</button><button class="mini-b" data-sndel="${S.esc(s.name)}">Delete</button>`}</div>`).join('') || '<div class="setrow"><span class="sub2">None yet.</span></div>'}</div>`;
  }
  async function snapChanges(name, restoreAfter) {
    let C; try { C = await call('/api/snapshots/changes?name=' + encodeURIComponent(name)); } catch (e) { return toast('Error: ' + e.message); }
    const body = C.length ? `<p>${restoreAfter ? 'Restoring puts these back the way they were:' : 'Since this snapshot, these changed:'}</p><div class="sn-list">${C.map((c) => `<div><code>${S.esc(c.file)}</code> <span class="sub2">${S.esc(c.state)}</span></div>`).join('')}</div>${restoreAfter ? '<p class="sub2">Orrery takes a snapshot of how things are now first, so you can undo this.</p>' : ''}` : '<p>Nothing changed since this snapshot.</p>';
    const ok = await modal(restoreAfter ? 'Restore this snapshot?' : 'What changed', body, restoreAfter && C.length ? 'Restore' : null);
    if (!ok || !restoreAfter || !C.length) return;
    try { const r = await call('/api/snapshots/restore', { name }); toast(`Restored ${r.restored.length} file(s). ${r.note}`); } catch (e) { toast('Error: ' + e.message); }
    snapshots();
  }

  // ================================================================ Ask Orrery (inside Chat)
  const IDEAS = ['Why did the last routine fail?', 'Who spent the most this week, and on what?', 'Is anything broken right now?', 'Which agent should I check on first?'];
  async function ask(force) {
    if (!V.ask || force) { try { V.ask = await call('/api/ask'); } catch (e) { V.ask = { agent: '', items: [], error: e.message }; } }
    drawAsk();
  }
  function askRow() {
    const list = document.querySelector('#chat .chatlist'); if (!list) return;
    let row = list.querySelector('.askrow');
    if (!row) { list.insertAdjacentHTML('afterbegin', '<button class="crow askrow" data-askmode="1"><span class="memicon">✦</span><span><b>Ask Orrery</b><small>about your agents, costs and runs</small></span></button>'); row = list.querySelector('.askrow'); }
    row.classList.toggle('on', !!V.askMode);
    if (V.askMode) list.querySelectorAll('.crow:not(.askrow).on').forEach((c) => c.classList.remove('on'));
  }
  function drawAsk() {
    askRow();
    const main = document.querySelector('#chat .chatmain'); if (!main || !V.askMode) return;
    const A = V.ask || { items: [] }, keep = $('ask-in') ? $('ask-in').value : '';
    V.drawing = true;
    main.classList.add('askmain');
    main.innerHTML = `<div class="chath"><span class="memicon">✦</span><div><b>Ask Orrery</b><div class="sub2">Answers from your costs, routine runs, errors, health and check-ups, through <select class="sel ask-ag" id="ask-agent"${isDemo() ? ' disabled' : ''}>${state.agents.map((a) => `<option value="${S.esc(a.name)}"${a.name === A.agent ? ' selected' : ''}>${S.esc(a.title)}</option>`).join('')}</select> on your Hermes plan.</div></div><span class="grow"></span>${A.items.length ? '<button class="mini-b" id="ask-clear">Clear</button>' : ''}</div>
      <div class="msgs" id="ask-msgs">${A.items.map((m) => `<div class="msg me"><div class="bub">${S.esc(m.q)}</div></div><div class="msg ${m.ok ? '' : 'err'}"><div class="bub">${md(m.a)}</div><div class="mt">${S.esc(title(m.agent))} · ${m.seconds}s${m.tokens ? ' · ' + fmtTok(m.tokens) + ' tokens' : ''}</div></div>`).join('')
        || `<div class="ask-ideas">${IDEAS.map((q) => `<button class="chip2" data-askq="${S.esc(q)}">${S.esc(q)}</button>`).join('')}</div>`}
        ${V.askBusy ? `<div class="msg me"><div class="bub">${S.esc(V.askBusy)}</div></div><div class="msg"><div class="bub typing"><i></i><i></i><i></i></div><div class="mt">${S.esc(title(A.agent))} is looking through your data…</div></div>` : ''}</div>
      <div class="composer"><textarea class="input" id="ask-in" rows="2" placeholder="Ask about your agents, routines, costs or errors… (Enter to ask)"${V.askBusy || isDemo() ? ' disabled' : ''}></textarea><button class="b b1" id="ask-send"${V.askBusy || isDemo() ? ' disabled' : ''}>Ask</button></div>
      <div class="sub2 chatnote">Read-only: Orrery tells the agent to answer from this data and not to run anything.</div>`;
    V.drawing = false;
    if ($('ask-in')) $('ask-in').value = keep;
    const m = $('ask-msgs'); if (m) m.scrollTop = m.scrollHeight;
  }
  async function sendAsk(q) {
    q = (q || ($('ask-in') && $('ask-in').value) || '').trim(); if (!q || V.askBusy) return;
    V.askMode = true; V.askBusy = q; if ($('ask-in')) $('ask-in').value = ''; drawAsk();
    try { V.ask = await call('/api/ask', { q }); } catch (e) { V.ask = V.ask || { items: [] }; V.ask.items.push({ q, a: e.message, ok: false, agent: V.ask.agent, seconds: 0 }); }
    V.askBusy = false; drawAsk();
  }
  function openAsk(q) {
    V.askMode = true; goView('chat');
    setTimeout(async () => { if (!V.ask) await ask(true); else drawAsk(); if (q) sendAsk(q); }, 150);
  }
  // more.js redraws the chat on its own; put Ask back each time it does
  const chatEl = $('chat');
  if (chatEl && window.MutationObserver) new MutationObserver(() => { if (V.drawing) return; const main = chatEl.querySelector('.chatmain'); if (!chatEl.querySelector('.askrow') || (V.askMode && main && !main.classList.contains('askmain'))) { if (V.askMode) drawAsk(); else askRow(); } }).observe(chatEl, { childList: true });
  document.addEventListener('click', (e) => { const c = e.target.closest && e.target.closest('[data-chat]'); if (c) { V.askMode = false; const m = document.querySelector('#chat .chatmain'); if (m) m.classList.remove('askmain'); } }, true);
  const pill = $('askpill');
  if (pill) pill.addEventListener('submit', (e) => { e.preventDefault(); const v = $('askpill-in').value.trim(); if (!v) return openAsk(); $('askpill-in').value = ''; openAsk(v); });

  // ================================================================ memory tools
  async function memoryTools() {
    const main = document.querySelector('.memmain'); if (!main || !window.OrreryExtra || window.OrreryExtra.X.mem.agent !== '_shared') return;
    try { [V.flags, V.conflicts] = await Promise.all([call('/api/memory/flags'), V.conflicts ? Promise.resolve(V.conflicts) : call('/api/memory/conflicts')]); } catch (_) { return; }
    const box = document.querySelector('.memmain');
    if (!box || box.querySelector('.mconf')) return;
    if (V.conflicts.length) box.insertAdjacentHTML('afterbegin', `<details class="mconf"${V.mconfOpen ? ' open' : ''}><summary>${V.conflicts.length} pair${V.conflicts.length === 1 ? '' : 's'} of facts may disagree</summary>${V.conflicts.map((c) => `<div class="mc-pair"><div><span class="sub2">#${c.a.id}</span> ${S.esc(c.a.text)}</div><div><span class="sub2">#${c.b.id}</span> ${S.esc(c.b.text)}</div><div class="sub2">Differ on: ${c.differs.map(S.esc).join(', ')} <button class="mini-b" data-mflag="${c.a.id}" data-mk="outdated">#${c.a.id} is outdated</button> <button class="mini-b" data-mflag="${c.b.id}" data-mk="outdated">#${c.b.id} is outdated</button></div></div>`).join('')}</details>`);
    // 1.0.1: the Memory page redraws every few seconds; remember whether this was open so it doesn't snap shut
    const mc = box.querySelector('.mconf'); if (mc) mc.addEventListener('toggle', () => { V.mconfOpen = mc.open; });
    const facts = (window.OrreryExtra.X.mem.facts || {}).facts || [];
    box.querySelectorAll('.fact').forEach((row, i) => {
      const f = facts[i]; if (!f || row.querySelector('.fflag')) return;
      const fl = V.flags[String(f.id)];
      row.insertAdjacentHTML('beforeend', `<span class="fflag">${fl ? `<span class="flagged">${S.esc(fl.kind)}${fl.to ? ' → ' + S.esc(title(fl.to)) : ''}</span><button class="mini-b" data-mflag="${f.id}" data-mk="ok">Undo</button>` : `<button class="mini-b" data-mflag="${f.id}" data-mk="wrong">Wrong</button><button class="mini-b" data-mflag="${f.id}" data-mk="outdated">Outdated</button>`}</span>`);
    });
  }
  async function flagFact(id, kind) {
    let note = '';
    if (kind !== 'ok') {
      const ok = await modal(kind === 'wrong' ? 'This fact is wrong' : 'This fact is out of date', `<div class="redit"><p class="sub2">Orrery doesn't edit the team's memory itself. It sends this to Plutarch (your memory agent) as a handoff card, and Plutarch fixes it.</p><label class="fld"><span>What's right now? (optional)</span><textarea class="input" id="mf-note" rows="3"></textarea></label></div>`, 'Send to Plutarch');
      if (!ok) return; note = $('mf-note').value;
    }
    try { await call('/api/memory/flag', { id, kind, note }); toast(kind === 'ok' ? 'Flag removed' : 'Sent to Plutarch as a handoff'); } catch (e) { toast('Error: ' + e.message); }
    if (window.OrreryExtra) await window.OrreryExtra.memory(); memoryTools();
  }

  // ================================================================ inbox
  async function inbox() {
    const el = $('inbox'); if (!el || typing('inbox')) return;
    try { V.inbox = await call('/api/inbox'); } catch (e) { el.innerHTML = `<div class="empty">${S.esc(e.message)}</div>`; return; }
    const only = V.inboxOnly, L = (V.inbox || []).filter((c) => !only || !c.answered);
    $('n-inbox').textContent = (V.inbox || []).filter((c) => !c.answered).length || '';
    el.innerHTML = `<div class="chips2" style="margin:4px 0 12px"><button class="chip2${only ? '' : ' on'}" data-inb="all">All</button><button class="chip2${only ? ' on' : ''}" data-inb="open">Not answered</button></div>
      ${L.map((c, i) => `<div class="inb glass${c.answered ? '' : ' open'}">${ballOf(c.agent, 30)}<div class="inb-m"><div class="inb-h"><b>${S.esc(c.title)}</b><span class="sub2">${S.esc(c.where)} · ${ago(c.at)}</span>${c.answered ? '<span class="ok">answered</span>' : '<span class="pa">waiting</span>'}</div>
        <div class="inb-t">${S.esc(c.message)}</div>${c.reply ? `<div class="inb-r"><span class="sub2">${S.esc(c.title)}:</span> ${S.esc(c.reply)}</div>` : ''}
        ${isDemo() ? '' : `<div class="inb-a"><input class="input small" data-inbtext="${i}" maxlength="1900" placeholder="Reply as ${S.esc(c.title)}…"><button class="mini-b go" data-inbsend="${i}">Send</button><select class="sel" data-inbho="${i}"><option value="">Hand off to…</option>${state.agents.filter((a) => a.name !== c.agent && a.name !== 'lenore').map((a) => `<option value="${S.esc(a.name)}">${S.esc(a.title)}</option>`).join('')}</select></div>`}</div></div>`).join('') || '<div class="empty">No messages in the last 3 days.</div>'}`;
    el.dataset.list = '1'; V.inboxList = L;
  }

  // ================================================================ display board (lives on GitHub Pages; share settings here)
  const BOARD = 'https://apojidelegraphics.github.io/Orrery/app/display.html';
  async function displaySettings() {
    const el = $('settings-display'); if (!el) return;
    if (isWeb()) { el.innerHTML = ''; return; }
    if (typing('settings-display')) return;
    try { [V.dset, state.phone] = await Promise.all([call('/api/display/settings'), state.phone ? Promise.resolve(state.phone) : call('/api/phone').catch(() => null)]); } catch (_) { return; }
    const s = V.dset, ph = state.phone || {};
    const link = s.shared && ph.url ? `${BOARD}#server=${encodeURIComponent(ph.url)}&dk=${encodeURIComponent(s.key)}` : '';
    let qr = ''; if (link && window.qrcode) { try { const q = window.qrcode(0, 'M'); q.addData(link); q.make(); qr = q.createSvgTag({ cellSize: 4, margin: 2, scalable: true }); } catch (_) {} }
    el.innerHTML = `<div class="lh" style="margin:22px 4px 8px">Display board</div><div class="glass setbox">
      <div class="setrow"><div><b>Company board on the web</b><div class="sub2">A live, read-only board with your orbit, today's numbers, what's coming up and what just ran. It opens from GitHub Pages on any TV, second screen or teammate's computer that's on your Tailscale. The link can only read the board: no controls, chats, memory, personas, logs or settings.</div></div><label class="tog only"><input type="checkbox" id="ds-on"${s.shared ? ' checked' : ''}><span></span></label></div>
      <div class="setrow"><span>Name on the board</span><input class="input sm" id="ds-title" maxlength="40" value="${S.esc(s.title)}" style="max-width:220px"><label><input type="checkbox" id="ds-costs"${s.show_costs ? ' checked' : ''}> Show costs</label><span class="grow"></span><button class="b b1 sm" id="ds-save">Save</button></div>
      ${s.shared ? (link ? `<div class="setrow ds-link">${qr ? `<div class="ds-qr">${qr}</div>` : ''}<div style="min-width:0"><code class="pp-topic">${S.esc(link)}</code><div class="btns" style="justify-content:flex-start"><button class="b b1 sm" data-open="${S.esc(link)}">Open the board</button><button class="mini-b" id="ds-copy">Copy link</button><button class="mini-b" id="ds-new">New link (the old one stops working)</button></div></div></div>` : '<div class="setrow"><span class="sub2">Turn on Phone → Share first, so the board can reach this computer over Tailscale.</span></div>') : ''}</div>`;
    el.dataset.link = link;
  }

  // ================================================================ settings: About goes last
  function aboutLast() {
    const about = document.querySelector('#settings .about'), view = $('view-settings');
    if (!about || !view) return;
    let slot = $('about-slot'); if (!slot) { slot = document.createElement('div'); slot.id = 'about-slot'; view.appendChild(slot); }
    const note = about.nextElementSibling && /Changes save/.test(about.nextElementSibling.textContent) ? about.nextElementSibling : null;
    slot.textContent = ''; slot.appendChild(about); if (note) slot.appendChild(note);
  }

  // ================================================================ wiring
  document.addEventListener('click', async (e) => {
    const t = e.target.closest && e.target.closest('button, [data-hs]'); if (!t) return;
    if (t.id === 'ch-add') return addChain();
    if (t.dataset.chrm) { if (await modal('Remove this chain?', '<p>The second routine gets its own schedule back.</p>', 'Remove')) { await call('/api/chains/remove', { id: t.dataset.chrm }).catch((er) => toast(er.message)); chains(); loadView('routines'); } return; }
    if (t.id === 'sn-take') { await call('/api/snapshots', { note: '' }).then(() => toast('Snapshot taken')).catch((er) => toast(er.message)); return snapshots(); }
    if (t.dataset.snchk) return snapChanges(t.dataset.snchk, false);
    if (t.dataset.snres) return snapChanges(t.dataset.snres, true);
    if (t.dataset.sndel) { if (await modal('Delete this snapshot?', '<p>It can’t be brought back.</p>', 'Delete')) { await call('/api/snapshots/delete', { name: t.dataset.sndel }).catch((er) => toast(er.message)); snapshots(); } return; }
    if (t.id === 'ask-send') return sendAsk();
    if (t.dataset.askq) return sendAsk(t.dataset.askq);
    if (t.id === 'ask-clear') { V.ask = await call('/api/ask/clear', {}); return drawAsk(); }
    if (t.dataset.mflag) return flagFact(+t.dataset.mflag, t.dataset.mk);
    if (t.dataset.inb) { V.inboxOnly = t.dataset.inb === 'open'; return inbox(); }
    if (t.dataset.inbsend !== undefined) {
      const c = V.inboxList[+t.dataset.inbsend], inp = document.querySelector(`[data-inbtext="${t.dataset.inbsend}"]`), text = inp && inp.value.trim(); if (!c || !text) return;
      if (!(await modal(`Send as ${c.title}?`, `<p>This posts in <b>${S.esc(c.where)}</b> as ${S.esc(c.title)}'s bot:</p><blockquote>${S.esc(text)}</blockquote>`, 'Send'))) return;
      try { await call('/api/inbox/reply', { agent: c.agent, platform: c.platform, chat_id: c.chat_id, thread_id: c.thread_id, text }); toast('Sent'); inp.value = ''; } catch (er) { toast('Error: ' + er.message); } return inbox();
    }
    if (t.dataset.agent && t.closest('.hs-card')) return select(t.dataset.agent);
    if (t.id === 'ds-save' || t.id === 'ds-new') { try { await call('/api/display/settings', t.id === 'ds-new' ? { new_key: true } : { shared: $('ds-on').checked, title: $('ds-title').value, show_costs: $('ds-costs').checked }); toast(t.id === 'ds-new' ? 'New link made; the old one stopped working' : 'Saved'); } catch (er) { toast(er.message); } document.activeElement.blur(); return displaySettings(); }
    if (t.id === 'ds-copy') { const l = $('settings-display').dataset.link; if (l && navigator.clipboard) navigator.clipboard.writeText(l).then(() => toast('Copied')); return; }
    if (t.dataset.askmode) { V.askMode = true; return ask(); }
  });
  document.addEventListener('change', async (e) => {
    const t = e.target;
    if (t.id === 'ask-agent') { try { V.ask = await call('/api/ask', { agent: t.value }); toast('Ask Orrery now uses ' + title(t.value)); } catch (er) { toast(er.message); } t.blur(); return; }
    if (t.dataset && t.dataset.inbho && t.value) {
      const c = V.inboxList[+t.dataset.inbho];
      try { await call('/api/inbox/handoff', { agent: c.agent, to: t.value, message: c.message, where: c.where }); toast('Handed off to ' + title(t.value)); } catch (er) { toast('Error: ' + er.message); }
      t.value = ''; t.blur();
    }
  });
  document.addEventListener('keydown', (e) => { if (e.target.id === 'ask-in' && e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendAsk(); } });

  const _load = loadView;
  loadView = async function (v) {   // eslint-disable-line no-global-assign
    await _load(v);
    if (v === 'routines') { tidyRoutineButtons(); chains(); }
    if (v === 'health') healthMore();
    if (v === 'chat') { if (V.askMode) ask(); else askRow(); }
    if (v === 'inbox') inbox();
    if (v === 'settings') { displaySettings(); aboutLast(); }
    if (v === 'memory') setTimeout(memoryTools, 400);
  };
  const _rr = renderRoutines;
  renderRoutines = function () { _rr(); tidyRoutineButtons(); };   // eslint-disable-line no-global-assign
  const _rs = renderSettings;
  renderSettings = function () { _rs(); aboutLast(); };   // eslint-disable-line no-global-assign
  const _dx = renderDrawerExtras;
  renderDrawerExtras = async function (a) {   // eslint-disable-line no-global-assign
    await _dx(a);
    try { V.scores = V.scores || await call('/api/health-scores'); } catch (_) { return; }
    try {
      const m = (await call('/api/models?agent=' + encodeURIComponent(a.name))).agents[a.name] || {};
      let row = $('rp-model'); if (!row) { $('rp-live').insertAdjacentHTML('afterend', '<div class="rp-model" id="rp-model"></div>'); row = $('rp-model'); }
      row.innerHTML = `<span>Model</span><button class="mtag-big" data-model="${S.esc(a.name)}">◇ ${S.esc(m.model || 'default')}${m.provider ? ` <span class="sub2">${S.esc(m.provider)}</span>` : ''} <span class="sub2">Change</span></button>`;
    } catch (_) {}
    const s = V.scores[a.name], box = $('rp-today');
    if (s && box && !box.querySelector('[data-hs]')) box.insertAdjacentHTML('beforeend', `<span>Health</span><span data-hs title="${S.esc(s.why.join(' · '))}" style="color:${gradeColor(s.grade)}">${s.score} · ${S.esc(s.why[0])}</span>`);
  };
  call('/api/inbox').then((L) => { const n = L.filter((c) => !c.answered).length; if ($('n-inbox')) $('n-inbox').textContent = n || ''; }).catch(() => {});
  window.OrreryV11 = { V, ask, openAsk, inbox, chains, healthMore, displaySettings };
})();
