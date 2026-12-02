'use strict';
const { contextBridge, ipcRenderer, webUtils } = require('electron');
const invoke = (channel, ...args) => ipcRenderer.invoke(channel, ...args);
const dropListeners = new Set();
// Read native File objects here, before crossing contextBridge. Only plain data crosses worlds.
window.addEventListener('drop', async event => {
  event.preventDefault();
  let response;
  try {
    const paths = Array.from(event.dataTransfer?.files || [], file => webUtils.getPathForFile(file)).filter(Boolean);
    response = paths.length ? await invoke('files:drop', paths) :
      { ok: false, message: '请从文件资源管理器拖入本地文件；网页图片请先保存到电脑。' };
  } catch {
    response = { ok: false, message: '没有读到本地文件，请重新拖入或使用“点击添加”。' };
  }
  for (const listener of dropListeners) listener(response);
});
contextBridge.exposeInMainWorld('desk', {
  chooseFiles: () => invoke('files:choose'),
  onDropped: callback => { dropListeners.add(callback); return () => dropListeners.delete(callback); },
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

