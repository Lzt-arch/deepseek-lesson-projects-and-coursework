'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const path = require('node:path');
const os = require('node:os');
const crypto = require('node:crypto');
const sharp = require('sharp');
const { PDFDocument, StandardFonts } = require('pdf-lib');
const { inspectFile } = require('../policy.cjs');
const { convert, publish, loadPdf } = require('../engine.cjs');
let folder, png, pdf;
test.before(async()=>{
 folder=await fs.mkdtemp(path.join(os.tmpdir(),'jianzhuan-tests-'));
 png=path.join(folder,'透明图.png');
 await sharp({create:{width:120,height:80,channels:4,background:{r:255,g:0,b:0,alpha:.5}}}).png().toFile(png);
 const doc=await PDFDocument.create(),font=await doc.embedFont(StandardFonts.Helvetica);
 for(let i=1;i<=3;i++){const page=doc.addPage([300,400]);page.drawText('JIANZHUAN Page '+i,{x:20,y:330,font,size:20});}
 pdf=path.join(folder,'测试三页.pdf');await fs.writeFile(pdf,await doc.save());
});
test.after(async()=>{await fs.rm(folder,{recursive:true,force:true});});
test('真实透明PNG转JPG且保留原图',async()=>{
 const before=await fs.readFile(png);
 const r=await convert('image',[await inspectFile(png)],{format:'jpg',quality:80});
 const meta=await sharp(r.bytes).metadata();assert.equal(meta.format,'jpeg');assert.equal(meta.width,120);
 assert.deepEqual(await fs.readFile(png),before);assert.match(r.note,/白色/);
});
test('真实WebP转换与尺寸上限',async()=>{
 const r=await convert('image',[await inspectFile(png)],{format:'webp',maxEdge:64});
 const m=await sharp(r.bytes).metadata();assert.equal(m.format,'webp');assert.equal(m.width,64);
});
test('两张图片合为两页PDF',async()=>{
 const item=await inspectFile(png),r=await convert('imagePdf',[item,item],{});
 assert.equal((await loadPdf(r.bytes)).getPageCount(),2);
});
test('PDF合并页数正确',async()=>{
 const item=await inspectFile(pdf),r=await convert('mergePdf',[item,item],{});
 assert.equal((await loadPdf(r.bytes)).getPageCount(),6);
});
test('PDF提取保留填写顺序并去重',async()=>{
 const r=await convert('pagesPdf',[await inspectFile(pdf)],{range:'3,1,3'});
 const d=await loadPdf(r.bytes);assert.equal(d.getPageCount(),2);
});
test('PDF页码越界拒绝',async()=>assert.rejects(convert('pagesPdf',[await inspectFile(pdf)],{range:'4'})));
test('PDF文字层提取',async()=>{
 const r=await convert('pdfText',[await inspectFile(pdf)],{});
 assert.match(r.bytes.toString('utf8'),/JIANZHUAN Page 1/);assert.match(r.bytes.toString('utf8'),/JIANZHUAN Page 3/);
});
test('扫描页无文字明确拒绝',async()=>{
 const d=await PDFDocument.create();d.addPage([100,100]);
 const f=path.join(folder,'空白.pdf');await fs.writeFile(f,await d.save());
 await assert.rejects(convert('pdfText',[await inspectFile(f)],{}),/未检测到/);
});
test('损坏图片明确失败',async()=>{
 const f=path.join(folder,'坏图.png');await fs.writeFile(f,'not png');
 await assert.rejects(convert('image',[await inspectFile(f)],{}));
});
test('文件被外部修改后拒绝',async()=>{
 const f=path.join(folder,'变动.json');await fs.writeFile(f,'{"a":1}');
 const item=await inspectFile(f);await fs.writeFile(f,'{"a":123}');
 await assert.rejects(convert('jsonFormat',[item],{}),/变化/);
});
test('空文件拒绝',async()=>{
 const f=path.join(folder,'空.json');await fs.writeFile(f,'');
 await assert.rejects(inspectFile(f),/为空/);
});
test('取消后不发布文件',async()=>{
 const item=await inspectFile(png);await assert.rejects(convert('image',[item],{},()=>true),/取消/);
 const out=path.join(folder,'取消输出');await fs.mkdir(out);
 await assert.rejects(publish(out,'x.png',{suffix:'png',bytes:Buffer.from('test')},()=>true));
 assert.deepEqual(await fs.readdir(out),[]);
});
test('并发保存同名不覆盖并清理临时目录',async()=>{
 const out=path.join(folder,'同名');await fs.mkdir(out);
 const [a,b]=await Promise.all([publish(out,'a.png',{bytes:Buffer.from('one'),suffix:'png'}),publish(out,'a.png',{bytes:Buffer.from('two'),suffix:'png'})]);
 assert.notEqual(a,b);assert.deepEqual((await fs.readdir(out)).sort(),['a_简转.png','a_简转_1.png']);
 assert.notEqual(await fs.readFile(a,'utf8'),await fs.readFile(b,'utf8'));
});
test('CSV真实文件到JSON往返',async()=>{
 const f=path.join(folder,'数据.csv');await fs.writeFile(f,'ID,备注\r\n001,"逗号,换行\n保留"');
 const r=await convert('csvJson',[await inspectFile(f)],{});
 const j=path.join(folder,'数据.json');await fs.writeFile(j,r.bytes);
 const back=await convert('jsonCsv',[await inspectFile(j)],{});
 assert.match(back.bytes.toString('utf8'),/001/);assert.match(back.bytes.toString('utf8'),/换行\n保留/);
});

