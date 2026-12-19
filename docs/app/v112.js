/* Orrery 1.1.2 (phone app): Settings → This phone. Shows which computer it's connected to and the Nexus account
   signed in there, with "Sign out of this phone" (forgets the address and key on this phone only). */
(function () {
  const isWeb = () => !!(state.coreInfo && state.coreInfo.web);
  let acc = null, accAt = 0, busy = false;
  async function draw() {
    const host = document.getElementById('settings-more');
    if (!host || !isWeb() || busy) return;
    if (host.querySelector('#ph-me')) return;
    if (!accAt || Date.now() - accAt > 60e3) {          // fetch once a minute, then draw without waiting (no flicker)
      busy = true;
      try { acc = await call('/api/account').catch(() => null); accAt = Date.now(); } finally { busy = false; }
      return draw();
    }
    const c = (window.orrery.connection && window.orrery.connection()) || {};
    const srv = String(c.server || '').replace(/^https?:\/\//, '');
    const a = acc || {};
    const who = a.signed_in ? S.esc(a.nickname || a.username || a.email || 'Signed in') + (a.email && (a.nickname || a.username) ? ` <span class="sub2">${S.esc(a.email)}</span>` : '')
      : a.expired ? '<span class="pa">Signed in, but the sign-in ran out. Sign in again on your computer.</span>' : '<span class="sub2">Not signed in on your computer</span>';
    host.insertAdjacentHTML('afterbegin', `<div class="sset glass" id="ph-me"><h3>This phone</h3>
      <div class="frow"><span>Connected to</span><code class="pp-topic">${S.esc(srv || '—')}</code></div>
      <div class="frow"><span>Nexus account</span><span>${who}</span></div>
      <p class="sub2" style="margin-top:8px">Signing out forgets your computer's address and key on this phone only. Your computer, agents and other phones aren't changed. To connect again, scan the code in Orrery → Phone or sign in with your Nexus account.</p>
      <div class="btns" style="justify-content:flex-start"><button class="b b2 sm" id="ph-signout">Sign out of this phone</button></div></div>`);
  }
  document.addEventListener('click', async (e) => {
    if (!(e.target.closest && e.target.closest('#ph-signout'))) return;
    if (await modal('Sign out of this phone?', '<p>This phone forgets the connection to your computer. Nothing changes on your computer.</p>', 'Sign out')) {
      window.orrery.forget();
    }
  });
  new MutationObserver(() => { if (state.view === 'settings') draw(); }).observe(document.body, { childList: true, subtree: true });
})();
