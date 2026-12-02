'use strict';
const { _electron: electron } = require('playwright');
const fs = require('node:fs/promises');
const path = require('node:path');
const assert = require('node:assert/strict');
const sharp = require('sharp');
const { PDFDocument, StandardFonts } = require('pdf-lib');
const home = process.env.JIANZHUAN_TEST_HOME || path.resolve(__dirname,'../test-output');
const fixtures = path.join(home,'测试材料'), output = path.join(home,'界面测试输出');
const records = [];
(async()=>{
  await fs.mkdir(fixtures,{recursive:true});await fs.mkdir(output,{recursive:true});
  const src=path.resolve(__dirname,'..');
  const exe=process.argv[2]||require('electron');
  const args=process.argv[2]?['--user-data-dir='+path.join(home,'打包界面测试用户')]:[src,'--user-data-dir='+path.join(home,'界面测试用户')];
  const app=await electron.launch({executablePath:exe,args});
  const page=await app.firstWindow();
  const pageErrors=[];page.on('pageerror',e=>pageErrors.push(e.message));
  await page.waitForSelector('#start');await page.waitForTimeout(500);
  await page.screenshot({path:path.join(home,'界面_初始.png')});
  const png=path.join(fixtures,'课程封面.png'), second=path.join(fixtures,'透明图.png');
  await sharp({create:{width:900,height:540,channels:4,background:'#e5efe9'}}).composite([{input:Buffer.from('<svg width="900" height="540"><text x="70" y="160" font-family="Microsoft YaHei" font-size="48" fill="#28664e">简转 转换测试</text><text x="70" y="240" font-family="Microsoft YaHei" font-size="24" fill="#56776a">图片 · 文档 · 数据</text><rect x="70" y="320" width="760" height="12" rx="6" fill="#90b5a0"/></svg>')}]).png().toFile(png);
  await sharp({create:{width:280,height:180,channels:4,background:{r:40,g:120,b:90,alpha:.4}}}).png().toFile(second);
  const doc=await PDFDocument.create(),font=await doc.embedFont(StandardFonts.Helvetica);
  for(let n=1;n<=3;n++){const p=doc.addPage([400,500]);p.drawText('JIANZHUAN DEMO / PAGE '+n,{x:30,y:400,size:19,font});}
  const pdf=path.join(fixtures,'三页文档.pdf');await fs.writeFile(pdf,await doc.save());
  const csv=path.join(fixtures,'课程数据.csv');await fs.writeFile(csv,'编号,名称,备注\r\n001,课程设计,"带逗号,保留"\r\n002,格式转换,"第一行\n第二行"');
  const json=path.join(fixtures,'安全测试.json');await fs.writeFile(json,'[{"编号":"001","成绩":92.5,"备注":"=1+1"},{"编号":"002","备注":"普通文本"}]');
  const broken=path.join(fixtures,'损坏图片.png');await fs.writeFile(broken,'broken image');
  async function dialogPaths(paths){
    await app.evaluate(({dialog}, paths)=>{dialog.showOpenDialog=async()=>({canceled:false,filePaths:paths});},paths);
  }
  await dialogPaths([output]);await page.click('#folder');
  async function clear(){
    if(await page.isEnabled('#clear')){await page.click('#clear');await page.waitForTimeout(80);}
  }
  async function add(paths){await dialogPaths(paths);await page.click('#dropZone');await page.waitForTimeout(120);}
  async function runCase(name,tool,paths,expected='success',settings=null){
    await clear();await page.click('[data-tool="'+tool+'"]');await add(paths);
    if(settings)await settings();
    await page.click('#start');
    await page.waitForFunction(()=>!document.querySelector('#cancel').hidden===false,{},{timeout:25000});
    const count=await page.locator('.file-row.'+expected).count();
    assert.equal(count,paths.length,name);
    records.push({name,result:'通过',files:paths.length});
  }
  await runCase('图片转JPG','image',[png,second],'success',()=>page.selectOption('#format','jpg'));
  await page.screenshot({path:path.join(home,'界面_图片结果.png')});
  await runCase('图片按队列合成PDF','imagePdf',[png,second]);
  await runCase('合并PDF','mergePdf',[pdf]);
  await runCase('提取PDF第3和1页','pagesPdf',[pdf],'success',()=>page.fill('#pageRange','3,1'));
  await runCase('PDF文字提取','pdfText',[pdf]);
  await runCase('CSV转JSON','csvJson',[csv]);
  await page.screenshot({path:path.join(home,'界面_数据结果.png')});
  await runCase('JSON转CSV及公式防护','jsonCsv',[json]);
  await runCase('JSON格式整理','jsonFormat',[json]);
  await runCase('PDF越界错误显示','pagesPdf',[pdf],'error',()=>page.fill('#pageRange','9'));
  await runCase('损坏图片错误显示','image',[broken],'error');
  await page.screenshot({path:path.join(home,'界面_失败提示.png')});
  await clear();await page.click('[data-tool="image"]');await add([png]);await add([png]);
  assert.equal(await page.locator('.file-row').count(),1);records.push({name:'重复添加不产生重复队列项',result:'通过'});
  await clear();await add([png,json]);
  assert.equal(await page.isEnabled('#start'),false);
  await page.click('#removeBad');assert.equal(await page.locator('.file-row').count(),1);
  records.push({name:'混合类型预检和移除不适用文件',result:'通过'});
  await clear();await page.click('[data-tool="imagePdf"]');await add([png,second]);
  const namesBefore=await page.locator('.file-name').allTextContents();
  await page.locator('.file-row').nth(1).getByTitle('上移').click();
  assert.deepEqual(await page.locator('.file-name').allTextContents(),namesBefore.reverse());
  records.push({name:'合并顺序调整',result:'通过'});
  await page.click('#about');assert.equal(await page.locator('#aboutDialog').isVisible(),true);
  await page.click('#closeAbout');records.push({name:'关于窗口与许可说明',result:'通过'});
  assert.deepEqual(pageErrors,[]);records.push({name:'渲染页面没有未处理JavaScript异常',result:'通过'});
  const files=await fs.readdir(output);assert.ok(files.length>=8);
  const result={build:process.argv[2]?'packaged':'development',pass:records.length,failed:0,records,outputFileCount:files.length};
  await fs.writeFile(path.join(home,process.argv[2]?'打包界面测试.json':'开发界面测试.json'),JSON.stringify(result,null,2));
  console.log(JSON.stringify(result,null,2));
  await app.close();
})().catch(e=>{console.error(e);process.exitCode=1;});

