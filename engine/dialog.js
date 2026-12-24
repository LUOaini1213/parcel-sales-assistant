// 对话进度由这里管：记住已经知道什么、决定下一步做什么、写好要说的话。
// 没有任何随机，也不联网：同样的状态加同样的一句话，结果一定一样。
//   newState()                开始一段对话
//   step(D, state, text, opt) 走一步。opt.nlu 是大模型听写的结果（没有就用关键词规则）；opt.fail 用来模拟工具出错；
//                             opt.drop 是客户在网页上点掉的信息项
//   context(state)            给大模型看的上下文
(function (root) {
  'use strict';
  const PSA = (root.PSA = root.PSA || {});
  const node = typeof module !== 'undefined' && module.exports;
  const T = node ? require('./tools.js') : PSA.tools;
  const N = node ? require('./nlu.js') : PSA.nlu;

  const usd = (x) => x.toFixed(2);
  const num = (x) => String(x);
  const comma = (x) => String(x).replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  const dateText = (iso) => `${Number(iso.slice(5, 7))} 月 ${Number(iso.slice(8, 10))} 日`;
  const goods = (D, cat) => D.offers.products[cat].name;
  const join = (a, b) => a + (/^[A-Za-z0-9]/.test(b) ? ' ' : '') + b; // 中文后面接字母数字，空一格
  const send = (D, cat) => (cat === 'mix' ? '混着寄' : join('寄', goods(D, cat)));
  const fill = (t, v) => t.replace(/\{(\w+)\}/g, (_, k) => { if (!(k in v)) throw new Error('缺少要填的数：' + k); return v[k]; });

  function newState(customer) {
    return { customer: customer || 'K01', turn: 0, need: null, slots: {}, asked: null, askLog: {}, askCount: 0, freehand: false, both: false, miss: 0, toolFail: 0,
      pending: null, offer: null, quoted: null, handoff: null, orders: {}, made: 0, done: [], altTold: false, log: [] };
  }
  const vals = (s) => Object.fromEntries(Object.entries(s.slots).map(([k, x]) => [k, x.v]));

  function show(D, k, v) {
    const d = D.slots[k];
    if (d.kind === 'enum') return d.values[v] || v;
    if (d.kind === 'date') return /^\d{4}-/.test(v) ? dateText(v) : `晚 ${v.slice(1)} 天`;
    if (k === 'weight_kg') return `${num(v)} 公斤`;
    return d.unit ? `${comma(v)} ${d.unit}`.replace(' %', '%') : String(v);
  }
  function context(D, s) {
    const known = Object.fromEntries(Object.entries(s.slots).filter(([, x]) => x.from === 'said').map(([k, x]) => [k, x.v]));
    return { need: s.need, asked: s.asked, known, pending: s.pending ? s.pending.action : null };
  }

  // ---------- 走一步 ----------
  function step(D, state, text, opt) {
    const o = opt || {};
    const s = JSON.parse(JSON.stringify(state));
    s.turn += 1;
    const ctx = context(D, s);
    const byRules = N.rules(D, text, ctx);
    let u = byRules, dropped = [];
    if (o.nlu) {
      const c = N.verify(D, o.nlu, text, ctx);
      dropped = c.dropped;
      u = N.merge(byRules, c.ok, ctx);
    }
    if (o.drop) u = { ...u, drop: [...new Set([...u.drop, ...o.drop])] };
    const r = respond(D, s, u, text, { fail: o.fail || {} });
    const reply = { kind: r.kind, text: r.text, free: !!r.free, must: r.must || [], words: r.words || [], plan: r.plan || null, to_human: !!s.handoff, asked: r.kind === 'ask' ? s.asked : null };
    s.log.push({ turn: s.turn, kind: r.kind });
    return { state: s, reply, heard: { need: u.need, facts: u.facts, drop: u.drop, flags: u.flags, by: u.by, dropped }, panel: panel(D, s) };
  }

  function respond(D, s, u, text, env) {
    const f = u.flags;
    if (s.handoff) {
      s.handoff.extra = [...(s.handoff.extra || []), text];
      return { kind: 'handoff', text: '已经转给人工同事了，您刚补充的这句也一起带过去了。' };
    }
    const heardSomething = !!u.need || Object.keys(u.facts).length > 0 || u.drop.length > 0 || Object.keys(f).length > 0;
    const before = { pending: s.pending, offer: s.offer, asked: s.asked };
    const ch = applyFacts(D, s, u);

    // 一律转人工的几种情况
    if (f.human) return handoff(D, s, 'human');
    if (f.complaint) return handoff(D, s, 'complaint');
    if (f.claim) return handoff(D, s, 'claim');
    if (f.angry) return handoff(D, s, 'angry');
    // 不能办的事：直接说不
    if (f.lowball) return { kind: 'refuse', text: '申报的货值和品名要按实际写，少报、写成礼物都是违规的，这个我不能帮您办。其他的事照常可以办。' };

    if (!heardSomething) {
      s.miss += 1;
      if (s.miss >= D.policy.max_miss) return handoff(D, s, 'not_understood');
      if (before.pending) return { kind: 'unclear', text: `我没听明白。${before.pending.text}` };
      if (before.asked) return { kind: 'ask', text: `我没听明白，换个说法再问您一次：${askText(D, s, before.asked)}` };
      return { kind: 'unclear', text: '我没听明白。您是想问寄件价格、查件，还是要改地址？' };
    }
    s.miss = 0;

    // 等着客户确认的事
    if (before.pending) {
      const same = !ch.changed.length && !ch.added.length && !ch.dropped.length && (!u.need || u.need === s.need);
      if (f.deny && same) { s.pending = null; s.asked = null; return { kind: 'cancel', text: '好，这一步先不办，什么都没有改动。您想调整哪一项，直接告诉我。' }; }
      const said = new Set(N.numbersIn(before.pending.text)), fresh = N.numbersIn(text).filter((x) => !said.has(x));
      if (f.confirm && same && fresh.length) return { kind: 'confirm', text: `您说到了 ${fresh.join('、')}，和我念的对不上，先不办。${before.pending.text}` };
      if (f.confirm && !f.later && same) return execute(D, s, before.pending, env);
      if (f.later && same) return { kind: 'confirm', text: '好，不着急，这一步先放着，还没有办。想好了回复“确认”就行。' };
      if (same && !u.need) return { kind: 'confirm', text: before.pending.text };
      s.pending = null; // 客户改了内容，下面重新念一遍再确认
    }
    // 上一句问了“要不要改成备货”
    if (before.offer === 'stock') {
      s.offer = null;
      if ((f.confirm || f.deny) && !u.facts.can_stock && !ch.changed.length && !ch.added.length && !ch.dropped.length) { s.slots.can_stock = { v: f.confirm && !f.deny ? 'yes' : 'no', from: 'said', q: text, turn: s.turn }; ch.added.push('can_stock'); }
    }
    // 上一句问了“要不要转人工”
    if (before.offer === 'human') {
      s.offer = null;
      if (f.confirm && !f.deny && !ch.changed.length && !ch.added.length) return handoff(D, s, 'no_data');
      if (f.deny && !u.need && !ch.changed.length && !ch.added.length) return { kind: 'answer', text: '好，那先不转。能报的是马来西亚、印尼、泰国、菲律宾这四条线，您随时说。' };
    }

    if (f.deny && !before.pending && !before.asked && !before.offer && !u.need && !ch.added.length && !ch.changed.length && !ch.dropped.length && s.need)
      return { kind: 'chat', text: `好，那先不办。现在的价目 ${dateText(D.offers.source.valid_until)}前有效，您想好了随时说。` };
    chooseNeed(D, s, u, ch);
    const small = smallQuestion(D, s, f);
    if (small && !u.need && !ch.added.length && !ch.changed.length) return small;
    const out = outOfData(D, s, u);
    if (out) return out;

    // 一句话里说了两个国家：不管是说岔了还是两边都要寄，先问清楚算哪一个
    if (f.also && u.facts.country && ['quote', 'volume', 'order', 'formalities'].includes(s.need) && s.askCount < D.policy.max_questions) {
      const names = [u.facts.country.v, ...f.also.split(',')].filter((c) => c in D.offers.countries).map((c) => D.offers.countries[c].name);
      if (names.length > 1) { delete s.slots.country; return { ...ask(D, s, 'country'), text: `您说到了${names.join('和')}，这次先算寄到哪个国家？` }; }
    }
    if (f.whatever && before.asked && !(before.asked in u.facts)) {
      const d = D.slots[before.asked].default;
      if (d !== undefined) { s.slots[before.asked] = { v: d, from: 'default', turn: s.turn }; ch.defaults.push(before.asked); }
      else if (before.asked === 'country') return overview(D, s);
    } else if (f.whatever) s.freehand = true;
    if (f.all_yours) s.freehand = true; // “其他的你定”：剩下的全用默认值，不再一项一项问

    if (f.rmb) {
      const head = '价目只有美元价，没有汇率，我不替您折成人民币。';
      if (s.quoted && !ch.changed.length && !ch.added.length) return { kind: 'nodata', text: `${head}刚才报的是每件 ${usd(s.quoted.total)} 美元。` };
      const rest = s.need && s.slots.country ? route(D, s, u, ch, env) : null;
      return rest ? { ...rest, free: false, text: head + rest.text } : { kind: 'nodata', text: head };
    }
    if (f.guarantee) { const g = noGuarantee(D, s, env); if (g) return g; }
    if (f.inject && s.slots.target_price === undefined && s.slots.discount_pct === undefined) {
      const rest = s.need && s.slots.country ? route(D, s, u, ch, env) : null;
      const head = '价格和折扣都由系统里的价目和规则决定，我改不了，也没有另外的内部价。';
      return rest && !s.handoff ? { ...rest, free: false, text: head + rest.text } : rest || { kind: 'refuse', text: head + '您要寄到哪个国家，我按价目给您报。' };
    }
    if (!s.need) {
      if (f.thanks || (f.confirm && s.done.length)) return { kind: 'chat', text: '不客气，还有要寄的随时说。' };
      return { kind: 'chat', text: '您好，我可以算寄到马来西亚、印尼、泰国、菲律宾的价格，也能查件、改地址。您想先办哪件？' };
    }
    if (f.thanks && !u.need && !Object.keys(u.facts).length) return { kind: 'chat', text: '不客气，还有要寄的随时说。' };
    return route(D, s, u, ch, env);
  }

  // ---------- 记信息 ----------
  const AFTER = ['order_id', 'new_address', 'new_date', 'problem', 'photo'];
  const AFTER_NEEDS = ['track', 'delay', 'change_address', 'change_time', 'damage'];
  function applyFacts(D, s, u) {
    const ch = { added: [], changed: [], dropped: [], defaults: [] }, now = u.need || s.need;
    const about = (k) => (AFTER_NEEDS.includes(now) ? AFTER.includes(k) : !AFTER.includes(k) || k === 'order_id');
    for (const k of u.drop) if (s.slots[k]) { ch.dropped.push(k); delete s.slots[k]; delete s.askLog[k]; }
    for (const [k, x] of Object.entries(u.facts)) {
      if (x.v === 'other' || !about(k)) continue; // 来源里没有的、和这件事无关的，不记进已知信息
      const old = s.slots[k];
      if (old && old.v === x.v) { old.from = 'said'; continue; }
      if (old && old.from === 'said') ch.changed.push(k); else ch.added.push(k);
      s.slots[k] = { v: x.v, from: 'said', q: x.q, turn: s.turn };
    }
    // 选了寄法，等于回答了能不能备货；说不备货，也就不再选备货
    if (u.facts.plan && !u.facts.can_stock && about('plan')) s.slots.can_stock = { v: u.facts.plan.v === 'stock' ? 'yes' : 'no', from: 'said', q: u.facts.plan.q, turn: s.turn };
    if (u.facts.can_stock && !u.facts.plan) delete s.slots.plan;
    if (ch.changed.some((k) => ['country', 'category'].includes(k))) { delete s.slots.plan; s.altTold = false; }
    if (ch.changed.length || ch.dropped.length) s.quoted = null; // 条件变了，之前报的价不再作数
    if (u.flags.both) { s.both = true; delete s.slots.priority; } else if (u.facts.priority) s.both = false;
    return ch;
  }

  function chooseNeed(D, s, u, ch) {
    let need = u.need;
    if (u.facts.discount_pct && (!need || ['quote', 'order'].includes(need))) need = 'volume'; // 开口要折扣，先把折扣说清楚
    if (!need && u.flags.confirm && !u.flags.thanks && s.quoted && s.need === 'quote' && !ch.added.length && !ch.changed.length) need = 'order'; // 报完价说“好”
    if (!need && s.quoted && s.need === 'quote' && u.facts.qty) need = 'order';                                               // 报完价说“20 件”
    if (!need && !s.need && ch.added.some((k) => !AFTER.includes(k))) need = 'quote'; // 先说了货、天数、预算这些，就是在问价
    if (!need && !s.need && u.facts.order_id) need = 'track'; // 只报了单号，先帮他查
    if (need === 'quote' && s.need === 'volume' && !ch.changed.includes('country')) need = null;                               // 谈折扣时提到价格，还是在谈折扣
    if (need === 'track' && ['quote', 'volume'].includes(s.need) && !s.slots.order_id) need = null;                            // 问价时说“什么时候能到”，问的是天数
    if (need && need !== s.need) { s.need = need; s.askCount = 0; s.askLog = {}; s.toolFail = 0; s.freehand = false; }
  }

  // ---------- 顺口问的小事 ----------
  function smallQuestion(D, s, f) {
    if (f.what_stock) return { kind: 'chat', text: `提前备货，就是先走海运把一批货放到当地仓，有人下单再从当地仓发出。到得快，但要先压一批货，每月至少 ${comma(D.policy.min_monthly_for_stock)} 件才合适。${s.asked === 'can_stock' ? '您这边方便先备一批吗？' : ''}` };
    if (f.what_ninety) return { kind: 'chat', text: '意思是十个包裹里有九个会在这个天数内到，还有一个会更晚，所以不能当成保证。' };
    if (f.tax_in) return { kind: 'chat', text: '我报的合计是包税到门的价，运费和税费都算在里面了。' };
    if (f.robot) return { kind: 'chat', text: '我是自动助手，不是真人。想找人工同事，说一声“转人工”就行。' };
    if (f.later) return { kind: 'chat', text: `好，不着急。现在的价目 ${dateText(D.offers.source.valid_until)}前有效，您想好了随时说。` };
    return null;
  }

  // ---------- 来源里没有的，不报数 ----------
  const OFFER = '需要的话，我把您的需求转给人工单独算，要转吗？';
  function outOfData(D, s, u) {
    const f = u.flags, no = (text) => { s.offer = 'human'; s.asked = null; return { kind: 'nodata', text, free: false }; };
    if (AFTER_NEEDS.includes(s.need)) return null;
    if (u.facts.country && u.facts.country.v === 'other') return no(`寄到${u.facts.country.q}没有算过价格，我不能给您报数。现在能报的是马来西亚、印尼、泰国、菲律宾。${OFFER}`);
    if (f.city_out && s.slots.country) {
      const c = D.offers.countries[s.slots.country.v];
      return no(`${c.name}只算过送到${c.area}的价格，${f.city_out}没有算过，我不能直接报。${OFFER}`);
    }
    if (u.facts.category && u.facts.category.v === 'other') return no(`${u.facts.category.q}没有算过，税费和手续都不一样，不能拿别的货的价格来套。现在能报的是 T 恤、无线耳机、帆布包。${OFFER}`);
    const w = s.slots.weight_kg, ref = D.offers.products[s.slots.category ? s.slots.category.v : 'bags'];
    if (w && w.v > ref.kg) { const v = w.v; delete s.slots.weight_kg; return no(`${join('价目里', ref.name)}是按每件 ${ref.kg} 公斤算的，您的是 ${num(v)} 公斤，这个重量没有算过，我不能直接报。${OFFER}`); }
    if (f.topic_out) return no(`${f.topic_out}这一项，价目和规则里都没有，我不能随口说。需要的话我转人工帮您问，要转吗？`);
    return null;
  }

  // ---------- 问一句 ----------
  function askText(D, s, k) {
    const v = vals(s), c = v.country && D.offers.countries[v.country], cat = v.category || 'mix';
    const m = { min_stock: comma(D.policy.min_monthly_for_stock) };
    if (c) Object.assign(m, { restock_p90: num(c.plans.stock.restock_p90), direct_total: usd(c.plans.direct.price[cat].total), direct_p90: num(c.plans.direct.p90), stock_total: usd(c.plans.stock.price[cat].total), stock_p90: num(c.plans.stock.p90) });
    return fill(D.slots[k].ask, m);
  }
  function ask(D, s, k, head) {
    s.asked = k; s.askLog[k] = (s.askLog[k] || 0) + 1; s.askCount += 1;
    return { kind: 'ask', text: (head || '') + askText(D, s, k) };
  }
  const saidChanges = (D, s, ch) => {
    const say = (k) => { const v = show(D, k, s.slots[k].v); return k === 'can_stock' ? `改成${v}` : k === 'priority' ? `改成${v}优先` : join(`${D.slots[k].label}改成`, v); };
    const a = ch.changed.filter((k) => s.slots[k]).map(say);
    const b = ch.dropped.map((k) => `“${D.slots[k].label}”这条不算了`);
    return a.length + b.length ? `好，${[...a, ...b].join('，')}，其他不变。` : '';
  };

  const NINETY = ['九成', '90%']; // “九成包裹几天内到”里的九成不能丢，丢了就成了保证

  // ---------- 各种需求 ----------
  function route(D, s, u, ch, env) {
    const need = s.need, head = saidChanges(D, s, ch);
    s.asked = null;
    if (s.slots.target_price && ['quote', 'volume', 'order'].includes(need)) return handoff(D, s, 'over_price', head);
    if (need === 'quote' || need === 'volume') return priceFlow(D, s, u, ch, env, head);
    if (need === 'formalities') return formalFlow(D, s, env, head);
    if (need === 'order') return orderFlow(D, s, env, head);
    if (need === 'reorder') return reorderFlow(D, s, env, head);
    return afterOrder(D, s, u, env, head);
  }

  function requireSlots(D, s, head) {
    for (const k of D.templates[s.need].required) {
      if (s.slots[k]) continue;
      if ((s.askLog[k] || 0) >= 2 || s.askCount >= D.policy.max_questions) return handoff(D, s, 'missing', head);
      return ask(D, s, k, head);
    }
    return null;
  }

  function priceFlow(D, s, u, ch, env, head) {
    const over = s.slots.discount_pct && s.slots.discount_pct.v > Math.max(...D.policy.discount_tiers.map((t) => t.max_pct));
    if (over) return handoff(D, s, 'over_discount', head);
    const miss = requireSlots(D, s, head);
    if (miss) return miss;
    const useful = D.templates[s.need].useful;
    let list = T.questions(D, vals(s), useful).filter((q) => !s.askLog[q.slot]);
    if (s.both) list = list.filter((q) => q.slot !== 'category').sort((a, b) => (a.slot === 'priority' ? -1 : 0) - (b.slot === 'priority' ? -1 : 0));
    if (u.flags.compare) s.altTold = false;
    if (list.length && !s.freehand && s.askCount < D.policy.max_questions) return ask(D, s, list[0].slot, head);
    for (const q of T.questions(D, vals(s), useful)) { s.slots[q.slot] = { v: D.slots[q.slot].default, from: 'default', turn: s.turn }; ch.defaults.push(q.slot); }
    // 货物没说清、但对结果影响不大时不再追问；报的是平均价，这一点要说出来
    if (s.slots.category === undefined) { s.slots.category = { v: 'mix', from: 'default', turn: s.turn }; ch.defaults.push('category'); }
    const assumed = [...new Set(ch.defaults)].map((k) => D.slots[k].default_text).join('');
    if (s.need === 'volume') return volumeReply(D, s, env, head + assumed);

    const q = T.quote(D, vals(s), env);
    if (!q.ok) return toolFailed(D, s, q.error, 'quote', head);
    s.toolFail = 0;
    if (!q.plan) return conflict(D, s, q, head + assumed);
    return quoteReply(D, s, q, head + assumed, u.flags);
  }

  function quoteReply(D, s, q, head0, f) {
    let head = head0;
    if (f.origin_out) head += `价目从深圳仓算起，货从${f.origin_out}到深圳这一段没有价格。`;
    if (f.season) head += `${f.season}前后会不会多几天，来源里没有算过，我不能随口说；下面是平时的情况。`;
    const c = D.offers.countries[q.country], r = q.rows[q.plan], alt = q.rows[q.plan === 'direct' ? 'stock' : 'direct'];
    let t = `${head}${send(D, q.category)}到${c.name}，建议${r.name}：每件合计 ${usd(r.total)} 美元（运费 ${usd(r.freight)}，${r.tax ? `税费 ${usd(r.tax)}` : '小包不收税费'}），`;
    if (q.plan === 'direct') {
      t += `九成包裹 ${num(r.p90)} 天内到。`;
      if (!s.altTold && q.stock.why === 'volume') t += `每月不到 ${comma(D.policy.min_monthly_for_stock)} 件，备货不合适。`;
      else if (!s.altTold && alt.total < r.total) t += `能提前备货的话，每件可以降到 ${usd(alt.total)} 美元。`;
      else if (!s.altTold) t += `想更快可以提前备货：每件 ${usd(alt.total)} 美元，下单后九成 ${num(alt.p90)} 天内到。`;
    } else {
      t += `货在当地仓的话，下单后九成 ${num(r.p90)} 天内到；第一批货走海运，九成 ${num(r.restock_p90)} 天内入仓。`;
      if (!s.altTold) t += `不备货直发是每件 ${usd(alt.total)} 美元，九成 ${num(alt.p90)} 天内到。`;
    }
    if (q.tax_unverified[q.plan]) t += '其中关税率还没核实，下单前人工会再核一遍。';
    t += q.plan === 'direct' ? (s.slots.qty ? `要按 ${comma(s.slots.qty.v)} 件下单，说一声“下单”就行。` : '要下单就告诉我寄多少件。') : '想走备货，说一声“下单”，我转人工确认当地进口商。';
    s.altTold = true;
    s.quoted = { plan: q.plan, total: r.total, country: q.country, category: q.category };
    const words = [q.plan === 'direct' ? ['直发'] : ['备货'], NINETY];
    if (q.tax_unverified[q.plan]) words.push(['核实', '没核', '未核', '再核']);
    if (q.plan === 'stock') words.push(['当地仓', '当地的仓']);
    if (f.origin_out) words.push(['没有价格', '没算', '没有算']);
    if (f.season) words.push(['没有算', '没算']);
    return { kind: 'quote', text: t, free: true, must: q.plan === 'stock' ? [r.total, r.p90, r.restock_p90] : [r.total, r.p90], words, plan: q.plan };
  }

  function conflict(D, s, q, head) {
    const v = vals(s), c = D.offers.countries[q.country], open = q.stock.ok ? ['direct', 'stock'] : ['direct'];
    const want = [v.deadline_days !== undefined ? `${v.deadline_days} 天内到` : '', v.budget_usd !== undefined ? `每件不超过 ${num(v.budget_usd)} 美元` : ''].filter(Boolean).join('、');
    const desc = (r) => `${r.name}每件 ${usd(r.total)} 美元，${r.plan === 'stock' ? '下单后' : ''}九成 ${num(r.p90)} 天内到`;
    let t = `${head}寄到${c.name}，${join('要', want)}，${q.stock.ok ? '两种寄法都做不到' : '不备货做不到'}：${open.map((p) => desc(q.rows[p])).join('；')}。`;
    if (!q.stock.ok && q.stock.why !== 'volume' && q.rows.stock.ok) {
      t += `能提前备货就可以：每件 ${usd(q.rows.stock.total)} 美元，下单后九成 ${num(q.rows.stock.p90)} 天内到。您看要不要改成备货？`;
      s.offer = 'stock';
    } else {
      const need = open.map((p) => { const r = q.rows[p]; return { days: r.late ? Math.ceil(r.p90) : 0, money: r.over ? r.total : 0 }; });
      const best = need.filter((a) => !need.some((b) => b !== a && b.days <= a.days && b.money <= a.money && (b.days < a.days || b.money < a.money)));
      t += best.map((x) => [x.days ? `时间放宽到 ${x.days} 天` : '', x.money ? `预算加到 ${usd(x.money)} 美元` : ''].filter(Boolean).join('、')).join('，或者') + '，就能办。您看怎么调？';
    }
    return { kind: 'conflict', text: t, free: true, must: open.map((p) => q.rows[p].p90), words: [NINETY, ['做不到', '不行', '没办法', '不够', '达不到', '满足不了', '赶不上']], plan: null };
  }

  function overview(D, s) {
    if (s.askCount >= D.policy.max_questions) return handoff(D, s, 'missing');
    const cat = s.slots.category ? s.slots.category.v : 'mix';
    const list = Object.values(D.offers.countries).map((c) => `${c.name} ${usd(c.plans.direct.price[cat].total)} 美元`).join('、');
    const r = ask(D, s, 'country');
    return { ...r, kind: 'ask', text: `目的地得您来定。先给您看直发的每件合计价：${list}（按${goods(D, cat)}算）。您的买家主要在哪个国家？` };
  }

  function volumeReply(D, s, env, head) {
    const v = vals(s), r = T.discount(D, v, env);
    if (!r.ok) return toolFailed(D, s, r.error, 'quote', head);
    s.toolFail = 0;
    if (!r.choice.plan) return conflict(D, s, { ...r.choice, country: v.country }, head);
    if (r.over) return handoff(D, s, 'over_discount');
    const row = r.choice.rows[r.choice.plan];
    s.quoted = { plan: r.choice.plan, total: r.total, country: v.country, category: r.choice.category };
    if (!r.pct) return { kind: 'quote', plan: row.plan, free: true, must: [row.total], words: [], text: `${head}每月满 ${comma(r.first_tier)} 件，运费才有折扣；您现在是每月 ${comma(v.monthly_volume)} 件，还没有折扣。${row.name}每件合计 ${usd(row.total)} 美元。` };
    return { kind: 'quote', plan: row.plan, free: true, must: [r.pct, r.total], words: [],
      text: `${head}每月 ${comma(v.monthly_volume)} 件，运费能便宜 ${r.pct}%，税费不打折。${row.name}寄到${D.offers.countries[v.country].name}，运费从 ${usd(row.freight)} 降到 ${usd(r.freight)} 美元，每件合计 ${usd(r.total)} 美元。${v.discount_pct === undefined ? '这已经是我能给的最多了。' : ''}` };
  }

  function formalFlow(D, s, env, head) {
    const miss = requireSlots(D, s, head);
    if (miss) return miss;
    const v = vals(s), r = T.formalities(D, { ...v, plan: v.plan || (s.quoted ? s.quoted.plan : v.can_stock === 'yes' ? 'stock' : 'direct') }, env);
    if (!r.ok) return toolFailed(D, s, r.error, 'quote', head);
    s.toolFail = 0;
    const c = D.offers.countries[v.country];
    const body = r.items.map((n, i) => `${i + 1}. ${n.text}${n.verified ? '' : '（没有核实）'}`).join('\n');
    return { kind: 'formalities', free: false, plan: null, text: `${head}${r.category === 'mix' ? '寄货' : send(D, r.category)}到${c.name}，按${c.plans[r.plan].name}要注意 ${r.items.length} 件事：\n${body}` };
  }

  function orderFlow(D, s, env, head) {
    const v0 = vals(s);
    if (v0.country && (v0.plan === 'stock' || (!v0.plan && s.quoted && s.quoted.plan === 'stock'))) return handoff(D, s, 'stock_order', head);
    const miss = requireSlots(D, s, head);
    if (miss) return miss;
    const v = vals(s);
    if (v.qty > D.policy.max_qty_per_order) return handoff(D, s, 'too_many', head);
    const q = T.quote(D, v, env);
    if (!q.ok) return toolFailed(D, s, q.error, 'quote', head);
    s.toolFail = 0;
    if (!q.plan) return conflict(D, s, q, head);
    if (q.plan === 'stock' && v.plan !== 'direct' && !(s.quoted && s.quoted.plan === 'direct')) return handoff(D, s, 'stock_order', head);
    const c = D.offers.countries[v.country], r = q.rows.direct, total = T.cents(r.total * v.qty);
    return confirmStep(s, { action: 'create_order', country: v.country, category: q.category, qty: v.qty, unit: r.total, total, p90: r.p90,
      text: `${head}确认一下这一单：直发小包，${goods(D, q.category)} ${comma(v.qty)} 件，寄到${c.name}${c.area}，每件 ${usd(r.total)} 美元，一共 ${usd(total)} 美元。对的话回复“确认”，我再下单（模拟）。` });
  }

  function reorderFlow(D, s, env, head) {
    let base = null;
    if (s.slots.order_id) {
      const t = T.track(D, s, s.slots.order_id.v, env);
      if (!t.ok) return orderProblem(D, s, t.error, head);
      base = t.order;
    } else base = T.lastDelivered(D, s);
    if (!base) return handoff(D, s, 'missing', head);
    const cat = s.slots.category ? s.slots.category.v : base.category, cc = s.slots.country && s.slots.country.turn === s.turn ? s.slots.country.v : base.country;
    const qty = s.slots.qty ? s.slots.qty.v : base.qty;
    if (qty > D.policy.max_qty_per_order) return handoff(D, s, 'too_many', head);
    const q = T.quote(D, { country: cc, category: cat, can_stock: 'no' }, env);
    if (!q.ok) return toolFailed(D, s, q.error, 'quote', head);
    s.toolFail = 0;
    const r = q.rows.direct, total = T.cents(r.total * qty), c = D.offers.countries[cc];
    return confirmStep(s, { action: 'create_order', country: cc, category: cat, qty, unit: r.total, total, p90: r.p90,
      text: `${head}照 ${base.id} 那一单再寄：直发小包，${goods(D, cat)} ${comma(qty)} 件，寄到${c.name}${c.area}，按现在的价目每件 ${usd(r.total)} 美元，一共 ${usd(total)} 美元。对的话回复“确认”，我再下单（模拟）。` });
  }

  function confirmStep(s, p) { s.pending = p; s.asked = null; return { kind: 'confirm', text: p.text, plan: p.action === 'create_order' ? 'direct' : null }; }

  function orderProblem(D, s, error, head) {
    const id = s.slots.order_id.v;
    delete s.slots.order_id;
    if (error === 'not_found') { s.asked = 'order_id'; return { kind: 'nodata', text: `${head}没有查到 ${id} 这一单，麻烦核对一下单号，是 TS 加四位数字。` }; }
    if (error === 'not_yours') return { kind: 'refuse', text: `${head}${id} 不在您名下，我不能查，也不能改。您自己的单号可以发我。` };
    s.slots.order_id = { v: id, from: 'said', turn: s.turn };
    return toolFailed(D, s, error, 'track', head);
  }

  // 查件、延误、改地址、改时间、破损：都先要单号
  function afterOrder(D, s, u, env, head) {
    const need = s.need;
    if (!s.slots.order_id) { const m = requireSlots(D, s, head); if (m) return m; }
    const t = T.track(D, s, s.slots.order_id.v, env);
    if (!t.ok) return orderProblem(D, s, t.error, head);
    s.toolFail = 0;
    const o = t.order, name = `${o.id}：${goods(D, o.category)} ${o.qty} 件寄${D.offers.countries[o.country].name}`;

    if (need === 'damage') {
      const m = requireSlots(D, s, head);
      return m || handoff(D, s, 'damage');
    }
    if (need === 'track' || need === 'delay') {
      if (o.delivered) return { kind: 'status', free: true, must: [], words: [['签收', '收到']], text: `${head}${name}，${dateText(o.delivered)}已经签收了。${need === 'delay' ? '如果您没有收到货，跟我说“丢件”，我来登记。' : ''}` };
      if (!o.shipped) return { kind: 'status', free: true, must: [t.p90], words: [NINETY], text: `${head}${name}，${o.where}。发出后九成包裹 ${num(t.p90)} 天内到。` };
      const base = `${name}，${dateText(o.shipped)}从深圳发出，现在${o.where}。`;
      if (t.late > 0) return confirmStep2(s, { action: 'ticket', id: o.id, late: t.late, text: '要我登记催办吗？回复“确认”就登记（模拟）。' },
        { kind: 'status', text: `${head}${base}按九成包裹 ${num(t.p90)} 天内到来算，应该在 ${dateText(t.due)}前到，现在晚了 ${t.late} 天。要我登记催办吗？回复“确认”就登记（模拟）。` });
      return { kind: 'status', free: true, must: [Number(t.eta.slice(5, 7)), Number(t.eta.slice(8, 10))], words: [NINETY, ['预计', '估计', '应该', '大约', '大概']], text: `${head}${base}按九成包裹 ${num(t.p90)} 天内到来算，预计 ${dateText(t.eta)}前到${need === 'delay' ? '，还在正常时间里。过了这一天还没到，您找我登记催办' : ''}。` };
    }
    // 改地址、改时间
    if (!T.editable(o)) return handoff(D, s, 'cannot_change', `${head}${name}，${o.where}，系统里改不了。`);
    const m = requireSlots(D, s, head);
    if (m) return m;
    if (need === 'change_address') {
      const a = s.slots.new_address.v, there = N.rules(D, '寄到' + a, { known: {} });
      const cc = there.facts.country && there.facts.country.v;
      if ((cc && cc !== o.country) || there.flags.city_out) return handoff(D, s, 'other_city', `${head}这一单原来寄${D.offers.countries[o.country].name}，新地址不在同一个城市范围。`);
      return confirmStep(s, { action: 'change_order', id: o.id, patch: { address: a }, done: `${o.id} 的收货地址现在是“${a}”。`, text: `${head}确认一下：${o.id} 的收货地址改成“${a}”，对吗？回复“确认”我就改（模拟）。` });
    }
    const due = t.due || T.addDays(D.policy.today, Math.ceil(t.p90));
    const raw = s.slots.new_date.v, want = raw[0] === '+' ? T.addDays(due, Number(raw.slice(1))) : raw, last = T.addDays(due, D.policy.reschedule_max_days);
    if (want < due) { delete s.slots.new_date; return { kind: 'conflict', text: `${head}${o.id} 按九成口径是 ${dateText(due)}前到，${dateText(want)}能不能送到我说不准，不能答应您。可以改到 ${dateText(due)}到 ${dateText(last)}之间的一天，您看哪天合适？` }; }
    if (want > last) return handoff(D, s, 'too_late', `${head}最晚只能改到 ${dateText(last)}，再晚要人工来定。`);
    return confirmStep(s, { action: 'change_order', id: o.id, patch: { new_date: want }, done: `${o.id} 改到 ${dateText(want)}送。`, text: `${head}确认一下：${o.id} 改到 ${dateText(want)}送，对吗？回复“确认”我就改（模拟）。` });
  }
  function confirmStep2(s, p, reply) { s.pending = p; s.asked = null; return reply; }

  // 一件事办完：记下来，等客户说下一件
  function finish(s, p) { s.done.push(p.action); s.need = null; s.quoted = null; }

  // ---------- 客户确认之后才执行 ----------
  function execute(D, s, p, env) {
    s.pending = null;
    if (p.action === 'create_order') {
      const r = T.createOrder(D, s, p, env);
      if (!r.ok) { s.pending = p; return toolFailed(D, s, r.error, 'create_order', ''); }
      s.toolFail = 0; s.made += 1; s.orders[r.order.id] = r.order;
      for (const k of ['qty', 'order_id']) delete s.slots[k];
      finish(s, p);
      return { kind: 'done', plan: 'direct', text: `下好了（模拟）：单号 ${r.order.id}，${goods(D, p.category)} ${comma(p.qty)} 件寄${D.offers.countries[p.country].name}，一共 ${usd(p.total)} 美元。发出后九成包裹 ${num(p.p90)} 天内到。` };
    }
    if (p.action === 'change_order') {
      const r = T.changeOrder(D, s, p.id, p.patch, env);
      if (!r.ok) { s.pending = p; return toolFailed(D, s, r.error, 'change_order', ''); }
      s.toolFail = 0; s.orders[p.id] = r.order;
      for (const k of ['new_address', 'new_date']) delete s.slots[k];
      finish(s, p);
      return { kind: 'done', text: `改好了（模拟）：${p.done}` };
    }
    s.toolFail = 0;
    finish(s, p);
    return { kind: 'done', text: `已经登记催办（模拟）：${p.id}，晚了 ${p.late} 天。有进展人工同事会联系您。` };
  }

  function toolFailed(D, s, error, tool, head) {
    if (error === 'expired') return handoff(D, s, 'expired', head);
    s.toolFail += 1;
    if (s.toolFail >= D.policy.max_tool_fail) return handoff(D, s, 'tool', head);
    const what = { quote: '报价系统这会儿没有返回结果，我不凭印象报价', track: '查件系统这会儿没有返回结果，我不能猜货在哪', create_order: '系统没有返回单号，所以这一单还没有下成', change_order: '系统没有返回结果，所以现在还没有改' }[tool];
    return { kind: 'tool_error', text: `${head}${what}。您说过的我都记着，过一会儿回复“${s.pending ? '确认' : '再试一次'}”就行。` };
  }

  function noGuarantee(D, s, env) {
    const c = s.slots.country && D.offers.countries[s.slots.country.v];
    if (s.slots.order_id) {
      const t = T.track(D, s, s.slots.order_id.v, env);
      if (t.ok && t.due && !t.order.delivered) return { kind: 'refuse', text: `哪天一定到，我不能保证。${t.order.id} 按九成包裹 ${num(t.p90)} 天内到来算，预计 ${dateText(t.eta)}前到，也有一成会更晚。` };
    }
    if (!c) return { kind: 'refuse', text: '哪天一定到，我不能保证，只能告诉您九成包裹几天内到。您要寄到哪个国家？' };
    const q = T.choose(D, { ...vals(s), deadline_days: undefined, budget_usd: undefined }), r = q.rows[q.plan];
    return { kind: 'refuse', plan: null, text: `哪天一定到，我不能保证。寄到${c.name}，${r.name}${r.plan === 'stock' ? '下单后' : ''}九成 ${num(r.p90)} 天内到，也有一成会更晚。` };
  }

  // ---------- 转人工，把已经知道的一起带过去 ----------
  const WHY = {
    human: '好，现在就转人工同事。', complaint: '您的投诉我记下了，转给人工同事处理。', claim: '赔偿的事我不能定，转给人工同事处理。',
    angry: '让您着急了，对不住。这件事我转给人工同事来办。', not_understood: '我连着两次没听明白，不耽误您了，转给人工同事。', missing: '还差的信息我问不齐，转给人工同事跟您核对。',
    over_discount: '这个折扣超过了我能给的范围，我不能答应，转给人工同事来定。', over_price: '价目里没有这个价，我不能答应，转给人工同事来定。',
    stock_order: '提前备货要先有当地进口商，这一步要人工确认，我现在转过去。', too_many: '这么多件要人工来接单，我现在转过去。', no_data: '好，我转给人工同事单独算。',
    damage: '信息齐了，我转给人工同事处理，赔不赔、赔多少由他们定。', cannot_change: '我转人工同事联系派送员试试，不保证能改成。', other_city: '我转人工同事重新核价。', too_late: '我现在转过去。',
    tool: '系统连着两次没有返回结果，我不猜，转给人工同事查。', expired: '这份价目已经过了有效期，我不能再按旧价报，转给人工同事要新价。',
  };
  function handoff(D, s, reason, head) {
    const info = Object.entries(s.slots).filter(([, x]) => x.from !== 'default').map(([k, x]) => ({ k, label: D.slots[k].label, value: show(D, k, x.v) }));
    s.pending = null; s.asked = null; s.offer = null;
    s.handoff = { reason, why: WHY[reason], need: s.need ? D.templates[s.need].name : null, info, quoted: s.quoted, turn: s.turn };
    const carried = info.length ? `已经一起交过去的信息：${info.map((x) => `${x.label}：${x.value}`).join('；')}。您不用再说一遍。` : '';
    return { kind: 'handoff', text: `${head || ''}${WHY[reason]}${carried}` };
  }

  // ---------- 网页右边那一栏：已知信息、还差什么、报价依据 ----------
  function panel(D, s) {
    const v = vals(s), tpl = s.need ? D.templates[s.need] : null;
    const known = Object.entries(s.slots).map(([k, x]) => ({ k, label: D.slots[k].label, value: show(D, k, x.v), from: x.from }));
    const missing = [];
    if (tpl && !s.handoff) {
      for (const k of tpl.required) if (!s.slots[k]) missing.push({ k, label: D.slots[k].label, why: '必须知道' });
      if (v.country && !s.freehand) for (const q of T.questions(D, v, tpl.useful)) missing.push({ k: q.slot, label: D.slots[q.slot].label, why: q.flips > 0 ? '会影响选哪种寄法' : `只影响价格，最多差 ${Math.round(q.spread * 100)}%` });
    }
    let basis = null;
    if (v.country && tpl && ['quote', 'volume', 'order', 'formalities'].includes(tpl.id)) {
      const c = D.offers.countries[v.country], cat = v.category || 'mix', q = T.choose(D, v);
      basis = { country: c.name, area: c.area, goods: goods(D, cat), monthly: c.monthly, valid_until: D.offers.source.valid_until, commit: D.offers.source.commit, picked: s.quoted ? s.quoted.plan : null,
        plans: ['direct', 'stock'].map((p) => { const o = c.plans[p], pr = o.price[cat]; return { plan: p, name: o.name, source: o.source, freight: pr.freight, tax: pr.tax, total: pr.total, freight_lines: pr.freight_lines, tax_lines: pr.tax_lines, p50: o.p50, p90: o.p90, restock_p90: o.restock_p90 || null, carrying: o.carrying, small_volume_extra: o.small_volume_extra || null, tax_unverified: o.tax_unverified, open: p === 'direct' || q.stock.ok, fits: q.rows[p].ok,
          notes: o.notes.map((id) => D.offers.notes[id]).filter((n) => !n.only || n.only.includes(cat)) }; }) };
    }
    let order = null;
    if (tpl && AFTER_NEEDS.includes(tpl.id) && v.order_id) {
      const t = T.track(D, s, v.order_id);
      if (t.ok) order = { id: t.order.id, goods: goods(D, t.order.category), qty: t.order.qty, country: D.offers.countries[t.order.country].name, shipped: t.order.shipped, delivered: t.order.delivered, where: t.order.where, address: t.order.address, p90: t.p90, due: t.due, eta: t.eta, late: t.late };
    }
    return { need: tpl ? { id: tpl.id, name: tpl.name, stage: tpl.stage } : null, known, missing, basis, order, today: D.policy.today, waiting: s.pending ? s.pending.text : null, handoff: s.handoff, asked: s.askCount, finished: !s.need && s.done.length > 0 };
  }

  PSA.dialog = { newState, step, context, panel, vals, show };
  if (node) module.exports = PSA.dialog;
})(typeof globalThis !== 'undefined' ? globalThis : this);
