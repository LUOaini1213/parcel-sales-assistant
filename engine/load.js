// 在 Node 里用：把价目、模板、合成数据读进来。网页里这些数据由 scripts/build_site.py 直接写进页面。
'use strict';
const fs = require('fs');
const path = require('path');
const ROOT = path.join(__dirname, '..');
const read = (...p) => JSON.parse(fs.readFileSync(path.join(ROOT, ...p), 'utf8'));

function load() {
  const templates = {};
  for (const f of fs.readdirSync(path.join(ROOT, 'templates')).sort()) {
    if (f === 'slots.json') continue;
    const t = read('templates', f);
    templates[t.id] = t;
  }
  return { offers: read('data', 'offers.json'), policy: read('data', 'synthetic', 'policy.json'), orders: read('data', 'synthetic', 'orders.json'), slots: read('templates', 'slots.json').slots, templates };
}
module.exports = { load };
