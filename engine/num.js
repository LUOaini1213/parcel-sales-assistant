// 从中文里找数字：3.72、1,500、三百二十、两千三、半个月、九成。
// 听客户说话要用它，检查“回复里的数字是不是都有出处”也要用它。
(function (root) {
  'use strict';
  const PSA = (root.PSA = root.PSA || {});
  const DIGIT = { 零: 0, '〇': 0, 一: 1, 二: 2, 两: 2, 三: 3, 四: 4, 五: 5, 六: 6, 七: 7, 八: 8, 九: 9 };
  const UNIT = { 十: 10, 百: 100, 千: 1000, 万: 10000 };

  // 统一写法：字母数字用半角，标点用中文的（后面的规则靠标点断句，两种逗号混着会断错）
  const MARK = { ',': '，', ';': '；', ':': '：', '?': '？', '!': '！', '(': '（', ')': '）' };
  function normalize(text) {
    return String(text == null ? '' : text)
      .replace(/[！-～]/g, (c) => String.fromCharCode(c.charCodeAt(0) - 0xfee0))
      .replace(/[;?!()]|[,:](?!\d)|(?<!\d)[,:]/g, (c) => MARK[c]) // 1,500 和 12:30 里的不动
      .replace(/　/g, ' ')
      .replace(/[​-‍﻿]/g, '');
  }

  // “三百二十”→320，“两千三”→2300，“一万二”→12000；认不出返回 null
  function cnToNumber(s) {
    if (!s) return null;
    if (/^[零〇一二三四五六七八九]{3,}$/.test(s)) return Number([...s].map((c) => DIGIT[c]).join('')); // 二零二六
    let total = 0, section = 0, digit = null, lastUnit = 1;
    for (const c of s) {
      if (c in DIGIT) {
        if (digit !== null && digit !== 0) return null; // “三五”这类说法不当成一个数
        digit = DIGIT[c];
        if (digit === 0) lastUnit = 1; // “一百零五”里的 5 就是个位
      } else if (c === '万') {
        total = (total + section + (digit || 0)) * 10000;
        section = 0; digit = null; lastUnit = 10000;
      } else if (c in UNIT) {
        section += (digit === null ? 1 : digit) * UNIT[c];
        digit = null; lastUnit = UNIT[c];
      } else return null;
    }
    if (digit) total += lastUnit >= 100 ? digit * (lastUnit / 10) : digit; // 两千三 = 2300
    return total + section;
  }

  // 这些词里有“一”“二”“十”，但说的不是数量
  const NOT_NUMBER = /一(下|起|般|样|些|点|直|会儿?|切|旦|句|块儿|并|律|向|致|定|方面|来|共|遍)|统一|唯一|万一|第[一二三四五六]|十分|千万(别|要|不)|[二三]者|三方|百分百|周[一二三四五六]|星期[一二三四五六]|礼拜[一二三四五六]|四位/g;
  const UNIT_AFTER = /^\s*(来|多|几)?\s*(美元|美金|美刀|usd|刀|元|块钱?|人民币|rmb|林吉特|泰铢|比索|%|％|折|成|个点|天|日|号|个?工作日|个?小时|周|个?星期|个?礼拜|个月|月|年|公斤|千克|kg|克|g|斤|件|单|个|种|份|批|票|次|位|条|项|遍|包|箱|只|双|套|对|万|千|百)/i;

  // 返回 [{value, raw, start, end, unit, cn}]
  function findNumbers(input) {
    const text = normalize(input);
    const masked = text.replace(NOT_NUMBER, (m) => '□'.repeat(m.length));
    const out = [];
    const push = (value, raw, start, cn) => {
      const end = start + raw.length;
      const u = UNIT_AFTER.exec(text.slice(end));
      out.push({ value, raw, start, end, unit: u ? u[2].toLowerCase().replace('％', '%') : '', cn });
    };
    const ar = /\d[\d,]*(?:\.\d+)?/g;
    let m;
    while ((m = ar.exec(masked))) {
      const raw = m[0].replace(/,+$/, '');
      let v = Number(raw.replace(/,/g, ''));
      let end = m.index + raw.length;
      const big = /^\s*(万|千|百)/.exec(masked.slice(end)); // 1.5万
      if (big) { v *= UNIT[big[1]]; end += big[0].length; }
      push(v, text.slice(m.index, end), m.index, false);
    }
    const cn = /百分之([零〇一二两三四五六七八九十百]+)|[零〇一二两三四五六七八九十百千万]+|半(?=个?(月|天|年|公斤|斤|周|小时))/g;
    while ((m = cn.exec(masked))) {
      if (m[1]) {
        const v = cnToNumber(m[1]);
        if (v !== null) out.push({ value: v, raw: m[0], start: m.index, end: m.index + m[0].length, unit: '%', cn: true });
        continue;
      }
      if (/\d\s*$/.test(masked.slice(0, m.index)) && /^[万千百]/.test(m[0])) continue; // 上面已经并进阿拉伯数字
      if (/[几数好上]$/.test(masked.slice(0, m.index)) && /^[十百千万]/.test(m[0])) continue; // “几百个”“上千件”没有说清是多少
      let v = m[0] === '半' ? 0.5 : cnToNumber(m[0]);
      if (v === null) {
        const r = /^([一二两三四五六七八九])([一二两三四五六七八九])([十百千万]?)$/.exec(m[0]); // 两三百、三两千、七八天：取小的那个
        if (!r) continue;
        const fold = /^\s*折/.test(text.slice(m.index + m[0].length)); // “九五折”是 95，“三五天”是 3
        v = fold ? DIGIT[r[1]] * 10 + DIGIT[r[2]] : Math.min(DIGIT[r[1]], DIGIT[r[2]]) * (r[3] ? UNIT[r[3]] : 1);
      }
      push(v, m[0], m.index, true);
    }
    return out.sort((a, b) => a.start - b.start);
  }

  PSA.num = { normalize, cnToNumber, findNumbers };
  if (typeof module !== 'undefined' && module.exports) module.exports = PSA.num;
})(typeof globalThis !== 'undefined' ? globalThis : this);
