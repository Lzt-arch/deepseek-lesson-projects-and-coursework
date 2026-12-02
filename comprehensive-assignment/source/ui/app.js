'use strict';
const $ = id => document.getElementById(id);
const catalog = [
  { group: '图片', id: 'image', title: '图片转格式', glyph: '▧', exts: ['.png','.jpg','.jpeg','.webp','.tif','.tiff'], description: '批量转格式、调整尺寸，按需选择输出画质。', note: '自动校正拍摄方向。JPG 以白色填充透明区域；PNG 使用无损编码。多页图片和动画会明确拒绝。' },
  { group: '图片', id: 'imagePdf', title: '图片合成 PDF', glyph: '▣', exts: ['.png','.jpg','.jpeg','.webp','.tif','.tiff'], description: '按队列顺序，把图片整理为一份 A4 PDF。', note: '每张图片独立一页、等比居中。使用文件右侧的 ↑ ↓ 调整顺序。' },
  { group: 'PDF 文档', id: 'mergePdf', title: '合并 PDF', glyph: '⊞', exts: ['.pdf'], description: '把多份 PDF 合并成一份，页面顺序由你决定。', note: '按队列从上到下合并，总页数上限 300 页。受密码保护或损坏的文档会拒绝处理。' },
  { group: 'PDF 文档', id: 'pagesPdf', title: '提取 PDF 页面', glyph: '▤', exts: ['.pdf'], description: '保留需要的页面，生成新的 PDF 文件。', note: '可批量对每份文档应用相同页码。遇到越界，单独报告该文件失败。' },
  { group: 'PDF 文档', id: 'pdfText', title: 'PDF 提取文字', glyph: '≡', exts: ['.pdf'], description: '读取 PDF 文字层，保存为可复制的 UTF-8 文本。', note: '不对扫描件做 OCR，识别不到文字会显示原因。复杂排版的阅读顺序建议复核。' },
  { group: '文本数据', id: 'csvJson', title: 'CSV 转 JSON', glyph: '{ }', exts: ['.csv'], description: '把表格记录转换成 JSON，保留编号和原始单元格。', note: '首行为字段名，字段不能重复。支持引号内的逗号和换行，单元格按字符串保留。仅接受 UTF-8 编码。' },
  { group: '文本数据', id: 'jsonCsv', title: 'JSON 转 CSV', glyph: '▥', exts: ['.json'], description: '把平面对象数组写为表格，方便导入常用软件。', note: '支持字符串、数字、布尔和空值；自动汇总字段。可能被 Excel 当作公式的文本会添加前缀。' },
  { group: '文本数据', id: 'jsonFormat', title: 'JSON 格式整理', glyph: '⌘', exts: ['.json'], description: '检查 JSON 语法并整理缩进，便于阅读和比较。', note: '格式错误会说明失败，不修改原始文件。结果以 UTF-8 保存，采用两空格缩进。' }
];
let tool = catalog[0], files = [], busy = false, folder = '', toastTimer;
function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (className) node.className = className;
  return node;
}
function toast(text) {
  clearTimeout(toastTimer); $('toast').textContent = text; $('toast').hidden = false;
  toastTimer = setTimeout(() => { $('toast').hidden = true; }, 6200);
}
async function call(action, ...args) {
  const response = await action(...args);
  if (!response.ok) throw new Error(response.message);
  return response.value;
}
function bytes(value) { return value < 1024*1024 ? (value/1024).toFixed(1)+' KB' : (value/1024/1024).toFixed(1)+' MB'; }
function compatible(file) { return tool.exts.includes(file.ext); }
function update() {
  $('queueCount').textContent = files.length + ' 个文件';
  $('emptyNote').hidden = files.length > 0;
  const bad = files.filter(file => !compatible(file)).length;
  $('removeBad').hidden = bad === 0;
  $('removeBad').disabled = busy;
  $('selectionInfo').textContent = files.length ? files.length+' 个文件，共 '+bytes(files.reduce((s,f)=>s+f.size,0)) : '还没有添加文件';
  $('start').disabled = busy || !files.length || !folder || bad > 0;
  $('clear').disabled = busy || !files.length;
  $('folder').disabled = busy;
  for (const node of document.querySelectorAll('select, input, .nav-button')) node.disabled = busy;
  $('reportButton').disabled = busy;
  $('cancel').hidden = !busy;
}
function renderFiles() {
  $('fileList').replaceChildren();
  files.forEach((file, index) => {
    const invalid = !compatible(file), state = invalid ? 'error' : file.state || 'pending';
    const row = element('div', null, 'file-row ' + state);
    row.append(element('div', file.ext.slice(1).toUpperCase(), 'file-type'));
    const info = element('div');
    info.append(element('div', file.name, 'file-name'));
    info.append(element('div', bytes(file.size) + (invalid ? ' · 不适用当前任务' : file.message ? ' · '+file.message : ''), 'file-detail'));
    if (file.output) info.append(element('div', file.output, 'file-result'));
    row.append(info);
    const actions = element('div');
    const status = {pending:'待处理',running:'处理中',success:'已保存',error:'未完成',cancelled:'已取消'};
    actions.append(element('span', invalid ? '不适用' : status[state], 'file-state '+state));
    const controls = element('div', null, 'file-controls');
    if (file.resultId) {
      const open = element('button','↗'); open.title = '在文件夹中定位结果';
      open.onclick = () => call(window.desk.reveal,file.resultId).catch(e=>toast(e.message));
      controls.append(open);
    }
    for (const [text,delta] of [['↑',-1],['↓',1]]) {
      const button = element('button',text); button.title = delta<0?'上移':'下移';
      button.disabled = busy || index+delta<0 || index+delta>=files.length;
      button.onclick = () => { [files[index],files[index+delta]]=[files[index+delta],files[index]]; renderFiles(); };
      controls.append(button);
    }
    const remove = element('button','×'); remove.title = '移除文件'; remove.disabled = busy;
    remove.onclick = async () => { await call(window.queueFiles.release,[file.id]); files=files.filter(f=>f.id!==file.id); renderFiles(); update(); };
    controls.append(remove); actions.append(controls); row.append(actions); $('fileList').append(row);
  });
  update();
}
function selectTool(id) {
  if (busy) return;
  tool = catalog.find(t=>t.id===id);
  document.querySelectorAll('.nav-button').forEach(b=>b.classList.toggle('active',b.dataset.tool===id));
  $('toolTitle').textContent = tool.title; $('toolDescription').textContent = tool.description;
  $('taskNote').textContent = tool.note; $('formats').textContent = '支持 '+[...new Set(tool.exts.map(e=>e.slice(1).toUpperCase()))].join(' / ');
  $('imageSettings').hidden = id!=='image'; $('pageSettings').hidden = id!=='pagesPdf';
  $('runStatus').textContent = '添加文件并选择保存位置';
  $('progress').hidden = true;
  renderFiles();
}
let lastGroup;
for (const item of catalog) {
  if (item.group!==lastGroup) { $('toolNav').append(element('p',item.group,'tool-group')); lastGroup=item.group; }
  const button = element('button',null,'nav-button'); button.dataset.tool=item.id;
  button.append(element('span',item.glyph,'nav-glyph'),element('span',item.title));
  button.onclick = ()=>selectTool(item.id); $('toolNav').append(button);
}
function addAccepted(result) {
  files.push(...result.accepted.map(f=>({...f,state:'pending'})));
  if (result.rejected.length) toast(result.rejected.map(r=>r.name+'：'+r.message).join('；'));
  renderFiles();
}
async function accept(action, ...args) {
  if (busy) { toast('正在处理任务，请先等待或取消。'); return; }
  try {
    const result = await call(action,...args);
    addAccepted(result);
  } catch(e) { toast(e.message); }
}
$('dropZone').onclick = ()=>accept(window.desk.chooseFiles);
$('dropZone').onkeydown = e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();accept(window.desk.chooseFiles);}};
document.addEventListener('dragover',e=>{e.preventDefault();$('dropZone').classList.add('dragover');});
document.addEventListener('dragleave',e=>{if(!e.relatedTarget)$('dropZone').classList.remove('dragover');});
document.addEventListener('drop',e=>{e.preventDefault();$('dropZone').classList.remove('dragover');});
window.desk.onDropped(response=>{
  $('dropZone').classList.remove('dragover');
  if (!response.ok) { toast(response.message); return; }
  addAccepted(response.value);
});
$('clear').onclick = async ()=>{try{await call(window.queueFiles.release,files.map(f=>f.id));files=[];renderFiles();}catch(e){toast(e.message);}};
$('removeBad').onclick = async ()=>{try{await call(window.queueFiles.release,files.filter(f=>!compatible(f)).map(f=>f.id));files=files.filter(compatible);renderFiles();}catch(e){toast(e.message);}};
$('quality').oninput = ()=>{ $('qualityValue').textContent = $('quality').value; };
$('folder').onclick = async ()=>{try{folder=await call(window.desk.folder);$('folderPath').textContent=folder||'请选择一个文件夹';update();}catch(e){toast(e.message);}};
$('start').onclick = async ()=>{
  if (busy) return;
  busy=true; files.forEach(f=>{f.state='pending'; f.message='';f.output='';f.resultId=null;}); renderFiles();
  $('runStatus').textContent='准备处理…';$('progress').hidden=false;$('progress').value=0;$('progress').max=1;
  try {
    await call(window.desk.start,{tool:tool.id,ids:files.map(f=>f.id),options:{format:$('format').value,quality:Number($('quality').value),maxEdge:Number($('maxEdge').value),range:$('pageRange').value}});
  } catch(e) { busy=false;update();toast(e.message);$('runStatus').textContent=e.message; }
};
$('cancel').onclick=async()=>{await call(window.desk.cancel);$('cancel').disabled=true;$('runStatus').textContent='已请求取消，正在结束当前处理步骤…';};
$('reportButton').onclick=async()=>{try{if(await call(window.desk.exportReport))toast('处理清单已导出。');}catch(e){toast(e.message);}};
window.desk.onProgress(event=>{
  if(event.type==='running') {
    files.filter(f=>event.ids.includes(f.id)).forEach(f=>{f.state='running';});
    $('runStatus').textContent='正在处理 '+(event.done+1)+' / '+event.total;
  }
  if(event.type==='result') {
    files.filter(f=>event.ids.includes(f.id)).forEach(f=>{
      f.state=event.result.ok?'success':event.result.cancelled?'cancelled':'error';
      f.message=event.result.note||event.result.message||'';
      f.output=event.result.fileName||'';f.resultId=event.result.resultId||null;
    });
    $('progress').max=event.total;$('progress').value=event.done;
  }
  if(event.type==='finished'||event.type==='fatal') {
    busy=false;$('cancel').disabled=false;
    files.filter(f=>f.state==='pending'||f.state==='running').forEach(f=>{f.state='cancelled';});
    const summary=event.message||(event.cancelled?'任务已取消。':'处理结束。')+' 成功 '+event.success+' 项，失败 '+event.failed+' 项。';
    $('runStatus').textContent=summary;$('footerStatus').textContent=summary;toast(summary);
  }
  renderFiles();
});
$('about').onclick=()=>{$('aboutDialog').showModal();};$('closeAbout').onclick=()=>{$('aboutDialog').close();};
selectTool('image');

