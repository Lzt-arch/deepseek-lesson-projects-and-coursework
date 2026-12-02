'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const { parsePages, validateOptions, outputBase, LIMITS } = require('../policy.cjs');
const { tableToJson, jsonToTable, utf8, safeJson } = require('../engine.cjs');

test('页码范围按指定顺序去重', () => assert.deepEqual(parsePages('5,1-3,2', 6), [4,0,1,2]));
for (const [name,range,total] of [
  ['零页','0',3],['负页','-1',3],['倒序','3-1',3],['越界','1-4',3],['空范围','',3],['空段','1,,2',3],
  ['小数','1.5',3],['指数','1e2',200],['非数字','a',3],['超页数','1',301],['长范围','1'.repeat(401),3]
]) test('拒绝'+name,()=>assert.throws(()=>parsePages(range,total)));
test('质量范围不可越界',()=>assert.throws(()=>validateOptions('image',{quality:101})));
test('非法工具被拒绝',()=>assert.throws(()=>validateOptions('__proto__')));
test('非法格式被拒绝',()=>assert.throws(()=>validateOptions('image',{format:'svg'})));
test('长边值不可小于64',()=>assert.throws(()=>validateOptions('image',{maxEdge:20})));
test('输出基名移除路径和特殊字符',()=>assert.equal(outputBase('../报告:a?.png'),'报告_a_'));
test('输出基名限制长度',()=>assert.equal([...outputBase('测'.repeat(150)+'.jpg')].length,80));
test('Windows设备名转义',()=>assert.equal(outputBase('CON.png'),'_CON'));
test('CSV带引号逗号、换行、前导零完整保留',()=>{
 const out=tableToJson(Buffer.from('编号,说明\r\n001,"第一行,第二段\n下一行"'));
 assert.deepEqual(out,[{'编号':'001','说明':'第一行,第二段\n下一行'}]);
});
for (const [name,csv] of [['重复表头','x,x\n1,2'],['列数错误','x,y\n1'],['保留表头','__proto__,x\n1,2'],['只有表头','x,y']]) {
 test('拒绝CSV'+name,()=>assert.throws(()=>tableToJson(Buffer.from(csv))));
}
test('无效UTF8不会被替代字符吞掉',()=>assert.throws(()=>utf8(Buffer.from([0xff,0xfe,0x61]))));
test('JSON转CSV包含BOM并覆盖字段并集',()=>{
 const out=jsonToTable(Buffer.from('[{"a":"001"},{"b":true}]'));
 assert.ok(out.bytes.toString('utf8').startsWith('\uFEFF"a","b"'));
 assert.match(out.bytes.toString('utf8'),/"001",""/);
});
test('JSON转CSV公式防护',()=>{
 const out=jsonToTable(Buffer.from('[{"x":"=1+1","y":"@SUM(A1)"}]'));
 assert.match(out.bytes.toString('utf8'),/"'=1\+1"/);assert.match(out.note,/2/);
});
test('JSON嵌套结构拒绝',()=>assert.throws(()=>jsonToTable(Buffer.from('[{"x":{}}]'))));
test('JSON空数组拒绝',()=>assert.throws(()=>jsonToTable(Buffer.from('[]'))));
test('JSON超过安全整数拒绝',()=>assert.throws(()=>jsonToTable(Buffer.from('[{"id":9007199254740993}]'))));
test('JSON原型字段拒绝',()=>assert.throws(()=>jsonToTable(Buffer.from('[{"__proto__":1}]'))));
test('JSON缺失字段不从Object原型取值',()=>{
 const out=jsonToTable(Buffer.from('[{"toString":"value"},{"x":1}]')).bytes.toString('utf8');
 assert.ok(!out.includes('[native code]'));
});
test('常用限制是有限正整数',()=>assert.ok(Object.values(LIMITS).every(v=>Number.isSafeInteger(v)&&v>0)));


test('JSON普通小数保留',()=>assert.equal(safeJson(Buffer.from('{"v":1.25}')).v,1.25));
test('JSON大编号字符串保留',()=>assert.equal(safeJson(Buffer.from('{"id":"9007199254740993"}')).id,'9007199254740993'));
test('JSON非有限指数拒绝',()=>assert.throws(()=>safeJson(Buffer.from('{"v":1e400}'))));
test('JSON带UTF8 BOM接受',()=>assert.equal(safeJson(Buffer.from('\uFEFF{"x":1}')).x,1));
test('文本大小限制生效',()=>assert.throws(()=>utf8(Buffer.alloc(16*1024*1024+1))));
