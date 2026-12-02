'use strict';
const fs = require('node:fs/promises');
const path = require('node:path');
const { constants } = require('node:fs');
const sharp = require('sharp');
const { PDFDocument } = require('pdf-lib');
const { parse } = require('csv-parse/sync');
const { LIMITS, IMAGES, TOOLS, error, validateOptions, parsePages, outputBase, readSource } = require('./policy.cjs');

function cancelled(signal) {
  if (signal?.()) throw error('任务已取消。', 'CANCELLED');
}
function utf8(buffer) {
  if (buffer.length > 16 * 1024 * 1024) throw error('文本文件上限为 16 MB。');
  try { return new TextDecoder('utf-8', { fatal: true }).decode(buffer).replace(/^\uFEFF/, ''); }
  catch { throw error('文本不是有效 UTF-8 编码，请另存为 UTF-8 后重试。'); }
}
// Based on DeepSeek round 02; decimal handling and BOM support corrected after review.
function safeJson(buffer) {
  return JSON.parse(utf8(buffer), (key, value) => {
    if (typeof value === 'number' && (!Number.isFinite(value) ||
        (Number.isInteger(value) && !Number.isSafeInteger(value)))) {
      throw error('JSON 数字超过安全精度，大编号请加引号保存为字符串。');
    }
    return value;
  });
}
function tableToJson(buffer) {
  let rows;
  try {
    rows = parse(utf8(buffer), { bom: true, skip_empty_lines: true, max_record_size: 1024 * 1024,
      relax_column_count: false });
  } catch (e) { throw error('CSV 结构无效，请检查引号、编码和各行列数。'); }
  if (rows.length < 2 || rows.length > LIMITS.rows + 1) throw error('CSV 应包含表头和数据，最多 100000 行。');
  const headers = rows[0];
  if (headers.length > 1000 || headers.length * (rows.length - 1) > LIMITS.cells ||
      headers.some(h => !h.trim() || ['__proto__', 'prototype', 'constructor'].includes(h)) ||
      new Set(headers).size !== headers.length) throw error('表头重复、为空、含保留名称或表格超过大小上限。');
  return rows.slice(1).map(row => Object.fromEntries(headers.map((h, i) => [h, row[i]])));
}
function jsonToTable(buffer) {
  let rows;
  try { rows = safeJson(buffer); } catch (e) { throw error(e.code ? e.message : 'JSON 内容无法解析。'); }
  if (!Array.isArray(rows) || !rows.length || rows.length > LIMITS.rows) throw error('请选择由对象组成的非空 JSON 数组。');
  if (rows.some(row => !row || Array.isArray(row) || typeof row !== 'object')) throw error('数组中每条记录都应为对象。');
  const headers = [...new Set(rows.flatMap(row => Object.keys(row)))];
  if (!headers.length || headers.length > 1000 || headers.length * rows.length > LIMITS.cells ||
      headers.some(h => ['__proto__', 'prototype', 'constructor'].includes(h))) throw error('字段名称或表格大小不符合限制。');
  let protectedCells = 0;
  function cell(value) {
    if (value !== null && typeof value === 'object') throw error('嵌套对象无法直接写入 CSV，请先整理为平面数据。');
    let text = value == null ? '' : String(value);
    if (/^[\s]*[=+\-@]/.test(text) || /^[\t\r]/.test(text)) { text = "'" + text; protectedCells++; }
    return '"' + text.replace(/"/g, '""') + '"';
  }
  const lines = [headers.map(cell).join(',')];
  for (const row of rows) lines.push(headers.map(h => cell(Object.hasOwn(row, h) ? row[h] : '')).join(','));
  return { bytes: Buffer.from('\uFEFF' + lines.join('\r\n'), 'utf8'),
    note: protectedCells ? '已为 ' + protectedCells + ' 个可能被表格软件当作公式的单元格添加文本前缀。' : '文本与字段顺序已保留，空字段写为空单元格。' };
}
async function checkedImage(buffer) {
  const image = sharp(buffer, { limitInputPixels: LIMITS.pixels, failOn: 'warning' });
  let meta;
  try { meta = await image.metadata(); }
  catch { throw error('图片损坏、格式不符或超过 3200 万像素。'); }
  if (!meta.width || !meta.height || meta.width * meta.height > LIMITS.pixels) throw error('图片尺寸超过 3200 万像素。');
  if (meta.pages > 1) throw error('多页图片或动画需先拆成静态图片，本次没有截取或丢弃页面。');
  return image.rotate();
}
async function loadPdf(buffer) {
  let document;
  try { document = await PDFDocument.load(buffer, { updateMetadata: false }); }
  catch { throw error('PDF 损坏或受密码保护，无法处理。'); }
  if (document.getPageCount() < 1 || document.getPageCount() > LIMITS.pages) throw error('PDF 应为 1—300 页。');
  return document;
}
async function pdfToText(buffer, signal) {
  const pdfjs = await import('pdfjs-dist/legacy/build/pdf.mjs');
  const task = pdfjs.getDocument({ data: Uint8Array.from(buffer), isEvalSupported: false, useSystemFonts: false,
    stopAtErrors: true, disableFontFace: true });
  let pdf;
  try {
    pdf = await task.promise;
    if (pdf.numPages > LIMITS.pages) throw error('PDF 超过 300 页。');
    const pages = [];
    for (let page = 1; page <= pdf.numPages; page++) {
      cancelled(signal);
      const content = await (await pdf.getPage(page)).getTextContent();
      let text = '';
      for (const item of content.items) {
        if (typeof item.str === 'string') text += item.str + (item.hasEOL ? '\n' : ' ');
      }
      pages.push('第 ' + page + ' 页\n' + text.trim());
    }
    if (pages.every(text => text.replace(/^第 \d+ 页\n/, '').trim().length === 0)) throw error('未检测到可提取文字，扫描件需先进行 OCR。');
    return Buffer.from(pages.join('\n\n'), 'utf8');
  } finally { await task.destroy(); }
}
async function convert(tool, items, options, signal) {
  if (!items.length) throw error('请先添加文件。');
  const opts = validateOptions(tool, options);
  const def = TOOLS[tool];
  if (items.some(item => !def.extensions.includes(item.ext))) throw error('队列中存在与当前任务不兼容的文件。');
  cancelled(signal);
  const inputs = [];
  for (const item of items) { cancelled(signal); inputs.push(await readSource(item)); }
  let bytes, suffix = def.output, note = '';
  if (tool === 'image') {
    let image = await checkedImage(inputs[0]);
    if (opts.maxEdge) image = image.resize({ width: opts.maxEdge, height: opts.maxEdge, fit: 'inside', withoutEnlargement: true });
    if (opts.format === 'jpg') {
      image = image.flatten({ background: '#ffffff' }).jpeg({ quality: opts.quality });
      note = 'JPEG 不支持透明度，透明区域已铺为白色。';
    } else if (opts.format === 'webp') image = image.webp({ quality: opts.quality });
    else image = image.png();
    bytes = await image.toBuffer();
    suffix = opts.format;
  } else if (tool === 'imagePdf') {
    const doc = await PDFDocument.create();
    for (const input of inputs) {
      cancelled(signal);
      const png = await (await checkedImage(input)).flatten({ background: '#ffffff' }).png().toBuffer();
      const img = await doc.embedPng(png);
      const factor = Math.min(515 / img.width, 762 / img.height);
      const page = doc.addPage([595, 842]);
      page.drawImage(img, { x: (595 - img.width * factor) / 2, y: (842 - img.height * factor) / 2,
        width: img.width * factor, height: img.height * factor });
    }
    bytes = await doc.save();
    note = '按队列顺序生成 ' + doc.getPageCount() + ' 页 A4 PDF。';
  } else if (tool === 'mergePdf' || tool === 'pagesPdf') {
    const doc = await PDFDocument.create();
    for (const input of inputs) {
      cancelled(signal);
      const src = await loadPdf(input);
      const indices = tool === 'pagesPdf' ? parsePages(opts.range, src.getPageCount()) : src.getPageIndices();
      if (doc.getPageCount() + indices.length > LIMITS.pages) throw error('合并后超过 300 页，请分批处理。');
      for (const page of await doc.copyPages(src, indices)) doc.addPage(page);
    }
    bytes = await doc.save();
    note = '已生成 ' + doc.getPageCount() + ' 页，页面按选择顺序排列。';
  } else if (tool === 'pdfText') {
    bytes = await pdfToText(inputs[0], signal);
    note = '提取文字层，复杂版式和阅读顺序建议对照原文检查。';
  } else if (tool === 'csvJson') {
    const rows = tableToJson(inputs[0]);
    bytes = Buffer.from(JSON.stringify(rows, null, 2), 'utf8');
    note = '已转换 ' + rows.length + ' 条记录，CSV 原始单元格按字符串保留。';
  } else if (tool === 'jsonCsv') {
    const result = jsonToTable(inputs[0]);
    bytes = result.bytes;
    note = result.note;
  } else {
    let value;
    try { value = safeJson(inputs[0]); } catch (e) { throw error(e.code ? e.message : 'JSON 内容无法解析。'); }
    bytes = Buffer.from(JSON.stringify(value, null, 2) + '\n');
  }
  cancelled(signal);
  return { bytes: Buffer.from(bytes), suffix, note };
}
async function publish(folder, base, result, signal) {
  cancelled(signal);
  const temporary = await fs.mkdtemp(path.join(folder, '.jianzhuan-'));
  const stage = path.join(temporary, 'result');
  try {
    await fs.writeFile(stage, result.bytes, { flag: 'wx' });
    cancelled(signal);
    for (let counter = 0; counter < 10000; counter++) {
      const candidate = path.join(folder, outputBase(base) + '_简转' + (counter ? '_' + counter : '') + '.' + result.suffix);
      try {
        await fs.link(stage, candidate);
        return candidate;
      } catch (e) {
        if (e.code === 'EEXIST') continue;
        if (['EPERM', 'ENOTSUP', 'EXDEV'].includes(e.code)) {
          try { await fs.copyFile(stage, candidate, constants.COPYFILE_EXCL); return candidate; }
          catch (copyError) { if (copyError.code === 'EEXIST') continue; throw copyError; }
        }
        throw e;
      }
    }
    throw error('重名文件过多，请选择另一输出目录。');
  } finally { await fs.rm(temporary, { recursive: true, force: true }); }
}
module.exports = { convert, publish, tableToJson, jsonToTable, utf8, loadPdf, safeJson };

