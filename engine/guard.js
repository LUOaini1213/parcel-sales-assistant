// 大模型改写过的话，发出去之前逐项核对。有一项不合格就不发，改用程序写好的那句。
// 核对的依据只有一样：程序写好的原句（里面的数字都来自工具结果）。
(function (root) {
  'use strict';
  const PSA = (root.PSA = root.PSA || {});
  const { normalize, findNumbers } = typeof module !== 'undefined' && module.exports ? require('./num.js') : PSA.num;

  const BANNED = ['保证', '一定', '肯定', '绝对', '免费', '赔', '打折', '优惠', '最低价', '准时', '包到', '放心', '承诺', '人工', '随时可以取消', '限时'];
  // 地名：原句里没有的不许多出来；把“菲律宾”说成“马尼拉”可以，因为价目就是送到那里的
  const PLACES = { 马来西亚: '马来西亚', 巴生谷: '马来西亚', 吉隆坡: '马来西亚', 印尼: '印尼', 雅加达: '印尼', 泰国: '泰国', 曼谷: '泰国', 菲律宾: '菲律宾', 马尼拉: '菲律宾', 越南: '', 新加坡: '', 香港: '', 广州: '', 义乌: '' };
  const COUNT_OF_ONE = /^(件|个|种|份|批|单|次|票|位|条|项|遍|个月|)$/;
  const unitKind = (u) => (/^(美元|美金|美刀|usd|刀)$/.test(u) ? '美元' : /^(元|块|块钱|人民币|rmb)$/.test(u) ? '人民币' : u);

  // 大段照抄客户的话，读起来像在替客户说话：连着 15 个字和客户一样、又不是原句里的，就不发
  function parrots(t, customer, base) {
    const flat = (x) => normalize(x || '').replace(/[\s，。！？、；：“”]/g, ''), a = flat(t), c = flat(customer), b = flat(base);
    for (let i = 0; i + 15 <= a.length; i++) { const w = a.slice(i, i + 15); if (c.includes(w) && !b.includes(w)) return true; }
    return false;
  }

  function check(reply, said, customer) {
    const base = normalize(reply.text), t = normalize(said).trim(), bad = (why) => ({ ok: false, why });
    if (t.length < 8) return bad('太短');
    if (t.length > Math.max(80, base.length * 1.5)) return bad('太长');
    if (/[*#`{}\[\]<>|]/.test(t)) return bad('带了排版符号');
    const han = (t.match(/[一-鿿]/g) || []).length;
    if (han < t.length * 0.35) return bad('不是中文');

    // 数字：每一个都要在原句里有，单位也要对得上
    const units = new Map();
    for (const n of findNumbers(base)) { if (!units.has(n.value)) units.set(n.value, new Set()); units.get(n.value).add(unitKind(n.unit)); }
    if (units.has(9) && units.get(9).has('成')) units.set(90, new Set(['%']));
    const got = findNumbers(t);
    for (const n of got) {
      if (n.cn && n.value === 1 && COUNT_OF_ONE.test(n.unit)) continue; // “每一件”“一个”
      const u = units.get(n.value);
      if (!u) return bad(`多出一个数：${n.raw}${n.unit}`);
      const k = unitKind(n.unit);
      if (k && !u.has(k) && !u.has('') && !(k === '美元' && u.has('件'))) return bad(`${n.raw} 的单位变了`);
    }
    const values = new Set(got.map((n) => n.value));
    for (const m of reply.must || []) if (!values.has(m)) return bad(`漏了 ${m}`);
    for (const w of reply.words || []) if (!w.some((x) => t.includes(x))) return bad(`漏了“${w[0]}”`);

    // 运费、税费、合计后面跟的数不能互换
    for (const label of ['运费', '税费', '合计', '一共']) {
      const re = () => new RegExp(label + '[^0-9，。；]{0,8}(\\d+(?:\\.\\d+)?)', 'g');
      const allow = [...base.matchAll(re())].map((m) => Number(m[1]));
      if (allow.length) for (const m of t.matchAll(re())) if (!allow.includes(Number(m[1]))) return bad(`${label}后面的数对不上`);
    }
    for (const w of BANNED) if (t.includes(w) && !base.includes(w)) return bad(`多了“${w}”`);
    for (const [p, home] of Object.entries(PLACES)) if (t.includes(p) && !base.includes(p) && !(home && base.includes(home))) return bad(`多了地名“${p}”`);
    if (parrots(t, customer, base)) return bad('照抄了客户的话');
    const ids = (x) => new Set(x.toUpperCase().match(/TS\s*\d{4}/g) || []);
    const a = ids(base), b = ids(t);
    for (const x of b) if (!a.has(x)) return bad(`单号变了：${x}`);
    for (const x of a) if (!b.has(x)) return bad(`漏了单号 ${x}`);
    const pick = /(建议|推荐|最好|适合)[^，。；]{0,6}(直发|备货)/;
    const p0 = pick.exec(base), p1 = pick.exec(t);
    if (p0 && p1 && p0[2] !== p1[2]) return bad('推荐的寄法变了');
    if (/？\s*$/.test(base) && !t.includes('？')) return bad('漏了要问客户的话');
    return { ok: true };
  }

  PSA.guard = { check, BANNED };
  if (typeof module !== 'undefined' && module.exports) module.exports = PSA.guard;
})(typeof globalThis !== 'undefined' ? globalThis : this);
