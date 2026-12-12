const { contextBridge, ipcRenderer } = require('electron');
contextBridge.exposeInMainWorld('orrery', {
  api: (path, body) => ipcRenderer.invoke('orrery:api', path, body),
  info: () => ipcRenderer.invoke('orrery:info'),
  retry: () => ipcRenderer.invoke('orrery:retry'),
  open: (url) => ipcRenderer.invoke('orrery:open', url),
  onReady: (fn) => ipcRenderer.on('orrery:ready', fn),
});
