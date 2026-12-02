'use strict';
const fs=require('node:fs/promises');
const path=require('node:path');
const os=require('node:os');
const net=require('node:net');
const {spawn}=require('node:child_process');
const {once}=require('node:events');
const assert=require('node:assert/strict');
const sharp=require('sharp');
const {chromium}=require('playwright');
const home=path.resolve(process.env.JIANZHUAN_TEST_HOME||path.join(__dirname,'../test-output/portable'));
const exe=path.resolve(process.argv[2]||path.join(__dirname,'../dist/简转.exe'));
const delay=ms=>new Promise(r=>setTimeout(r,ms));
async function port(){const s=net.createServer();s.listen(0,'127.0.0.1');await once(s,'listening');const p=s.address().port;await new Promise(r=>s.close(r));return p;}
async function until(fn,limit=60000){const end=Date.now()+limit;let last;while(Date.now()<end){try{return await fn()}catch(e){last=e;await delay(200)}}throw last||new Error('等待超时');}
async function inspector(p){
 const target=await until(async()=>{const r=await fetch('http://127.0.0.1:'+p+'/json/list');const a=await r.json();assert.ok(a[0]?.webSocketDebuggerUrl);return a[0]});
 const ws=new WebSocket(target.webSocketDebuggerUrl);await once(ws,'open');let id=0;const waiting=new Map();
 ws.addEventListener('message',e=>{const m=JSON.parse(e.data);if(m.id&&waiting.has(m.id)){waiting.get(m.id)(m);waiting.delete(m.id)}});
 ws.addEventListener('close',()=>{for(const done of waiting.values())done({error:{message:'inspector closed'}});waiting.clear()});
 return {close:()=>ws.close(),eval:async expression=>{
   const n=++id;const response=new Promise(resolve=>waiting.set(n,resolve));
   ws.send(JSON.stringify({id:n,method:'Runtime.evaluate',params:{expression,awaitPromise:true,returnByValue:true}}));
   const r=await response;if(r.error||r.result?.exceptionDetails)throw Error(JSON.stringify(r.error||r.result.exceptionDetails));
   return r.result.result.value;
 }};
}
(async()=>{
 await fs.mkdir(home,{recursive:true});await fs.mkdir(path.join(home,'runtime'),{recursive:true});await fs.mkdir(path.join(home,'output'),{recursive:true});
 const mainPort=await port(),browserPort=await port(),user=path.join(home,'profile');
 const env={...process.env,TEMP:path.join(home,'runtime'),TMP:path.join(home,'runtime')};
 const first=spawn(exe,['--inspect='+mainPort,'--remote-debugging-port='+browserPort,'--user-data-dir='+user],{env,stdio:'ignore',windowsHide:true});
 let main,browser;const records=[];
 try{
  main=await inspector(mainPort);browser=await until(()=>chromium.connectOverCDP('http://127.0.0.1:'+browserPort));
  const page=await until(async()=>{const p=browser.contexts()[0].pages().find(p=>p.url().includes('index.html'));assert.ok(p);return p});
  await page.waitForSelector('#start');
  const dialog=paths=>main.eval('(async()=>{const req=process.getBuiltinModule("node:module").createRequire(process.resourcesPath+"/app.asar/main.cjs");req("electron").dialog.showOpenDialog=async()=>({canceled:false,filePaths:'+JSON.stringify(paths)+'});return true;})()');
  await dialog([path.join(home,'output')]);await page.click('#folder');
  const synthetic=path.join(home,'正常照片.jpg');await sharp({create:{width:640,height:400,channels:3,background:'#6a9a82'}}).jpeg().toFile(synthetic);
  const inputs=process.argv.slice(3).length?process.argv.slice(3).map(f=>path.resolve(f)):[synthetic];
  async function run(){await page.click('#start');await page.waitForFunction(()=>document.querySelector('#cancel').hidden);assert.equal(await page.locator('.file-row.error').count(),0,await page.locator('#fileList').innerText());}
  await dialog(inputs);await page.click('#dropZone');await run();
  records.push({name:'首次启动便携EXE后真实JPEG转PNG',passed:true,files:inputs.map(f=>path.basename(f))});
  const resource=await main.eval('process.resourcesPath');await fs.stat(path.join(resource,'app.asar'));
  for(let n=1;n<=2;n++){
   const second=spawn(exe,['--user-data-dir='+user],{env,stdio:'ignore',windowsHide:true});
   await Promise.race([once(second,'exit'),delay(30000).then(()=>{throw Error('第二次启动未结束')})]);
   await fs.stat(path.join(resource,'app.asar.unpacked'));
   const visible=await page.locator('#start').isVisible();assert.ok(visible);
   await run();records.push({name:'重复启动第'+n+'次后原窗口继续转换',passed:true});
  }
  await page.click('#clear');
  const cdp=await page.context().newCDPSession(page);
  const zone=await page.locator('#dropZone').boundingBox();
  const data={items:[],files:inputs,dragOperationsMask:1};
  for(const type of ['dragEnter','dragOver','drop'])await cdp.send('Input.dispatchDragEvent',{type,x:zone.x+80,y:zone.y+70,data});
  await page.waitForFunction(n=>document.querySelectorAll('.file-row').length===n,inputs.length);
  await run();records.push({name:'原生File拖放事件经过隔离预加载后入队并完成转换',passed:true});
  const outputs=(await fs.readdir(path.join(home,'output'))).filter(f=>f.endsWith('.png'));
  assert.equal(outputs.length,inputs.length*4);
  for(const file of outputs)assert.equal((await sharp(path.join(home,'output',file)).metadata()).format,'png');
  records.push({name:'所有输出均为可解码PNG',passed:true,count:outputs.length});
  await page.screenshot({path:path.join(home,'便携版回归.png')});
  const result={version:await main.eval('process.getBuiltinModule("node:module").createRequire(process.resourcesPath+"/app.asar/main.cjs")("electron").app.getVersion()'),pass:records.length,failed:0,records};
  await fs.writeFile(path.join(home,'便携版回归.json'),JSON.stringify(result,null,2));console.log(JSON.stringify(result,null,2));
 }finally{
  if(main){await main.eval('setTimeout(()=>process.getBuiltinModule("node:module").createRequire(process.resourcesPath+"/app.asar/main.cjs")("electron").app.quit(),25);true').catch(()=>{});main.close()}
  if(browser)await browser.close().catch(()=>{});
 }
})().catch(e=>{console.error(e);process.exitCode=1});
