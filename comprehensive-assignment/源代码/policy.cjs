'use strict';
const path = require('node:path');
const fs = require('node:fs/promises');
const crypto = require('node:crypto');

const LIMITS = Object.freeze({ files: 60, bytes: 128 * 1024 * 1024, totalBytes: 512 * 1024 * 1024,
  pixels: 32_000_000, pages: 300, rows: 100000, cells: 1000000 });
const IMAGES = ['.png', '.jpg', '.jpeg', '.webp', '.tif', '.tiff'];
const TOOLS = Object.freeze({
  image: { name: '图片转格式', extensions: IMAGES, output: 'png', merged: false },
  imagePdf: { name: '图片合成 PDF', extensions: IMAGES, output: 'pdf', merged: true },
  mergePdf: { name: '合并 PDF', extensions: ['.pdf'], output: 'pdf', merged: true },
  pagesPdf: { name: '提取 PDF 页面', extensions: ['.pdf'], output: 'pdf', merged: false },
  pdfText: { name: 'PDF 提取文字', extensions: ['.pdf'], output: 'txt', merged: false },
  csvJson: { name: 'CSV 转 JSON', extensions: ['.csv'], output: 'json', merged: false },
  jsonCsv: { name: 'JSON 转 CSV', extensions: ['.json'], output: 'csv', merged: false },
  jsonFormat: { name: 'JSON 格式整理', extensions: ['.json'], output: 'json', merged: false }
});
function error(message, code = 'INVALID_INPUT') {
  return Object.assign(new Error(message), { code });
}
function validateOptions(tool, raw = {}) {
  if (!Object.hasOwn(TOOLS, tool)) throw error('请选择有效的处理任务。');
  const format = raw.format ?? 'png';
  const quality = Number(raw.quality ?? 85);
  const maxEdge = Number(raw.maxEdge ?? 0);
  if (!['png', 'jpg', 'webp'].includes(format)) throw error('不支持该输出格式。');
  if (!Number.isInteger(quality) || quality < 40 || quality > 100) throw error('画质应为 40—100 的整数。');
  if (!Number.isInteger(maxEdge) || maxEdge < 0 || maxEdge > 8192 || (maxEdge > 0 && maxEdge < 64)) {
    throw error('最长边应为 0（原尺寸），或 64—8192 像素。');
  }
  const range = String(raw.range ?? '1').trim();
  if (range.length > 400) throw error('页码范围过长。');
  return { format, quality, maxEdge, range };
}
function parsePages(text, total) {
  if (!Number.isInteger(total) || total < 1 || total > LIMITS.pages) throw error('PDF 页数无效或超过 300 页。');
  if (typeof text !== 'string' || text.length > 400 || !text.trim()) throw error('请输入页码，例如 1-3,5。');
  const selected = new Set();
  for (const part of text.split(',')) {
    const match = part.trim().match(/^([1-9]\d*)(?:\s*-\s*([1-9]\d*))?$/);
    if (!match) throw error('页码格式无效，请使用 1-3,5。');
    const first = Number(match[1]), last = Number(match[2] ?? match[1]);
    if (first > last || last > total || !Number.isSafeInteger(last)) throw error('页码超出文档范围或顺序颠倒。');
    for (let page = first; page <= last; page++) selected.add(page - 1);
  }
  return [...selected];
}
function outputBase(name) {
  let base = path.basename(name, path.extname(name)).replace(/[<>:"/\\|?*\u0000-\u001f]/g, '_').replace(/[. ]+$/g, '').trim();
  if (!base) base = '转换结果';
  if (/^(con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\.|$)/i.test(base)) base = '_' + base;
  return Array.from(base).slice(0, 80).join('');
}
async function inspectFile(file) {
  const full = path.resolve(file);
  const original = await fs.lstat(full);
  if (!original.isFile() || original.isSymbolicLink()) throw error('仅接受普通文件，请勿选择快捷方式或链接。');
  if (original.size === 0) throw error('文件为空，无法处理。');
  if (original.size > LIMITS.bytes) throw error('单个文件上限为 128 MB。');
  const real = await fs.realpath(full);
  const ext = path.extname(real).toLowerCase();
  if (!Object.values(TOOLS).some(tool => tool.extensions.includes(ext))) throw error('暂不支持此文件类型。');
  return { id: crypto.randomUUID(), path: real, name: path.basename(real), ext, size: original.size,
    modified: original.mtimeMs };
}
async function readSource(item) {
  const stat = await fs.lstat(item.path);
  if (!stat.isFile() || stat.isSymbolicLink() || stat.size !== item.size || stat.mtimeMs !== item.modified) {
    throw error('原文件已变化，请移除后重新添加。', 'SOURCE_CHANGED');
  }
  const data = await fs.readFile(item.path);
  if (data.length !== item.size) throw error('读取时文件发生变化，请重新添加。', 'SOURCE_CHANGED');
  return data;
}
module.exports = { LIMITS, IMAGES, TOOLS, error, validateOptions, parsePages, outputBase, inspectFile, readSource };

