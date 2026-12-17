const { contextBridge } = require("electron");

contextBridge.exposeInMainWorld("ankaElectron", {
  isElectron: true,
  platform: process.platform,
});
