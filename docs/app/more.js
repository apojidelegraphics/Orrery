/* Orrery 0.8: Chat, routine editor, cost by agent and routine, check-ups, Nexus account, notifications, templates.
   Uses helpers from app.js ($, S, call, toast, modal, state, refresh, ballStyle, fmtTok, select). */
(function () {
  const M = { chat: { agent: null, busy: false, data: null }, costs: null, checks: null, account: null, notif: null, templates: null };
  const money = (v) => (v ? '$' + (v < 1 ? Number(v).toFixed(3) : Number(v).toFixed(2)) : '—');
  const cap = (n) => (n ? n[0].toUpperCase() + n.slice(1) : '');
  const isWeb = () => !!(state.coreInfo && state.coreInfo.web);
  const isDemo = () => !!(state.coreInfo && state.coreInfo.core === 'demo');

  // ================================================================ chat
  async function chat() {
    const A = state.agents;
    if (!M.chat.agent && A.length) M.chat.agent = A[0].name;
    if (M.chat.agent && !M.chat.busy) { try { M.chat.data = await call('/api/chat?agent=' + encodeURIComponent(M.chat.agent)); } catch (_) { M.chat.data = { messages: [] }; } }
    drawChat();
  }
  function drawChat() {
    const box = $('chat'); if (!box) return;
    const A = state.agents, cur = A.find((a) => a.name === M.chat.agent), msgs = (M.chat.data && M.chat.data.messages) || [];
    const keep = $('chat-in') ? $('chat-in').value : '';
    box.innerHTML = `<div class="chatwrap">
      <div class="chatlist glass">${A.map((a, i) => `<button class="crow${a.name === M.chat.agent ? ' on' : ''}" data-chat="${S.esc(a.name)}"><span class="ball" style="width:26px;height:26px;${ballStyle(i)}"></span><span><b>${S.esc(a.title)}</b><small>${S.esc(a.role || a.status.text || '')}</small></span></button>`).join('')}</div>
      <div class="chatmain glass">
        <div class="chath">${cur ? `<span class="ball" style="width:30px;height:30px;${ballStyle(A.indexOf(cur))}"></span><div><b>${S.esc(cur.title)}</b><div class="sub2">${S.esc(cur.status.text || '')}</div></div><span class="grow"></span><button class="mini-b" id="chat-clear">New conversation</button>` : ''}</div>
        <div class="msgs" id="msgs">${msgs.map((m) => `<div class="msg ${m.role === 'you' ? 'me' : m.ok === false ? 'err' : ''}"><div class="bub">${fmtMsg(m.text)}</div><div class="mt">${new Date(m.at * 1000).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}${m.seconds ? ' · ' + m.seconds + 's' : ''}${m.tokens ? ' · ' + fmtTok(m.tokens) + ' tokens' : ''}${m.cost ? ' · ' + money(m.cost) : ''}</div></div>`).join('') || `<div class="empty">Say hi to ${S.esc(cur ? cur.title : 'an agent')}. It answers with its own tools and memory, and remembers this conversation.</div>`}
          ${M.chat.busy ? `<div class="msg"><div class="bub typing"><i></i><i></i><i></i></div><div class="mt">${S.esc(cur ? cur.title : '')} is working on it…</div></div>` : ''}</div>
        <div class="composer"><textarea class="input" id="chat-in" rows="2" placeholder="Message ${S.esc(cur ? cur.title : '')}… (Enter to send, Shift+Enter for a new line)"${M.chat.busy || isDemo() ? ' disabled' : ''}></textarea><button class="b b1" id="chat-send"${M.chat.busy || isDemo() ? ' disabled' : ''}>Send</button></div>
        <div class="sub2 chatnote">Runs through Hermes' one-shot mode on your computer, so the agent won't stop to ask before it runs a command. Messages stay on this computer.</div>
      </div></div>`;
    if ($('chat-in')) $('chat-in').value = keep;
    const ms = $('msgs'); if (ms) ms.scrollTop = ms.scrollHeight;
  }
  function fmtMsg(t) {
    let h = S.esc(t || '');
    h = h.replace(/```([\s\S]*?)```/g, (_, c) => `<pre>${c.replace(/^\w*\n/, '')}</pre>`).replace(/`([^`\n]+)`/g, '<code>$1</code>')
      .replace(/\*\*([^*\n]+)\*\*/g, '<b>$1</b>').replace(/(https:\/\/[^\s<]+)/g, '<a data-open="$1">$1</a>');
    return h.replace(/\n/g, '<br>');
  }
  async function sendChat() {
    const t = $('chat-in').value.trim(); if (!t || M.chat.busy) return;
    const ag = M.chat.agent;
    M.chat.busy = true; M.chat.data = M.chat.data || { messages: [] };
    M.chat.data.messages.push({ role: 'you', text: t, at: Date.now() / 1000 }); $('chat-in').value = ''; drawChat();
    try { const r = await call('/api/chat/send', { agent: ag, text: t }); if (M.chat.agent === ag) M.chat.data = r; }
    catch (e) { M.chat.data.messages.push({ role: 'agent', text: e.message, ok: false, at: Date.now() / 1000 }); }
    M.chat.busy = false; drawChat(); setTimeout(() => $('chat-in') && $('chat-in').focus(), 30);
  }

  // ================================================================ routine editor
  async function editRoutine(agent, id) {
    let r = { agent: agent || (state.agents[0] || {}).name, id: '', name: '', schedule: '', prompt: '', deliver: '', presets: [] };
    if (id) { try { r = await call(`/api/routine/get?agent=${encodeURIComponent(agent)}&id=${encodeURIComponent(id)}`); } catch (e) { return toast('Error: ' + e.message); } }
    const presets = r.presets && r.presets.length ? r.presets : [['every 30m', 'Every 30 minutes'], ['every 1h', 'Every hour'], ['0 9 * * *', 'Every day at 9:00'], ['0 8 * * 1-5', 'Weekdays at 8:00'], ['0 21 * * *', 'Every evening at 21:00']];
    const body = `<div class="redit">
      ${id ? `<p class="sub2">${S.esc(cap(r.agent))} · <code>${S.esc(r.id)}</code>${r.script ? ' · runs the script <code>' + S.esc(r.script) + '</code> first' : ''}</p>` : `<label class="fld"><span>Agent</span><select class="sel" id="re-agent">${state.agents.map((a) => `<option value="${S.esc(a.name)}"${a.name === r.agent ? ' selected' : ''}>${S.esc(a.title)}</option>`).join('')}</select></label>`}
      <label class="fld"><span>Name</span><input class="input" id="re-name" maxlength="80" value="${S.esc(r.name)}" placeholder="e.g. Morning brief"></label>
      <label class="fld"><span>When it runs</span><input class="input" id="re-sched" value="${S.esc(r.schedule)}" placeholder="every 1h, 30m, or a cron line like 0 9 * * *"><span class="chips2">${presets.map(([v, t]) => `<button class="chip2" data-sched="${S.esc(v)}">${S.esc(t)}</button>`).join('')}</span></label>
      <label class="fld"><span>What it should do</span><textarea class="input" id="re-prompt" rows="9" placeholder="Self-contained instructions: what to check, what to write, where to put it.">${S.esc(r.prompt)}</textarea></label>
      <label class="fld"><span>Send the result to <i>(optional)</i></span><input class="input" id="re-deliver" value="${S.esc(r.deliver)}" placeholder="origin, local, discord, telegram, or platform:chat_id"></label>
      ${id ? '<button class="linkb danger" id="re-del">Delete this routine</button>' : ''}</div>`;
    const done = modal(id ? `Edit “${r.name || r.id}”` : 'New routine', body, id ? 'Save routine' : 'Create routine');
    const ok = await done; if (!ok) return;
    const v = (k) => ($(k) ? $(k).value : '');
    const payload = { agent: id ? r.agent : v('re-agent'), id: r.id, name: v('re-name'), schedule: v('re-sched'), prompt: v('re-prompt'), deliver: v('re-deliver') };
    try { const res = await call(id ? '/api/routine/edit' : '/api/routine/create', payload); toast(res.message || 'Saved'); }
    catch (e) { toast('Error: ' + e.message); }
    state.routines = await call('/api/routines').catch(() => state.routines); renderRoutines();
  }

  // ================================================================ costs
  async function costs() {
    try { M.costs = await call('/api/costs?days=7'); } catch (_) { M.costs = null; }
    const box = $('costs'); if (!box || !M.costs) return;
    const C = M.costs, t = C.total, diff = t.prev_cost ? Math.round(((t.cost - t.prev_cost) / t.prev_cost) * 100) : null;
    const maxA = Math.max(0.0001, ...C.agents.map((a) => a.cost || a.tokens / 1e6));
    box.innerHTML = `<div class="lim-h" style="margin-top:22px"><span>Cost, last 7 days</span><span class="muted">${money(t.cost)} · ${fmtTok(t.tokens)} tokens${diff != null ? ` · <span class="${diff > 0 ? 'pa' : 'ok'}">${diff > 0 ? '+' : ''}${diff}% vs the week before</span>` : ''}</span></div>
      <div class="twocol"><div class="tablewrap glass" style="margin:0"><table><tr><th>Agent</th><th>Cost</th><th>Tokens</th><th>From routines</th></tr>${C.agents.map((a) => { const i = state.agents.findIndex((x) => x.name === a.agent), c = S.colors(Math.max(0, i))[1]; return `<tr><td><b>${S.esc(cap(a.agent))}</b><div class="hbar"><i style="width:${((a.cost || a.tokens / 1e6) / maxA) * 100}%;background:${c}"></i></div></td><td>${money(a.cost)}</td><td>${fmtTok(a.tokens)}</td><td>${a.routine_tokens ? Math.round((a.routine_tokens / Math.max(1, a.tokens)) * 100) + '%' : '—'}</td></tr>`; }).join('') || '<tr><td colspan="4" class="empty">Nothing yet.</td></tr>'}</table></div>
      <div class="tablewrap glass" style="margin:0"><table><tr><th>Routine</th><th>Runs</th><th>Per run</th><th>Total</th></tr>${C.routines.slice(0, 12).map((j) => `<tr><td><b>${S.esc(j.name)}</b><div class="sub2">${S.esc(cap(j.agent))}</div></td><td>${j.runs}</td><td>${fmtTok(j.avg_tokens)}${j.avg_cost ? '<div class="sub2">' + money(j.avg_cost) + '</div>' : ''}</td><td>${money(j.cost)}<div class="sub2">${fmtTok(j.tokens)}</div></td></tr>`).join('') || '<tr><td colspan="4" class="empty">No routine runs in the last 7 days.</td></tr>'}</table></div></div>`;
  }

  // ================================================================ your Nexus '28 usage (needs Nexus sign-in)
  async function nexusUse(force) {
    const box = $('nexus-use'); if (!box) return;
    if (!M.nexus || force) { try { M.nexus = await call('/api/nexus-usage' + (force ? '?refresh=1' : '')); } catch (e) { M.nexus = { signed_in: false, error: e.message }; } }
    const U = M.nexus, head = `<div class="lim-h" style="margin-top:26px"><span>Your Nexus '28 usage</span><span class="muted">${U && U.signed_in ? 'last 30 days · ' : ''}<button class="mini-b" id="nx-refresh" title="Ask Nexus again">↻</button></span></div>`;
    if (!U || !U.signed_in) { box.innerHTML = head + `<div class="lim-card glass" style="padding:16px 20px"><div class="sub2">${U && U.error ? S.esc(U.error) : (isWeb() ? 'Sign in with your Nexus account on your computer (Settings → Nexus account) to see what you use in Nexus here.' : 'Sign in with your Nexus account in Settings to see what you use in Nexus here: messages, voice, Axiom minutes, streaks and which apps you used.')}</div>${isWeb() ? '' : '<button class="b b2 sm" data-goto="settings" style="margin-top:10px">Open Settings</button>'}</div>`; return; }
    const mins = (s) => s >= 3600 ? (s / 3600).toFixed(1) + ' h' : Math.round(s / 60) + ' min';
    const D = U.daily, maxM = Math.max(1, ...D.map((d) => d.messages + d.voice_s / 60 + d.axiom_s / 60));
    const tile = (k, v, sub) => `<div class="stat glass"><div class="k">${k}</div><div class="v">${v}${sub ? `<small>${sub}</small>` : ''}</div></div>`;
    const maxModel = Math.max(1, ...U.models.map((m) => m.count));
    box.innerHTML = head + (U.stale && U.note ? `<div class="sub2 pa" style="margin:-4px 4px 10px">${S.esc(U.note)}</div>` : '') + `<div class="stats nx-stats">${tile('Messages today', U.today.messages, U.week.messages + ' this week')}${tile('Voice this week', mins(U.week.voice_s), 'today ' + mins(U.today.voice_s))}${tile('Axiom this week', mins(U.week.axiom_s), 'today ' + mins(U.today.axiom_s))}${tile('Streak', U.totals.streak + (U.totals.streak === 1 ? ' day' : ' days'), 'best ' + U.totals.best_streak)}${tile('Points', U.totals.points.toLocaleString(), U.totals.chats.toLocaleString() + ' chats')}</div>
      <div class="twocol" style="margin-top:12px"><div class="chart glass"><h3>Every day, last 30</h3><div class="bars nx-bars">${D.map((d, i) => `<div class="${i === D.length - 1 ? 'now' : ''}${d.active ? '' : ' off'}" style="height:${Math.max(d.active ? 6 : 2, ((d.messages + d.voice_s / 60 + d.axiom_s / 60) / maxM) * 100)}%" title="${d.date} · ${d.messages} messages · voice ${mins(d.voice_s)} · Axiom ${mins(d.axiom_s)}${d.active ? '' : ' · not opened'}"></div>`).join('')}</div><div class="bx"><span>${S.esc(new Date(D[0].date + 'T12:00').toLocaleDateString([], { month: 'short', day: 'numeric' }))}</span><span>${U.week.active_days} of 7 days active</span><span>today</span></div></div>
      <div class="chart glass"><h3>Messages by model</h3>${U.models.length ? U.models.map((m) => `<div class="nx-row"><span>${S.esc(m.name)}</span><b>${m.count.toLocaleString()}</b><div class="hbar"><i style="width:${(m.count / maxModel) * 100}%;background:var(--gold)"></i></div></div>`).join('') : '<div class="sub2">No chats counted yet.</div>'}
      <h3 style="margin-top:14px">Apps you used</h3>${U.apps.length ? U.apps.map((a) => `<div class="nx-row"><span>${S.esc({ desktop: 'Nexus for Mac', phone: 'N28C (phone)', portal: 'Apoji Admin', web: 'Test Run' }[a.source] || a.source)}</span><b>${a.days} ${a.days === 1 ? 'day' : 'days'}</b><div class="sub2" style="grid-column:1/-1">last used ${a.last ? S.esc(new Date(a.last + 'T12:00').toLocaleDateString([], { month: 'short', day: 'numeric' })) : '—'}${a.version && a.version !== a.source ? ' · v' + S.esc(a.version) : ''}</div></div>`).join('') : '<div class="sub2">No app check-ins in the last 30 days.</div>'}</div></div>`;
  }

  // ================================================================ check-ups
  async function checkups(force) {
    const box = $('checkups'); if (!box) return;
    if (force) box.innerHTML = '<div class="sub2" style="padding:14px">Checking…</div>';
    try { M.checks = await call('/api/checkups' + (force ? '?force=1' : '')); } catch (e) { box.innerHTML = `<div class="sub2" style="padding:14px">${S.esc(e.message)}</div>`; return; }
    const P = M.checks;
    $('n-health').textContent = P.filter((p) => p.level === 'error').length || '';
    box.innerHTML = P.length ? P.map((p, k) => `<div class="cu ${p.level}"><span class="ic">${p.level === 'error' ? '✗' : '!'}</span><div><b>${S.esc(p.title)}</b><div class="sub2">${S.esc(p.detail)}</div>
        ${p.fix && p.fix.action === 'repoint_path' && p.fix.args.choices && p.fix.args.choices.length ? `<div class="inrow" style="margin-top:8px"><select class="sel" id="cu-pick-${k}">${p.fix.args.choices.map((c) => `<option>${S.esc(c)}</option>`).join('')}</select></div>` : ''}</div>
        ${p.fix && !(isWeb() && ['repoint_path', 'download_icloud', 'open_fda'].includes(p.fix.action)) ? `<button class="b b1 sm" data-fix="${k}">${S.esc(p.fix.label)}</button>` : ''}</div>`).join('')
      : '<div class="cu ok"><span class="ic">✓</span><div><b>All clear</b><div class="sub2">No problems found. Orrery checks again every 15 minutes and tells you when something breaks.</div></div></div>';
  }
  async function fix(k) {
    const p = M.checks[k]; if (!p || !p.fix) return;
    const args = Object.assign({}, p.fix.args || {});
    if (p.fix.action === 'repoint_path') { const s = $('cu-pick-' + k); args.new = s ? s.value : ''; if (!args.new || !(await modal('Change this folder?', `<p><code>${S.esc(args.key)}</code> will point to <code>${S.esc(args.new)}</code> for every agent that used the old folder. Restart your agents afterwards.</p>`, 'Change it'))) return; }
    toast('Fixing…');
    try { const r = await call('/api/checkups/fix', { action: p.fix.action, args }); if (r.open) window.orrery.open(r.open); toast(r.message || 'Done'); } catch (e) { toast('Error: ' + e.message); }
    checkups(true);
  }

  // ================================================================ settings: account + notifications
  async function settingsExtra() {
    const box = $('settings-more'); if (!box) return;
    if (isWeb()) { box.innerHTML = ''; return; }
    const fresh = M.accAt && Date.now() - M.accAt < 60e3;
    const [acc, np] = fresh ? [M.account, M.notif] : await Promise.all([call('/api/account').catch(() => null), call('/api/notifications').catch(() => null)]);
    M.account = acc; M.notif = np; if (!fresh) M.accAt = Date.now();
    const a = acc || { signed_in: false };
    const tog = (k, t, d) => `<label class="tog"><input type="checkbox" data-np="${k}"${np && np[k] ? ' checked' : ''}><span></span><div><b>${t}</b><div class="sub2">${d}</div></div></label>`;
    box.innerHTML = `
      <div class="sset glass"><h3>Nexus account</h3><p>Sign in with the account you use for Nexus '28. Your rings, roles, statuses and templates can then follow you to another computer, and your phone can connect by signing in.</p>
      ${a.signed_in ? `<div class="acct"><div class="av" data-initial="${S.esc((a.nickname || a.username || a.email || '?')[0].toUpperCase())}">${a.avatar_url ? `<img src="${S.esc(a.avatar_url)}" alt="">` : S.esc((a.nickname || a.username || a.email || '?')[0].toUpperCase())}</div><div><b>${S.esc(a.nickname || a.username || a.email)}</b><div class="sub2">${S.esc(a.email || '')}${a.synced_at ? ' · last synced ' + new Date(a.synced_at).toLocaleString([], { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }) + (a.synced_from ? ' from ' + S.esc(a.synced_from) : '') : ''}</div></div><span class="grow"></span><button class="mini-b" id="acc-out">Sign out</button></div>
        ${a.sync_ready === false ? `<p class="pa" style="margin-top:10px">${S.esc(a.sync_error || 'Sync isn’t ready on the Nexus server yet.')}</p>` : `<div class="btns" style="justify-content:flex-start;max-width:520px"><button class="b b2 sm" id="acc-push">Upload this computer’s settings</button><button class="b b2 sm" id="acc-pull">Download to this computer</button></div>
        <label class="tog" style="margin-top:12px"><input type="checkbox" id="acc-phone"${a.phone_signin ? ' checked' : ''}><span></span><div><b>Let my phone connect by signing in</b><div class="sub2">Saves your Tailscale address and Orrery key in your account (only you can read it). Needs Phone sharing on.</div></div></label>`}`
      : `<div class="acctform"><input class="input small" id="acc-email" type="email" placeholder="Email" autocomplete="username"><input class="input small" id="acc-pass" type="password" placeholder="Password" autocomplete="current-password"><button class="b b1 sm" id="acc-in">Sign in</button></div><div class="sub2" style="margin-top:8px">No Nexus account? <a data-open="${S.esc(a.signup_url || 'https://apojidelegraphics.github.io/Nexus-28/try/')}">Make one in Test Run</a>. Your password goes only to Nexus.</div>`}</div>
      <div class="sset glass"><h3>Notifications</h3><p>Orrery tells you when something happens, even with its window closed (it keeps running in the menu bar).</p>
        <div class="togs">${tog('routine_done', 'A routine finishes', 'With how many tokens it used')}${tog('routine_failed', 'A routine fails', '')}${tog('gateway', 'The gateway stops or comes back', '')}${tog('handoffs', 'A handoff is waiting for you', '')}${tog('health', 'A check-up finds a new problem', '')}${tog('menubar', 'Keep Orrery in the menu bar', 'Quick statuses, who’s working, chat. Closing the window keeps it running.')}</div>
        <div class="frow"><span>Quiet hours</span><span class="inrow"><label class="chk"><input type="checkbox" data-nq="on"${np && np.quiet && np.quiet.on ? ' checked' : ''}> on</label><input class="input small" type="time" data-nq="start" value="${S.esc(np ? np.quiet.start : '22:00')}" style="width:120px"> to <input class="input small" type="time" data-nq="end" value="${S.esc(np ? np.quiet.end : '07:00')}" style="width:120px"></span></div>
        <div class="btns" style="justify-content:flex-start"><button class="b b2 sm" id="np-test">Send a test notification</button></div></div>`;
  }
  async function saveNotif() {
    const body = { quiet: {} };
    document.querySelectorAll('[data-np]').forEach((el) => { body[el.dataset.np] = el.checked; });
    document.querySelectorAll('[data-nq]').forEach((el) => { body.quiet[el.dataset.nq] = el.type === 'checkbox' ? el.checked : el.value; });
    try { M.notif = await call('/api/notifications', body); M.accAt = Date.now(); toast('Saved'); } catch (e) { toast('Error: ' + e.message); }
  }

  // ================================================================ templates
  async function templates() { try { M.templates = await call('/api/templates'); } catch (_) { M.templates = []; } return M.templates; }
  async function saveTemplate(agent) {
    const a = state.agents.find((x) => x.name === agent); if (!a) return;
    const ok = await modal(`Save ${S.esc(a.title)} as a template`, `<p>Saves its role, persona, default statuses and ring, so you can start new agents from it. No tokens or platform settings are saved.</p><input class="input" id="tpl-name" maxlength="40" value="${S.esc(a.role || a.title)}">`, 'Save template');
    if (!ok) return;
    try { await call('/api/templates/save', { agent, name: ($('tpl-name') || {}).value || a.title }); toast('Template saved'); M.templates = null; } catch (e) { toast('Error: ' + e.message); }
  }

  // ================================================================ events
  document.addEventListener('click', async (e) => {
    const t = e.target;
    const c = t.closest('[data-chat]'); if (c) { M.chat.agent = c.dataset.chat; M.chat.data = null; return chat(); }
    if (t.closest('#chat-send')) return sendChat();
    if (t.closest('#chat-clear')) { if (await modal('Start a new conversation?', '<p>Orrery forgets this conversation on this computer and the next message starts a fresh Hermes session.</p>', 'New conversation')) { M.chat.data = await call('/api/chat/clear', { agent: M.chat.agent }); drawChat(); } return; }
    if (t.closest('#rt-new')) return editRoutine();
    const re = t.closest('[data-redit]'); if (re) return editRoutine(re.dataset.agentR, re.dataset.redit);
    const sc = t.closest('[data-sched]'); if (sc && $('re-sched')) { $('re-sched').value = sc.dataset.sched; return; }
    if (t.closest('#re-del')) {
      const agent = (document.querySelector('#md-body code') || {}).textContent, ag = state.routines.find((r) => r.id === agent);
      if (!ag) return;
      $('md-no').click();
      if (!(await modal('Delete this routine?', `<p>“${S.esc(ag.name)}” stops running and is removed from ${S.esc(cap(ag.agent))}. This can’t be undone.</p>`, 'Delete'))) return;
      try { const r = await call('/api/routine/remove', { agent: ag.agent, id: ag.id }); toast(r.message || 'Deleted'); } catch (err) { toast('Error: ' + err.message); }
      state.routines = await call('/api/routines').catch(() => state.routines); renderRoutines(); return;
    }
    if (t.closest('#cu-refresh')) return checkups(true);
    const fx = t.closest('[data-fix]'); if (fx) return fix(+fx.dataset.fix);
    if (t.closest('#acc-in, #acc-out, #acc-push, #acc-pull')) M.accAt = 0;
    if (t.closest('#acc-in')) { try { await call('/api/account/signin', { email: $('acc-email').value, password: $('acc-pass').value }); $('acc-pass').value = ''; toast('Signed in'); } catch (err) { toast(err.message); } return settingsExtra(); }
    if (t.closest('#acc-out')) { await call('/api/account/signout', {}).catch(() => {}); toast('Signed out'); return settingsExtra(); }
    if (t.closest('#nx-refresh')) { toast('Asking Nexus…'); return nexusUse(true); }
    const gt = t.closest('[data-goto]'); if (gt && window.goView) return window.goView(gt.dataset.goto);
    if (t.closest('#acc-push')) { try { await call('/api/account/push', {}); toast('Uploaded to your account'); } catch (err) { toast(err.message); } return settingsExtra(); }
    if (t.closest('#acc-pull')) { if (!(await modal('Download your settings?', '<p>Rings, roles, default statuses, notification settings and templates from your account replace the ones on this computer.</p>', 'Download'))) return; try { await call('/api/account/pull', {}); toast('Downloaded'); refresh(); } catch (err) { toast(err.message); } return settingsExtra(); }
    if (t.closest('#np-test')) { if (window.orrery.notify) window.orrery.notify('Orrery', 'Notifications are working. ✓'); return; }
    const st = t.closest('[data-tpl-save]'); if (st) return saveTemplate(st.dataset.tplSave);
  });
  document.addEventListener('change', async (e) => {
    const t = e.target;
    if (t.closest('[data-np]') || t.closest('[data-nq]')) return saveNotif();
    if (t.id === 'ph-widget') { try { state.phone = await call('/api/phone/widget', { on: t.checked }); toast(t.checked ? 'Your iPhone widget can read the summary now' : 'Widget summary turned off'); } catch (err) { t.checked = !t.checked; toast(err.message); } return; }
    if (t.id === 'acc-phone') { M.accAt = 0; try { await call('/api/account/phone', { on: t.checked }); toast(t.checked ? 'Your phone can now connect by signing in' : 'Phone sign-in turned off'); } catch (err) { t.checked = !t.checked; toast(err.message); } return settingsExtra(); }
  });
  document.addEventListener('keydown', (e) => {
    if (e.target.id === 'chat-in' && e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendChat(); }
    if (e.target.id === 'acc-pass' && e.key === 'Enter') $('acc-in').click();
  });
  // a profile picture that can't load shows the first letter instead
  document.addEventListener('error', (e) => { const im = e.target; if (im && im.tagName === 'IMG' && im.closest('.av')) { const av = im.closest('.av'); av.textContent = (av.dataset.initial || '?'); } }, true);
  window.OrreryMore = { chat, costs, nexusUse, checkups, settingsExtra, editRoutine, templates, M, openChat: (n) => { M.chat.agent = n; M.chat.data = null; } };
})();
