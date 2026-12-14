const { contextBridge, ipcRenderer } = require("electron");

// Keep Node and Electron internals out of the page. The renderer receives
// only the one catalogue-loading operation it needs for offline search.
contextBridge.exposeInMainWorld("gpfDesktop", Object.freeze({
  loadCatalogue: () => ipcRenderer.invoke("gpf:load-catalogue")
}));
