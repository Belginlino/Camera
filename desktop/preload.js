const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('sentinelDesktop', {
  getAppInfo: () => ipcRenderer.invoke('sentinel:get-app-info'),
  restartBackend: () => ipcRenderer.invoke('sentinel:restart-backend'),
  openDataFolder: () => ipcRenderer.invoke('sentinel:open-data-folder'),
});
