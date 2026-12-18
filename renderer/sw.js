/* Orrery phone app: shows the notifications your computer sends (Web Push, encrypted for this phone only).
   Nothing is cached or read here except the message to show. */
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (e) => e.waitUntil(self.clients.claim()));
self.addEventListener('push', (e) => {
  let d = {};
  try { d = e.data ? e.data.json() : {}; } catch (_) { d = { title: 'Orrery', body: e.data ? e.data.text() : '' }; }
  e.waitUntil(self.registration.showNotification(d.title || 'Orrery', {
    body: d.body || '', tag: d.tag || 'orrery', icon: 'icon.png', badge: 'icon.png', data: { url: d.url || './' },
  }));
});
self.addEventListener('notificationclick', (e) => {
  e.notification.close();
  const url = new URL((e.notification.data && e.notification.data.url) || './', self.registration.scope).href;
  e.waitUntil(self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then((wins) => {
    for (const w of wins) { if ('focus' in w) { w.postMessage({ type: 'goto', url }); return w.focus(); } }
    return self.clients.openWindow(url);
  }));
});
