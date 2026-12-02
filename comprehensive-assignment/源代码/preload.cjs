'use strict';
const { contextBridge, ipcRenderer, webUtils } = require('electron');
const invoke = (channel, ...args) => ipcRenderer.invoke(channel, ...args);
contextBridge.exposeInMainWorld('desk', {
  chooseFiles: () => invoke('files:choose'),
  dropFiles: files => invoke('files:drop', Array.from(files, file => webUtils.getPathForFile(file))),
  folder: () => invoke('output:choose'),
  start: data => invoke('jobs:start', data),
  cancel: () => invoke('jobs:cancel'),
  reveal: id => invoke('result:reveal', id),
  exportReport: () => invoke('report:save'),
  onProgress: callback => {
    const listener = (_, value) => callback(value);
    ipcRenderer.on('jobs:progress', listener);
    return () => ipcRenderer.removeListener('jobs:progress', listener);
  }
});


contextBridge.exposeInMainWorld('queueFiles', { release: ids => invoke('files:release', ids) });

