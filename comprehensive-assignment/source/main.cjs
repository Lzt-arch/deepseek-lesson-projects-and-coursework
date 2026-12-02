'use strict';
const { app, BrowserWindow, ipcMain, dialog, shell, nativeImage } = require('electron');
const fs = require('node:fs/promises');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const { Worker } = require('node:worker_threads');
const { TOOLS, LIMITS, inspectFile, validateOptions, error } = require('./policy.cjs');

app.setName('简转');
const locked = app.requestSingleInstanceLock();
if (!locked) app.quit();
let window;
let outputFolder = '';
let batch = null;
let closing = false;
const sources = new Map();
const results = new Map();
const history = [];
const uiPath = path.join(__dirname, 'ui', 'index.html');
const uiUrl = pathToFileURL(uiPath).href;

function trust(event) {
  if (!window || event.sender !== window.webContents || event.senderFrame !== window.webContents.mainFrame ||
      event.senderFrame.url !== uiUrl) throw error('请求来源无效。', 'UNTRUSTED_SENDER');
}
function available() {
  if (batch) throw error('正在处理任务，请先等待或取消。');
}
function handle(name, action) {
  ipcMain.handle(name, async (event, ...args) => {
    try { trust(event); return { ok: true, value: await action(...args) }; }
    catch (e) { return { ok: false, message: e.message || '操作失败。' }; }
  });
}
async function addFiles(paths) {
  available();
  if (!Array.isArray(paths) || paths.length > LIMITS.files) throw error('每次最多添加 60 个文件。');
  const accepted = [], rejected = [];
  for (const file of paths) {
    try {
      if (typeof file !== 'string' || file.length > 4096) throw error('文件路径无效。');
      const item = await inspectFile(file);
      if (sources.size >= LIMITS.files) throw error('队列最多保留 60 个文件。');
      if ([...sources.values()].some(s => s.path.toLowerCase() === item.path.toLowerCase())) {
        throw error('文件已在队列中。');
      }
      sources.set(item.id, item);
      accepted.push({ id: item.id, name: item.name, ext: item.ext, size: item.size });
    } catch (e) { rejected.push({ name: typeof file === 'string' ? path.basename(file) : '', message: e.message }); }
  }
  return { accepted, rejected };
}
function emit(data) {
  if (!window?.isDestroyed()) window.webContents.send('jobs:progress', data);
}
async function runOne(tool, items, options, folder, state) {
  const worker = new Worker(path.join(__dirname, 'worker.cjs'), {
    workerData: { tool, items, options, folder, cancelBuffer: state.cancelBuffer },
    resourceLimits: { maxOldGenerationSizeMb: 384 }
  });
  return new Promise(resolve => {
    let settled = false;
    const finish = value => { if (!settled) { settled = true; resolve(value); } };
    worker.once('message', value => finish(value));
    worker.once('error', cause => {
      fs.appendFile(path.join(app.getPath('userData'), '处理诊断.log'),
        new Date().toISOString() + ' ' + tool + '\n' + String(cause.stack || cause) + '\n', 'utf8').catch(()=>{});
      finish({ ok: false, message: '处理组件未能运行，请关闭软件后重新打开；诊断信息已保存。' });
    });
    worker.once('exit', code => { if (!settled) finish({ ok: false, message: '任务未完成，工作线程退出（' + code + '）。' }); });
  });
}
async function processBatch(state, tool, items, options, folder) {
  const groups = TOOLS[tool].merged ? [items] : items.map(item => [item]);
  let done = 0, success = 0, failed = 0;
  const isCancelled = () => Atomics.load(state.flags, 0) === 1;
  for (const group of groups) {
    if (isCancelled()) break;
    emit({ type: 'running', ids: group.map(i => i.id), done, total: groups.length });
    const started = Date.now();
    const result = await runOne(tool, group, options, folder, state);
    if (result.ok) {
      const id = require('node:crypto').randomUUID();
      results.set(id, result.path);
      result.resultId = id;
      result.fileName = path.basename(result.path);
      success++;
      history.push({ input: group.map(i => i.name).join(' + '), task: TOOLS[tool].name,
        output: result.fileName, status: '成功', bytes: result.size, milliseconds: Date.now() - started, note: result.note });
    } else {
      if (!result.cancelled) failed++;
      history.push({ input: group.map(i => i.name).join(' + '), task: TOOLS[tool].name, status: result.cancelled ? '取消' : '失败',
        milliseconds: Date.now() - started, note: result.message });
    }
    if (history.length > 200) history.shift();
    done++;
    emit({ type: 'result', ids: group.map(i => i.id), result, done, total: groups.length });
  }
  batch = null;
  emit({ type: 'finished', done, total: groups.length, success, failed, cancelled: isCancelled() });
  if (closing) app.quit();
}

handle('files:choose', async () => {
  available();
  const response = await dialog.showOpenDialog(window, { properties: ['openFile', 'multiSelections'],
    filters: [{ name: '支持的文件', extensions: ['png','jpg','jpeg','webp','tif','tiff','pdf','csv','json'] }] });
  return response.canceled ? { accepted: [], rejected: [] } : addFiles(response.filePaths);
});
handle('files:drop', addFiles);
handle('files:release', ids => {
  available();
  if (!Array.isArray(ids)) throw error('文件列表无效。');
  for (const id of ids) sources.delete(id);
});
handle('output:choose', async () => {
  available();
  const r = await dialog.showOpenDialog(window, { properties: ['openDirectory', 'createDirectory'],
    ...(outputFolder ? { defaultPath: outputFolder } : {}) });
  if (!r.canceled) outputFolder = await fs.realpath(r.filePaths[0]);
  return outputFolder;
});
handle('jobs:start', async data => {
  available();
  if (!data || !Array.isArray(data.ids) || data.ids.length < 1 || data.ids.length > LIMITS.files ||
      new Set(data.ids).size !== data.ids.length) throw error('请选择 1—60 个文件。');
  const options = validateOptions(data.tool, data.options);
  const items = data.ids.map(id => {
    if (!sources.has(id)) throw error('文件记录已失效，请重新添加。');
    return sources.get(id);
  });
  if (items.some(i => !TOOLS[data.tool].extensions.includes(i.ext))) throw error('请先移除不适用当前任务的文件。');
  if (items.reduce((sum, i) => sum + i.size, 0) > LIMITS.totalBytes) throw error('单批总量超过 512 MB，请分批处理。');
  if (!outputFolder) throw error('请先选择输出文件夹。');
  const stat = await fs.stat(outputFolder);
  if (!stat.isDirectory()) throw error('输出位置已失效，请重新选择。');
  batch = { cancelBuffer: new SharedArrayBuffer(4) };
  batch.flags = new Int32Array(batch.cancelBuffer);
  const current = batch;
  setImmediate(() => processBatch(current, data.tool, items, options, outputFolder).catch(e => {
    batch = null;
    emit({ type: 'fatal', message: e.message || '处理队列失败。' });
  }));
  return true;
});
handle('jobs:cancel', () => { if (batch) Atomics.store(batch.flags, 0, 1); return true; });
handle('result:reveal', id => {
  const file = results.get(id);
  if (!file) throw error('结果记录无效。');
  shell.showItemInFolder(file);
});
handle('report:save', async () => {
  available();
  if (!history.length) throw error('完成任务后可以导出处理清单。');
  const selection = await dialog.showSaveDialog(window, { title: '导出处理清单',
    defaultPath: path.join(outputFolder || app.getPath('documents'), '简转处理清单.json'),
    filters: [{ name: 'JSON', extensions: ['json'] }] });
  if (selection.canceled) return false;
  await fs.writeFile(selection.filePath, JSON.stringify({ app: '简转 1.0.1', records: history }, null, 2), { flag: 'w' });
  return true;
});
app.on('second-instance', () => { if (window) { if (window.isMinimized()) window.restore(); window.show(); window.focus(); } });
app.whenReady().then(() => {
  if (!locked) return;
  window = new BrowserWindow({ title: '简转 · 文件工作台', width: 1240, height: 850, minWidth: 1080, minHeight: 760,
    backgroundColor: '#F4F7F9', icon: path.join(__dirname, 'assets', 'icon.png'),
    webPreferences: { preload: path.join(__dirname, 'preload.cjs'), contextIsolation: true, nodeIntegration: false,
      sandbox: true, webSecurity: true, devTools: !app.isPackaged } });
  window.removeMenu();
  window.webContents.setWindowOpenHandler(() => ({ action: 'deny' }));
  window.webContents.on('will-navigate', (event, url) => { if (url !== uiUrl) event.preventDefault(); });
  window.webContents.session.setPermissionRequestHandler((_, __, callback) => callback(false));
  window.webContents.session.webRequest.onBeforeRequest((details, callback) => {
    callback({ cancel: !details.url.startsWith('file:') && !details.url.startsWith('devtools:') });
  });
  window.on('close', event => {
    if (batch) {
      event.preventDefault();
      if (!closing) {
        const answer = dialog.showMessageBoxSync(window, { type: 'question', buttons: ['继续处理', '取消后退出'],
          message: '当前任务仍在处理', detail: '取消会等待当前处理步骤结束，已经完成的文件保留。', defaultId: 0, cancelId: 0 });
        if (answer === 1) { closing = true; Atomics.store(batch.flags, 0, 1); }
      }
    }
  });
  window.loadFile(uiPath);
});
app.on('window-all-closed', () => app.quit());

