'use strict';
const { parentPort, workerData } = require('node:worker_threads');
const { convert, publish } = require('./engine.cjs');
const flags = new Int32Array(workerData.cancelBuffer);
const isCancelled = () => Atomics.load(flags, 0) === 1;
(async () => {
  try {
    const result = await convert(workerData.tool, workerData.items, workerData.options, isCancelled);
    const path = await publish(workerData.folder, workerData.items[0].name, result, isCancelled);
    parentPort.postMessage({ ok: true, path, size: result.bytes.length, note: result.note });
  } catch (e) {
    parentPort.postMessage({ ok: false, cancelled: isCancelled(), message: e.message || '处理失败。' });
  }
})();

