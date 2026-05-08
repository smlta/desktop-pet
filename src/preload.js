const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('petApi', {
  moveBy: (dx, dy) => ipcRenderer.invoke('pet:move-by', { dx, dy }),
  moveTo: (x, y) => ipcRenderer.invoke('pet:move-to', { x, y }),
  dragToCursor: (x, y) => ipcRenderer.invoke('pet:drag-to-cursor', { x, y }),
  getBounds: () => ipcRenderer.invoke('pet:get-bounds'),
  setInputLock: (locked) => ipcRenderer.invoke('pet:set-input-lock', locked),
  showMenu: () => ipcRenderer.invoke('pet:show-menu'),
  onSettings: (callback) => {
    ipcRenderer.on('pet:settings', (_event, settings) => callback(settings));
  },
  onRunSpecialNow: (callback) => {
    ipcRenderer.on('pet:run-special-now', () => callback());
  },
  getBrowserWindow: () => ipcRenderer.invoke('system:get-browser-window'),
  nudgeBrowser: (handle, dx, dy) => ipcRenderer.invoke('system:nudge-browser', { handle, dx, dy }),
  tugBrowser: (handle, distance) => ipcRenderer.invoke('system:tug-browser', { handle, distance }),
  pushBrowser: (handle, distance, steps) => ipcRenderer.invoke('system:push-browser', { handle, distance, steps })
});
