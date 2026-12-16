const { contextBridge, ipcRenderer } = require('electron');
contextBridge.exposeInMainWorld('orrery', {
  api: (path, body) => ipcRenderer.invoke('orrery:api', path, body),
  info: () => ipcRenderer.invoke('orrery:info'),
  retry: () => ipcRenderer.invoke('orrery:retry'),
  open: (url) => ipcRenderer.invoke('orrery:open', url),
  onReady: (fn) => ipcRenderer.on('orrery:ready', fn),
  onGoto: (fn) => ipcRenderer.on('orrery:goto', (_e, v) => fn(v)),
  onRefresh: (fn) => ipcRenderer.on('orrery:refresh', fn),
  notify: (title, body) => ipcRenderer.invoke('orrery:notify', title, body),
});
