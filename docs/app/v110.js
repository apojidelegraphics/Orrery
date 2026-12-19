/* Orrery 1.1.0: What's new. After an update, show what changed once (desktop and phone keep their own "seen").
   Settings → About gets a "What's new" button to see it again. Uses call(), modal(), S and state from app.js. */
(function () {
  const surface = () => (state.coreInfo && state.coreInfo.web ? 'web' : 'app');
  const md = (t) => S.esc(t || '').replace(/`([^`\n]+)`/g, '<code>$1</code>');
  const body = (rels) => `<div class="wn">${rels.map((r) => `<div class="wn-rel"><div class="wn-head"><b>${S.esc(r.version)}</b><span class="sub2">${S.esc(r.date)}</span></div>
    <div class="wn-title">${S.esc(r.title)}</div><ul>${r.items.map((i) => `<li>${md(i)}</li>`).join('')}</ul></div>`).join('')}</div>`;

  async function auto() {
    if (state.coreInfo && state.coreInfo.core === 'demo') return;
    let d; try { d = await call('/api/whatsnew?surface=' + surface()); } catch (_) { return; }
    if (!d.pending || !d.pending.length) return;
    await modal("What's new in Orrery " + d.version, body(d.pending), 'Got it');
    call('/api/whatsnew/seen', { surface: surface() }).catch(() => {});
  }
  async function show() {
    let d; try { d = await call('/api/whatsnew'); } catch (e) { return toast(e.message); }
    await modal("What's new in Orrery", body(d.releases.slice(0, 3)));
  }
  function aboutButton() {
    const about = document.querySelector('#settings .about');
    if (!about || about.querySelector('#wn-open')) return;
    const b = document.createElement('button'); b.className = 'b b2 sm'; b.id = 'wn-open'; b.textContent = "What's new";
    b.style.marginTop = '8px'; about.appendChild(b);
  }
  document.addEventListener('click', (e) => { if (e.target.closest && e.target.closest('#wn-open')) show(); });
  new MutationObserver(aboutButton).observe(document.body, { childList: true, subtree: true });
  let tries = 0;
  const wait = setInterval(() => { if (state.coreInfo || ++tries > 40) { clearInterval(wait); setTimeout(auto, 900); } }, 250);
  window.OrreryWhatsNew = { show, auto };
})();
