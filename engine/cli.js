// 给 Python 用的入口：标准输入一行一个 JSON 请求，标准输出一行一个 JSON 回答。
'use strict';
const D = require('./load.js').load();
const dialog = require('./dialog.js');
const guard = require('./guard.js');
const nlu = require('./nlu.js');
const num = require('./num.js');
const tools = require('./tools.js');

const OPS = {
  new: (a) => dialog.newState(a.customer),
  step: (a) => dialog.step(D, a.state, a.text, { nlu: a.nlu || null, fail: a.fail || null }),
  context: (a) => dialog.context(D, a.state),
  guard: (a) => guard.check(a.reply, a.said, a.customer),
  numbers: (a) => num.findNumbers(a.text),
  rules: (a) => nlu.rules(D, a.text, a.ctx),
  verify: (a) => nlu.verify(D, a.raw, a.text, a.ctx),
  choose: (a) => tools.choose(D, a.slots),
  questions: (a) => tools.questions(D, a.slots, a.useful),
  set: (a) => { Object.assign(D[a.part], a.patch); return true; }, // 只给测试用：临时改模拟日期之类
};
let buf = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', (chunk) => {
  buf += chunk;
  let i;
  while ((i = buf.indexOf('\n')) >= 0) {
    const line = buf.slice(0, i);
    buf = buf.slice(i + 1);
    if (!line.trim()) continue;
    let out;
    try { const req = JSON.parse(line); out = { ok: true, out: OPS[req.op](req) }; } catch (e) { out = { ok: false, error: String(e && e.stack || e) }; }
    process.stdout.write(JSON.stringify(out) + '\n');
  }
});
