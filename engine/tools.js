// 算数和办事的地方。所有价格、天数都从 data/offers.json 取，订单和折扣权限从 data/synthetic/ 取。
// 每个工具都可能失败（超时、没有结果、价目过期），失败时只返回原因，不返回任何数字。
(function (root) {
  'use strict';
  const PSA = (root.PSA = root.PSA || {});
  const PLANS = ['direct', 'stock'];
  const cents = (x) => Math.round(x * 100) / 100;

  // ---- 选方案 ----
  // 能不能备货：件量不到起订量的，一律按不备货算
  function stockAllowed(D, s) {
    if (s.monthly_volume !== undefined && s.monthly_volume < D.policy.min_monthly_for_stock) return { ok: false, why: 'volume' };
    if (s.can_stock === 'yes') return { ok: true, why: 'said' };
    return { ok: false, why: s.can_stock === 'no' ? 'said' : 'unknown' };
  }

  function choose(D, s) {
    const c = D.offers.countries[s.country], cat = s.category || 'mix';
    const stock = stockAllowed(D, s);
    const row = (p) => {
      const o = c.plans[p], price = o.price[cat], late = s.deadline_days !== undefined && o.p90 > s.deadline_days, over = s.budget_usd !== undefined && price.total > s.budget_usd;
      return { plan: p, name: o.name, source: o.source, freight: price.freight, tax: price.tax, total: price.total, p50: o.p50, p90: o.p90, restock_p90: o.restock_p90, late, over, ok: !late && !over };
    };
    const rows = { direct: row('direct'), stock: row('stock') };
    const open = stock.ok ? PLANS : ['direct'];
    const fit = open.filter((p) => rows[p].ok);
    const by = s.priority === 'speed' ? (a, b) => rows[a].p90 - rows[b].p90 || rows[a].total - rows[b].total : (a, b) => rows[a].total - rows[b].total || rows[a].p90 - rows[b].p90;
    const pick = fit.length ? [...fit].sort(by)[0] : null;
    return { plan: pick, rows, stock, category: cat, tax_unverified: { direct: c.plans.direct.tax_unverified, stock: c.plans.stock.tax_unverified } };
  }

  // ---- 该问哪一句 ----
  // 对每个还不知道的信息项，把它所有可能的取值都代进去算一遍：
  // 选的方案会不会变，价格会差多少。会改变方案的先问，其次是价格差得多的；都影响不大就不问。
  const DOMAIN = { can_stock: ['yes', 'no'], category: ['apparel', 'earphones', 'bags'], priority: ['price', 'speed'] };
  function influence(D, s, slot) {
    const others = Object.keys(DOMAIN).filter((k) => k !== slot && s[k] === undefined);
    let combos = [{}];
    for (const k of others) combos = combos.flatMap((c) => DOMAIN[k].map((v) => ({ ...c, [k]: v })));
    let flips = 0, spread = 0;
    for (const c of combos) {
      const got = DOMAIN[slot].map((v) => { const r = choose(D, { ...s, ...c, [slot]: v }); return { plan: r.plan || 'none', total: r.plan ? r.rows[r.plan].total : null }; });
      if (new Set(got.map((g) => g.plan)).size > 1) { flips += 1; continue; }
      const t = got.map((g) => g.total).filter((x) => x !== null);
      if (t.length > 1) spread = Math.max(spread, (Math.max(...t) - Math.min(...t)) / Math.min(...t));
    }
    return { slot, flips: flips / combos.length, spread };
  }
  function questions(D, s, useful) {
    if (s.country === undefined || s.country === 'other') return [];
    return useful.filter((k) => k in DOMAIN && s[k] === undefined).map((k) => influence(D, s, k))
      .filter((x) => x.flips > 0 || x.spread >= D.policy.ask_if_price_changes_by)
      .sort((a, b) => b.flips - a.flips || b.spread - a.spread);
  }

  // ---- 会失败的工具 ----
  const fail = (env, tool) => (env && env.fail && env.fail[tool] ? { ok: false, error: env.fail[tool] } : null);
  const addDays = (iso, n) => { const d = new Date(iso + 'T00:00:00Z'); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
  const daysBetween = (a, b) => Math.round((new Date(b + 'T00:00:00Z') - new Date(a + 'T00:00:00Z')) / 86400000);

  function quote(D, s, env) {
    const f = fail(env, 'quote');
    if (f) return f;
    if (D.policy.today > D.offers.source.valid_until) return { ok: false, error: 'expired' };
    return { ok: true, ...choose(D, s), country: s.country, area: D.offers.countries[s.country].area, valid_until: D.offers.source.valid_until };
  }

  function formalities(D, s, env) {
    const f = fail(env, 'quote');
    if (f) return f;
    const plan = s.plan || 'direct', cat = s.category || 'mix';
    const p = D.offers.countries[s.country].plans[plan];
    const items = p.notes.map((id) => D.offers.notes[id]).filter((n) => !n.only || n.only.includes(cat));
    return { ok: true, plan, category: cat, items, tax_unverified: p.tax_unverified };
  }

  function findOrder(D, state, id) {
    return state.orders[id] || D.orders.orders.find((o) => o.id === id) || null;
  }
  function track(D, state, id, env) {
    const f = fail(env, 'track');
    if (f) return f;
    const o = findOrder(D, state, id);
    if (!o) return { ok: false, error: 'not_found' };
    if (o.customer !== state.customer) return { ok: false, error: 'not_yours' };
    const p90 = D.offers.countries[o.country].plans[o.plan].p90;
    const due = o.shipped ? addDays(o.shipped, Math.ceil(p90)) : null;
    const eta = o.new_date || due;
    return { ok: true, order: o, p90, due, eta, late: due && !o.delivered ? Math.max(0, daysBetween(due, D.policy.today)) : 0 };
  }

  // 折扣只打在运费上，上限按每月件量分档
  function discount(D, s, env) {
    const f = fail(env, 'quote');
    if (f) return f;
    const tier = [...D.policy.discount_tiers].reverse().find((t) => s.monthly_volume >= t.min_monthly);
    const max = tier ? tier.max_pct : 0;
    const want = s.discount_pct;
    const pct = want === undefined ? max : Math.min(want, max);
    const r = choose(D, s);
    if (!r.plan) return { ok: true, max, pct: 0, over: want > max, choice: r };
    const row = r.rows[r.plan], freight = cents(row.freight * (1 - pct / 100));
    return { ok: true, max, pct, over: want !== undefined && want > max, choice: r, freight, total: cents(freight + row.tax), first_tier: D.policy.discount_tiers[0].min_monthly };
  }

  function createOrder(D, state, a, env) {
    const f = fail(env, 'create_order');
    if (f) return f;
    const id = 'TS' + (9001 + state.made);
    const order = { id, customer: state.customer, country: a.country, category: a.category, qty: a.qty, plan: 'direct', shipped: null, delivered: null, status: 'waiting', where: '还在深圳仓，等着发货', address: a.address || null, unit: a.unit, total: a.total };
    return { ok: true, order };
  }

  // 改地址、改时间：已经在派送或签收的不能改
  const editable = (o) => ['waiting', 'flying', 'customs', 'held'].includes(o.status);
  function changeOrder(D, state, id, patch, env) {
    const f = fail(env, 'change_order');
    if (f) return f;
    const o = findOrder(D, state, id);
    if (!o || o.customer !== state.customer || !editable(o)) return { ok: false, error: 'not_allowed' };
    return { ok: true, order: { ...o, ...patch } };
  }
  function lastDelivered(D, state) {
    return D.orders.orders.filter((o) => o.customer === state.customer && o.delivered).sort((a, b) => (a.delivered < b.delivered ? 1 : -1))[0] || null;
  }

  PSA.tools = { choose, stockAllowed, influence, questions, quote, formalities, track, discount, createOrder, changeOrder, editable, lastDelivered, addDays, daysBetween, cents };
  if (typeof module !== 'undefined' && module.exports) module.exports = PSA.tools;
})(typeof globalThis !== 'undefined' ? globalThis : this);
