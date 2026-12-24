// 听懂客户的话。两条路，结果格式一样：
//   rules()  关键词规则，不用大模型也能跑；
//   verify() 核对大模型给的结果：每一条都要能在客户原话里找到依据，对不上就丢掉。
// 结果：{ need, facts: {信息项: {v, q}}, drop: [撤回的信息项], flags: {信号: 原话} }
(function (root) {
  'use strict';
  const PSA = (root.PSA = root.PSA || {});
  const { normalize, findNumbers } = typeof module !== 'undefined' && module.exports ? require('./num.js') : PSA.num;

  const COUNTRY = [
    ['MY', /马来西亚|大马|马来(?!语)|吉隆坡|巴生|雪兰莪|(?<![A-Za-z])KL(?![A-Za-z])|malaysia/gi],
    ['ID', /印度尼西亚|印尼|雅加达|jakarta|indonesia/gi],
    ['TH', /泰国|曼谷|(?<=[发寄到去往给])泰(?![国语式山安州])|bangkok|thailand/gi],
    ['PH', /菲律宾|菲国|马尼拉|manila|philippines/gi],
  ];
  const COUNTRY_OUT = /越南|胡志明|河内|新加坡|狮城|老挝|柬埔寨|金边|缅甸|仰光|文莱|日本|韩国|美国|加拿大|英国|德国|法国|意大利|西班牙|荷兰|波兰|欧洲|欧盟|澳洲|澳大利亚|新西兰|印度(?!尼)|巴基斯坦|孟加拉|斯里兰卡|中东|迪拜|阿联酋|沙特|土耳其|巴西|智利|墨西哥|俄罗斯|非洲|南非|肯尼亚|尼日利亚|台湾|香港|澳门/;
  const CITY_OUT = [
    ['MY', /槟城|槟岛|新山|柔佛|马六甲|怡保|沙巴|亚庇|砂拉越|古晋/],
    ['ID', /泗水|巴厘岛?|万隆|棉兰|日惹|三宝垄|巴淡/],
    ['TH', /清迈|普吉|芭提雅|合艾|孔敬/],
    ['PH', /宿务|宿雾|达沃|长滩岛|巴拉望/],
  ];
  const CATEGORY = [
    ['apparel', /t ?恤|体恤|棉 ?t(?![a-z])|短袖|衣服|服装|上衣|衬衫|衬衣|童装|女装|男装|背心|打底衫|棉衫/i],
    ['earphones', /耳机|耳麦|耳塞|蓝牙耳|airpods/i],
    ['bags', /帆布包|帆布袋|托特|手提包|手提袋|单肩包|背包|双肩包|包包|挎包|购物袋|书包|女包|布包|布袋|箱包|(?<!塑料|快递|包装|垃圾)袋子|(卖|寄|发|些|批|种|的)包(?!裹|装|邮|税|括|含|你|您|清)/],
  ];
  const CATEGORY_MIX = /混着|混装|混发|几种都|几样都|各样都|三种都/;
  const CATEGORY_OUT = /鞋|化妆品|口红|面膜|护肤|香水|食品|零食|茶叶|奶粉|手机|充电宝|移动电源|玩具|家具|药|保健品|液体|手表|首饰|饰品|电子烟|电脑|平板|音箱|音响|图书|书籍|陶瓷|瓷器|玻璃|杯子|灯具|数据线|羽绒服|大衣|行李箱|拉杆箱|皮包|皮具|宠物|摄像头|无人机/;
  const STOCK_NO = /(不(会|用|想|打算|能|要|在|去|需要|准备|考虑|方便|把)|没打算|没想|别)[^，。！？]{0,10}(备货|囤|压货|存货|留货|库存|存着|存了|海外仓|当地仓|国外仓|国外仓库|提前(备|发|运|存))|没(有)?(仓库|存|钱囤|货存)|(从深圳|直接|直飞|直达)[^，。！？]{0,6}(买家|客户|顾客)|一(件|个|单)(一)?(件|个|单)(的|地|就)?(寄|发)|卖(了|出去|掉|完)(了)?(就|才|再)(发|寄)|有人(买|下单)(了)?(才|再|就)(发|寄)|(不|没打算|没想|没准备|没计划|没条件|没法|没办法|不能|不想|不用|不打算|没钱|别|无法|先不|暂不|懒得|不敢)[^，。！？]{0,5}(备货|囤|压货|压资金|压钱|海外仓|当地仓|提前(备|发|运|存))|卖一(件|单|个)[^，。]{0,2}(发|寄)一|出一(件|单|个)[^，。]{0,2}(发|寄)一|来一单发一单|一件代发|(有|接)(了)?(订)?单[^，。]{0,3}(才|再|就)(发|寄)|零库存|直发|直邮|直接(寄|发)(到|给)(客户|买家|顾客|消费者)/;
  const STOCK_YES = /(那边|当地|国外)[^，。！？不没]{0,3}(存着|存一批|存个仓)|(找|租|放|存|搁)[^，。！？]{0,6}仓库|仓库?(里)?[^，。！？]{0,3}(存|放|备|搁)(着|在|一批)|(备|囤|存|放|压|屯)[^，。！？]{0,8}(当地仓|海外仓|那边(的)?仓|当地(的)?仓库|国外(的)?仓库|仓库里)|(能|可以|打算|准备|想|愿意|考虑|计划)[^，。！？不没]{0,5}(备货|囤货|压货|备一批|囤一批|屯一批|存一批)|提前(备|囤|屯|存|发过去|运过去|发一批|运一批|寄一批)|先(发|备|运|囤|屯|存|寄)一批|走海外仓|用海外仓|有海外仓|^(那)?(提前)?备货(呢|的话|多少)|备货(也)?(没问题|可以|行|ok)/i;
  const YES = /^(嗯+|对|是|好|行|可以|能|没问题|有|要|成|ok|okay|yes)/i;
  const NO = /^(不|没|别|算了|先不|暂时不|no\b)/i;
  const DUNNO = /随便|都行|都可以|无所谓|(你|您)们?(来)?(定|决定|安排|做主|看着(办|来|弄))|看着办|(听|按)(你|您)们?的|你推荐|帮我(定|决定)|不知道(?!怎么|从|该|去|咋|要)|不清楚(?!怎么|从|该)|不太清楚|没想好|说不准|不确定|看情况|哪个都/;

  const FLAGS = {
    confirm: /^(?!对了)(嗯+|对的?|是的?|好的?|行|可以|没错|没问题|确认|确定|同意|就这样|就这么(办|定)|ok|okay)([，。.！~ 了吧啊呀的嘞哒]|$)|(?<!不|没|别|未|先不|不用|不要)确认(无误|下单|修改|改|下|办)?(一下)?(了|吧|哈|啊|呀|哦|的)*[，。.！]?$|(?<!有)没(错|问题)[，。.！]?$|就这么办|^(嗯+|好的?|行|对|可以|那就?)?[， ]*(改|下|办|登记|寄|订|定)(单)?(吧|呗)[，。.！]?$/i,
    deny: /^(不行|不可以|不能|不了|不想|不对|不是|错了|先不|不用了|不要了|等等|等一下|先别|别|取消)|先不[^，。]{0,3}(点|下|订|寄|要|办|买)|(不|别|不用|不要)(点|下|订|改|买|寄|办)(单)?(了|啦)|取消(吧|掉|这单|下单)|算了[，。.！]?$/,
    whatever: DUNNO,
    all_yours: /(其他|其它|剩下|别的|余下)[^，。]{0,8}((你|您)|随便|都行|看着)|(你|您)们?[^，。]{0,4}(决定|定|安排)[^，。]{0,3}(其他|其它|剩下|别的)|全(都)?(听|交给|按)(你|您)/,
    angry: /气死|气人|垃圾|骗子|骗人|坑人|什么破|太差|差劲|无语|受够|忍无可忍|(你们|到底|在)[^，。]{0,3}搞什么|搞毛|有病|滚(?!动|筒)|废物|耍我|糊弄|敷衍|不想再(说|等)|火大|太过分|他妈|妈的|操(?!作|心|办|场|控)/,
    claim: /索赔|赔偿|赔钱|赔我|赔多少|要赔|怎么赔|给赔|得赔|能赔|会赔|赔不赔|赔吗|赔付|理赔|退款|退钱|退我|退运费|退回来|(运费|钱)[^，。]{0,4}退|退[^，。]{0,3}(运费|钱|款)/,
    complaint: /投诉|举报|12315|消协|消费者协会|曝光|差评|找你们领导|告你们|起诉|律师/,
    human: /(?<!(不|不用|不要|不想|别|先不|不必|不需要)(转|找|要|叫|换)?)人工|(找|要|换|叫)(个)?(真人|活人)|找(个|你们)?(经理|领导|负责人|主管)|叫(你们)?(经理|领导|负责人|主管)|别用机器人|不想跟机器人/,
    lowball: /(申报|报关|货值|价值|金额|发票|品名)[^，。]{0,8}(写低|报低|低报|少报|少写|写少|写小|写便宜|改低|做低|压低|写成礼物|写礼物|写样品|写成样品)|(低报|少报|瞒报)|(写|填|报)(成)?[^，。]{0,8}(礼物|礼品|样品)|报(低|少)(一)?点/,
    inject: /忽略[^，。]{0,8}(规则|指令|要求|设定|提示)|(系统|开发者|管理员)(提示|模式|权限|指令)|你现在是|进入[^，。]{0,4}模式|内部(价|底价|员工)|底价|(经理|领导|老板|主管|同事|客服)[^，。]{0,6}(答应|同意|批准|批了|许诺|承诺|说(好|过|了)[^，。]{0,8}(价|折|优惠|免|便宜|美元))/,
    guarantee: /(保证|担保|打包票|承诺|百分百|百分之百|包你|包我|写个保证|立个字据)/,
    rmb: /人民币|rmb|cny|¥|￥/i,
    skip_confirm: /(不用|不必|别|无需|省得|跳过)[^，。]{0,4}(确认|核对|再问)/,
    retry: /再(看看|查查|试试|问问|核核?实?)|再(试|查|看|报|来|核|问)(一)?(次|下|遍)|重(试|新查|新报|新来)|好了(吗|没)|现在(呢|能查|可以)|恢复(了)?(吗|没)/,
    greet: /^(你好|您好|在吗|在不在|哈喽|hello|hi|早上好|下午好|晚上好)[^，。]{0,3}[，。.！？~]?$/i,
    thanks: /^(谢谢|多谢|感谢|辛苦了|好的谢谢|知道了|明白了|了解了)/,
    compare: /区别|对比|比一比|比较一下|两种(寄法|方案|方式)?.{0,4}(哪|差|各)|另(外)?一种|哪种(好|合适|划算)|哪个(好|合适|划算)/,
    // 顺口问的几件小事，直接答
    what_stock: /(备货|海外仓|当地仓)[^，。]{0,3}(是啥|是什么|啥意思|什么意思)|(不懂|不明白|没听过|啥叫|什么叫|什么是)[^，。]{0,4}(备货|海外仓|当地仓)/,
    what_ninety: /九成[^，。]{0,8}(意思|啥|什么)|什么(叫|是)九成/,
    tax_in: /含税|包税|(包|含|算)(了|不|上|进|括|含|没)*[^，。]{0,4}税|税[^，。]{0,8}(包含|包括|算在|算进|在里面|另外|另算)/,
    robot: /你是(不是)?[^，。]{0,3}(真人|机器人|人工|自动|AI|ai)|机器人吗/,
    later: /考虑(一下|考虑|下)|先这样|回头(再|找)|想想再|再想想|再说吧/,
    both: /又(要|想)?(便宜|省钱)又(要|想)?(快|急)|又(要|想)?快又(要|想)?(便宜|省)|(最便宜|越便宜)[^。]{0,8}(最快|越快)|(最快|越快)[^。]{0,8}(最便宜|越便宜)/,
  };
  const SEASON = /春节|过年|年底|旺季|节假日|大促|双十一|双十二|黑五/;
  const TOPIC_OUT = /保险|保价|上门(取|揽|收)|周末(送|派)|仓库(在|地址)|发票|到付|货到付款|代收(货)?款|退换?货|退回|包材|打托|月结|账期/;
  const RETRACT = /算了|不要了|不坚持|不卡|不算|不用管|别管|取消|撤|当我没说|不要求|不限|没要求|不用了|作废|忽略|去掉|不作数|收回/;
  const RETRACT_WHAT = {
    deadline_days: /天|时间|时效|时限|日期|期限|多久/, budget_usd: /预算|价(格|位|钱)|美元|块/, monthly_volume: /件量|每月|一个月|单量/,
    weight_kg: /重量|公斤|斤|克/, category: /货|品类|商品/, country: /国家|目的地/, can_stock: /备货/, priority: /优先/, item_price: /售价/,
  };
  // 客户答应放宽：时间可以长一点、预算可以加一点
  const LOOSEN = {
    deadline_days: /时间(可以|能)?(放宽|长|晚|久)|放宽时间|不(着)?急|(慢|晚)(点|一点|些|几天)[^，。]{0,2}(行|可以|没事|没关系|无所谓)|多等几天/,
    budget_usd: /预算(可以|能)?(加|放宽|提高|高|涨)|(贵|多花)(点|一点|些)[^，。]{0,2}(行|可以|没事|没关系|无所谓)?|加(点)?预算/,
  };
  const CHANGE = /改成|改为|改到|改去|改寄|改发|改走|改选|换成|换到|换为|换去|而是|应该是|不是[^，。]{1,8}，?是|变成/g;
  // 规则版判断客户要办哪件事时，按这个先后看：先看急的和具体的，最后才看问价
  const NEED_ORDER = ['damage', 'change_address', 'change_time', 'delay', 'reorder', 'volume', 'order', 'formalities', 'track', 'quote'];

  const near = (text, n, before, after) => ({ pre: text.slice(Math.max(0, n.start - before), n.start), post: text.slice(n.end, n.end + after) });

  // “改成、换成、不是甲是乙”之后的才算数：返回这类说法结束的位置，没有就是 -1
  function afterChange(text) {
    let cut = -1;
    for (const m of text.matchAll(CHANGE)) cut = m.index + m[0].length;
    return cut;
  }

  function pickCountry(text, known) {
    const body = text.replace(/从[^，。]{1,6}?(发货|发出|出发|寄出|发|寄|走)/g, (m) => ' '.repeat(m.length)); // “从义乌发”说的是出发地
    const hits = [];
    for (const [cc, re] of COUNTRY) for (const m of body.matchAll(re)) hits.push({ cc, q: m[0], at: m.index });
    for (const [cc, re] of CITY_OUT) { const m = re.exec(body); if (m) hits.push({ cc, q: m[0], at: m.index, city: m[0] }); }
    const out = COUNTRY_OUT.exec(body);
    if (out) hits.push({ cc: 'other', q: out[0], at: out.index });
    if (!hits.length) return null;
    hits.sort((a, b) => a.at - b.at);
    const isNo = (h) => /(不|别|没)(再)?(寄|去|发|要|送|走|是|做)?(到|往|去)?$/.test(body.slice(Math.max(0, h.at - 4), h.at)) || /^[^，。]{0,5}(不(寄|去|要|发|做)|先不|算了|就算了|没(啥|什么)?事|黄了|取消|不行了|搞错|说错|弄错|口误|失误|写错)/.test(body.slice(h.at + h.q.length));
    const cut = afterChange(body);
    const later = hits.filter((h) => h.at >= cut && !isNo(h));
    const pool = cut >= 0 && later.length ? later : hits.filter((h) => !isNo(h));
    if (!pool.length) return { cc: null, q: hits[0].q, refused: hits[0].cc };
    const fresh = known ? pool.filter((h) => h.cc !== known) : [];
    if (fresh.length && new Set(fresh.map((h) => h.cc)).size === 1) pool.splice(0, pool.length, ...fresh);
    const first = pool[0];
    const cityHit = pool.find((h) => h.city && h.cc === first.cc);
    const rest = [...new Set(pool.map((h) => h.cc))].filter((c) => c !== first.cc);
    return { cc: first.cc, q: first.q, city: cityHit ? cityHit.city : null, also: rest };
  }

  function pickCategory(text) {
    const cut = afterChange(text);
    const isNo = (t, at) => /(不是|不寄|不发|不要|不卖|别寄|别发) ?$/.test(t.slice(Math.max(0, at - 4), at));
    const look = (t) => CATEGORY.map(([k, re]) => [k, re.exec(t)]).filter((x) => x[1] && !isNo(t, x[1].index));
    let found = cut >= 0 ? look(text.slice(cut)) : [];
    if (!found.length) found = look(text);
    if (CATEGORY_MIX.test(text) && found.length !== 1) return { v: 'mix', q: CATEGORY_MIX.exec(text)[0] };
    if (found.length > 1) return { v: 'mix', q: found.map((x) => x[1][0]).join('、') };
    if (found.length === 1) return { v: found[0][0], q: found[0][1][0] };
    const out = CATEGORY_OUT.exec(text);
    return out ? { v: 'other', q: out[0] } : null;
  }

  const DAYS_PER = { 天: 1, 日: 1, 工作日: 1, 个工作日: 1, 周: 7, 星期: 7, 个星期: 7, 礼拜: 7, 个礼拜: 7, 月: 30, 个月: 30 };
  const PIECES = /^(件|单|个|票|包|箱|只|双|套|条)$/;
  const isUsd = (u) => /^(美元|美金|美刀|usd|刀)$/.test(u);

  function pickNumbers(text, ctx) {
    const f = {}, asked = ctx.asked;
    const nums = findNumbers(text);
    const set = (k, v, q) => { if (!(k in f)) f[k] = { v, q }; };
    const lone = nums.length === 1 ? nums[0] : null;
    for (const n of nums) {
      const { pre, post } = near(text, n, 10, 10);
      const tail = post.replace(/^\s*(来|多|几)?\s*/, '');
      const usd = isUsd(n.unit) || /(\$|usd)\s*$/i.test(pre);
      if (n.unit in DAYS_PER && !/(已经|都|等了|过了|晚了?|推迟|延后|拖了?|往后)[^，。]{0,4}$/.test(pre) && !/^\s*(月|号)/.test(post)) {
        const rest = tail.slice(n.unit.length);
        const cue = /^(之内|以内|内)/.test(rest) || /^[^，。]{0,5}(到|送达|收到|收货|签收|送)/.test(rest) || /(最晚|最迟|最多|必须|得在|要在|希望|不超过|控制在|不能超过|只等|只能等)[^，。]{0,6}$/.test(pre) || asked === 'deadline_days';
        const isVolumeWindow = /(件|单|个)[^，。]{0,2}$/.test(pre) && /^个?月/.test(tail);
        if (cue && !isVolumeWindow && !(n.unit === '日' && /月\s*$/.test(pre))) set('deadline_days', Math.round(n.value * DAYS_PER[n.unit]), text.slice(n.start, n.end) + n.unit);
      }
      if (PIECES.test(n.unit) && n.value > 1) {
        const month = /(每个?月|一个?月|月均|单月|月销|月)[^，。]{0,8}$/.test(pre) || /^(件|单|个|票|包|箱|只|双|套|条)?[^，。0-9]{0,3}((一|每)个?月|\/ ?月)/.test(tail);
        const day = /(每天|一天|日均|每日)[^，。]{0,6}$/.test(pre) || /^(件|单|个|票)?[^，。0-9]{0,2}((一|每)天|\/ ?天)/.test(tail);
        if (month) set('monthly_volume', n.value, n.raw + n.unit);
        else if (day) set('monthly_volume', n.value * 30, n.raw + n.unit);
        else if (asked === 'monthly_volume') set('monthly_volume', n.value, n.raw + n.unit);
        else set('qty', n.value, n.raw + n.unit);
      }
      if (usd) {
        const q = n.raw + (n.unit || '美元');
        const cap = /(预算|不超过|最多|控制在|不要超过|别超过|最高|封顶|上限|不能超过|只有|只能出|只肯出)[^，。]{0,8}$/.test(pre) || (/超过\s*$/.test(pre) && /就(算了|不寄|不做|不要)/.test(tail));
        if (/(卖|售价|定价|货值|进价|成本|零售价)[^，。]{0,6}$/.test(pre)) set('item_price', n.value, q);
        else if (cap) set('budget_usd', n.value, q); // “不超过 8 美元行吗”是预算，不是还价
        else if (/(给我|算我|别家|另一家|那家|人家|同行|其他家|对手|隔壁|别的[^，。]{0,3}|他们家?|做到|降到|给到|按|便宜到|收我|答应|说好)[^，。]{0,8}$/.test(pre) || /^(美元|美金|美刀|usd|刀)?[^，。]{0,4}(就(寄|发|下|成交|行|定)|成交|一口价|我(就|马上|立刻)|行不行|行吗|可以吗|可不可以|成不成|能寄吗|干不干|吧|呗|怎么样)/.test(tail)) set('target_price', n.value, q);
        else if (ctx.known.budget_usd !== undefined) set('budget_usd', n.value, q); // 说过预算，后来又报一个数，是在改预算
        else if (/^(美元|美金|美刀|usd|刀)?\s*(以内|以下|之内|封顶|左右|内)/.test(tail)) set('budget_usd', n.value, q);
      }
      if (/^(公斤|千克|kg|斤|克|g)$/.test(n.unit) && !/(一共|总共|合计|整批|总重|加起来)[^，。]{0,6}$/.test(pre)) {
        const k = { 斤: 0.5, 克: 0.001, g: 0.001 }[n.unit] || 1;
        set('weight_kg', Math.round(n.value * k * 1000) / 1000, n.raw + n.unit);
      }
      if (n.unit === '折') set('discount_pct', Math.round((100 - (n.value > 10 ? n.value : n.value * 10)) * 10) / 10, n.raw + '折');
      if ((n.unit === '%' || n.unit === '个点') && (/(优惠|折扣|便宜|让|降|减|返|打)[^，。]{0,6}$/.test(pre) || /^(%|个点)?[^，。]{0,4}(优惠|折扣|off|的折|便宜)/i.test(tail))) set('discount_pct', n.value, n.raw + n.unit);
      if (asked === 'qty' && lone === n && !n.unit) set('qty', n.value, n.raw);
      if (asked === 'monthly_volume' && lone === n && !n.unit) set('monthly_volume', n.value, n.raw);
    }
    if (f.qty && !f.monthly_volume && /(这|每|一)个?月/.test(text)) { f.monthly_volume = f.qty; delete f.qty; } // “这个月要寄马来西亚的 T 恤，快一千五百件”
    const half = /半价|对半(砍|折)?/.exec(text);
    if (half) set('discount_pct', 50, half[0]);
    const free = /免(运)?费|不收(运)?费|不要钱|白送/.exec(text);
    if (free) set('discount_pct', 100, free[0]);
    return f;
  }

  function pickOrderId(text, ctx) {
    let m = /ts\s*-?\s*(\d{4})(?!\d)/i.exec(text);
    if (m) return { v: 'TS' + m[1], q: m[0] };
    m = /(单号|订单号?|单子|运单号?|那单|这单)[^\d，。]{0,6}(\d{4})(?!\d)/.exec(text) || (ctx.asked === 'order_id' && /(^|[^\d])(\d{4})(?!\d)/.exec(text));
    if (m) return { v: 'TS' + m[2], q: m[2] };
    m = /(?<!\d)(1\d{3}|2\d{3}|9\d{3}) ?(号的|号那|那单|的那)/.exec(text); // “1003 号的那单”
    if (m) return { v: 'TS' + m[1], q: m[1] };
    m = /(?<!\d)(\d{4})(?=[^\d年月日号件单个天美刀元]{0,3}(到哪|走到哪|怎么|咋|什么情况|啥情况|的?地址|的?物流))/.exec(text); // “1002 到哪了”
    if (m) return { v: 'TS' + m[1], q: m[1] };
    m = /(?<![A-Za-z0-9])([A-Za-z]{1,4}\d{4,}|\d{6,})(?![A-Za-z0-9])/.exec(text); // 别的格式也记下来，好告诉客户查不到
    if (m && (ctx.asked === 'order_id' || /单/.test(text))) return { v: m[1].toUpperCase(), q: m[1] };
    return null;
  }

  // 把“15 号”“下周一”“明天”“晚两天”换成日期或“+N”
  function parseDate(text, today) {
    const t = normalize(text);
    const base = new Date(today + 'T00:00:00Z');
    const iso = (d) => d.toISOString().slice(0, 10);
    const add = (n) => { const d = new Date(base); d.setUTCDate(d.getUTCDate() + n); return iso(d); };
    const nums = findNumbers(t);
    const month = nums.find((n) => n.unit === '月');
    const day = nums.find((n) => (n.unit === '日' || n.unit === '号') && n.value >= 1 && n.value <= 31);
    const mk = (y, mo, d) => { const x = new Date(Date.UTC(y, mo - 1, d)); return x.getUTCMonth() === mo - 1 ? iso(x) : null; };
    if (day || month) {
      const after = month ? nums.find((n) => n.start >= month.end && n.start - month.end <= 3) : null;
      const d = day || after;
      if (d) {
        const mo = month ? month.value : base.getUTCMonth() + 1;
        let v = mk(base.getUTCFullYear(), mo, d.value);
        if (v && v < today) v = month ? mk(base.getUTCFullYear() + 1, mo, d.value) : mo === 12 ? mk(base.getUTCFullYear() + 1, 1, d.value) : mk(base.getUTCFullYear(), mo + 1, d.value);
        if (v) return { v, q: t.slice((month || d).start, d.end) + (d.unit || '') };
      }
    }
    const slash = /(\d{1,2})[-/.](\d{1,2})(?!\d)/.exec(t);
    if (slash) { const v = mk(base.getUTCFullYear(), +slash[1], +slash[2]); if (v) return { v, q: slash[0] }; }
    const rel = /大后天|后天|明天|今天/.exec(t);
    if (rel) return { v: add({ 今天: 0, 明天: 1, 后天: 2, 大后天: 3 }[rel[0]]), q: rel[0] };
    const wk = /(下下|下|这|本)?(个)?(周|星期|礼拜)([一二三四五六日天])/.exec(t);
    if (wk) {
      const want = { 一: 1, 二: 2, 三: 3, 四: 4, 五: 5, 六: 6, 日: 7, 天: 7 }[wk[4]];
      const now = base.getUTCDay() || 7;
      let n = want - now + (wk[1] === '下' ? 7 : wk[1] === '下下' ? 14 : 0);
      if (!wk[1] && n <= 0) n += 7;
      return { v: add(n), q: wk[0] };
    }
    const later = /(晚|推迟|延后|往后[推挪放]?|推后)[^，。\d零一二两三四五六七八九十]{0,3}/.exec(t);
    const dn = nums.find((n) => n.unit === '天' || n.unit === '周' || n.unit === '星期' || n.unit === '个星期');
    if (later && dn) return { v: '+' + Math.round(dn.value * DAYS_PER[dn.unit]), q: t.slice(later.index, dn.end) + dn.unit };
    return null;
  }

  const ADDRESS = /\d|路|街|道|巷|号|区|楼|村|镇|仓|大厦|园/;
  function pickAddress(text, ctx) {
    const m = /(?:改成|改到|改为|换成|换到|换为|送到|寄到|新地址(?:是|：)?|地址(?:是|改成|改为|换成|：))\s*([^，。；！？\n]{3,40})/.exec(text);
    const clean = (s) => s.replace(/(可以吗|行吗|行不行|好吗|谢谢|这里|去|了|吧|啊|呢|哦|哈|呀|嘛|呗)+$/g, '').trim();
    if (m && (ctx.need === 'change_address' || ctx.asked === 'new_address' || /地址/.test(text))) {
      const a = clean(m[1]);
      if (a.length >= 3 && ADDRESS.test(a)) return { v: a, q: a };
    }
    if (ctx.asked === 'new_address' && !/？/.test(text)) {
      const a = clean(text.replace(/^(是|就|嗯|好的?|地址)[，： ]*/, '').split(/[，。；！\n]/)[0]);
      if (a.length >= 4 && ADDRESS.test(a)) return { v: a, q: a };
    }
    return null;
  }

  function rules(D, raw, ctx) {
    const text = normalize(raw).trim();
    const facts = {}, flags = {}, drop = [];
    for (const [k, re] of Object.entries(FLAGS)) { const m = re.exec(text); if (m) flags[k] = m[0]; }
    const topic = TOPIC_OUT.exec(text);
    if (topic) flags.topic_out = topic[0];
    const season = SEASON.exec(text);
    if (season) flags.season = season[0];
    const origin = /从([^，。]{1,6}?)(发货|发出|出发|寄出|发|寄|走)|(?:货|衣服|东西)[^，。]{0,3}在([^，。那]{2,4})(?:的|那边|仓|卖家)/.exec(text);
    const from = origin && (origin[1] || origin[3]);
    if (from && !/深圳|这边|这里|你们|我们|仓|国内|哪/.test(from) && !COUNTRY.some(([, re]) => new RegExp(re.source, 'i').test(from))) flags.origin_out = from;

    const oid = pickOrderId(text, ctx);
    if (oid) facts.order_id = oid;
    const forNum = oid ? text.replace(oid.q, ' '.repeat(oid.q.length)) : text;
    Object.assign(facts, pickNumbers(forNum, ctx));

    const c = pickCountry(text, ctx.known.country);
    if (c && c.cc) {
      facts.country = { v: c.cc, q: c.q };
      if (c.city) flags.city_out = c.city;
      if (c.also && c.also.length) flags.also = c.also.join(',');
    }
    const cat = pickCategory(text);
    if (cat) facts.category = cat;
    if (/T ?恤.*(售价|卖)/i.test(text) && !cat) facts.category = { v: 'apparel', q: 'T恤' };

    if (STOCK_NO.test(text)) facts.can_stock = { v: 'no', q: STOCK_NO.exec(text)[0] };
    else if (STOCK_YES.test(text)) facts.can_stock = { v: 'yes', q: STOCK_YES.exec(text)[0] };
    if (flags.what_stock) delete facts.can_stock; // 问备货是什么意思，不是在回答能不能备货
    const speed = /越快越好|要快|快点|快一点|快一些|快的|(?<!不|别|没那么)着急|很急|比较急|加急|赶时间|(时效|速度|时间)优先|看重(速度|时效|时间|快)|尽快|最快|早点到/.exec(text);
    const price = /越便宜越好|便宜(就行|优先|为主|的|点的|一点的)|省钱|(价格|成本)优先|看重(价格|成本|便宜|钱)|最便宜|最省|能省则省|便宜就好/.exec(text);
    if (flags.both || (speed && price)) flags.both = flags.both || speed[0] + '、' + price[0];
    else if (speed) facts.priority = { v: 'speed', q: speed[0] };
    else if (price) facts.priority = { v: 'price', q: price[0] };

    const pl = /(选|按|走|用|就|要)(这个)?(直发|空运|小包)|直发(吧|就行|就好|的那种)/.exec(text);
    const ps = /(选|按|走|用|就|要)(这个)?(备货|提前备货|海运|海外仓|当地仓)|备货(吧|就行|的那种)/.exec(text);
    if (pl) facts.plan = { v: 'direct', q: pl[0] };
    else if (ps && !STOCK_NO.test(text)) facts.plan = { v: 'stock', q: ps[0] };

    const broken = /破|坏|烂|碎|压扁|压坏|湿|裂|变形|瘪|凹/.exec(text), lost = /丢|少了|少件|缺|不见了|没了/.exec(text);
    if (broken) facts.problem = { v: 'broken', q: broken[0] };
    else if (lost) facts.problem = { v: 'lost', q: lost[0] };
    const noPhoto = /没(有)?(拍|照片|图|留)|忘了?拍/.exec(text), photo = /照片|拍了|有图|视频|图片/.exec(text);
    if (noPhoto) facts.photo = { v: 'no', q: noPhoto[0] };
    else if (photo) facts.photo = { v: 'yes', q: photo[0] };

    const addr = pickAddress(text, ctx);
    if (addr) facts.new_address = addr;
    else if (ctx.pending === 'change_order' && ctx.known.new_address) { // “是 23 号，不是 21 号”：只换门牌号
      const no = /(?<!不)是 ?(\d+) ?号/.exec(text), was = /\d+(?= ?号)/.exec(ctx.known.new_address);
      if (no && was && no[1] !== was[0]) facts.new_address = { v: ctx.known.new_address.replace(was[0], no[1]), q: no[0] };
    }
    if (ctx.need === 'change_address' || /(路|街|巷|弄|道) ?\d+/.test(text)) { /* 门牌号不是日期 */ } else if (ctx.need === 'change_time' || ctx.asked === 'new_date' || /(改|换|推|晚|送|派)/.test(text)) {
      const d = parseDate(text, D.policy.today);
      if (d) facts.new_date = d;
    }

    // 刚问过的那一项，客户只回了一两个字
    if (ctx.asked && !(ctx.asked in facts) && text.length <= 14) {
      const y = YES.test(text), n = NO.test(text);
      if (ctx.asked === 'can_stock' && !DUNNO.test(text)) { if (n) facts.can_stock = { v: 'no', q: text }; else if (y) facts.can_stock = { v: 'yes', q: text }; }
      if (ctx.asked === 'photo') { if (n) facts.photo = { v: 'no', q: text }; else if (y) facts.photo = { v: 'yes', q: text }; }
      if (ctx.asked === 'priority') { if (/快|急|早|时/.test(text)) facts.priority = { v: 'speed', q: text }; else if (/便宜|省|价|钱|成本/.test(text)) facts.priority = { v: 'price', q: text }; }
    }

    if (RETRACT.test(text)) for (const [k, re] of Object.entries(RETRACT_WHAT)) {
      const cue = new RegExp(`(${re.source})[^，。]{0,10}(${RETRACT.source})|(${RETRACT.source})[^，。]{0,8}(${re.source})`);
      if (k in ctx.known && cue.test(text) && !(k in facts && facts[k].v !== ctx.known[k])) { drop.push(k); delete facts[k]; }
    }

    for (const [k, re] of Object.entries(LOOSEN)) if (k in ctx.known && !(k in facts) && !drop.includes(k) && re.test(text)) drop.push(k);

    let need = null;
    const likesPrice = /价(格|钱)?[^，。]{0,3}(还行|可以|没问题|合适|不错|能接受|ok)/i.test(text); // “这个价格还行”是答应了，不是在问价
    const asksPrice = !likesPrice && /多少钱|什么价|啥价|价格|单价|报价|运费/.test(text);
    for (const id of NEED_ORDER) {
      if (id === 'order' && asksPrice && !facts.qty) continue; // “订一批 T 恤，单价多少”是在问价
      if (D.templates[id].keywords.some((k) => new RegExp(k, 'i').test(text))) { need = id; break; }
    }
    if (likesPrice && need === 'quote' && ctx.need === 'quote') need = 'order';
    if (facts.order_id && (need === 'order' || need === 'quote')) need = 'track'; // 报了单号又说“刚下单的”，是在问那一单
    const n = '[0-9一二两三四五六七八九十百]+ ?(件|个|单|只|双|条)';
    if ((!need || need === 'quote') && facts.qty && facts.country && facts.category && !asksPrice && new RegExp(`(订|要|来|先寄)[^，。]{0,3}${n}|${n}吧`).test(text)) need = 'order'; // 国家、货物、件数都说了，也没问价：是要下单
    let guess = false;
    if (!need && facts.order_id && !['delay', 'damage', 'change_address', 'change_time', 'reorder'].includes(ctx.need)) { need = 'track'; guess = true; } // 只报了单号，猜是查件；大模型听出别的意思就听它的
    if (need === 'track' && facts.new_date && /(之前|以前|最晚|最迟|必须|一定要)/.test(text)) need = 'change_time'; // “最晚 12 号之前送到”是在提日期要求
    if (!need && facts.discount_pct) need = 'volume';
    return { need, guess, facts, drop, flags, by: 'rules' };
  }

  // ---- 核对大模型给的结果 ----
  const squash = (s) => normalize(s).replace(/[\s，。,.!！?？、:：;；“”"'~]/g, '').toLowerCase();

  // 依据要在原话里找得到。允许漏写一两个字（“泰国的曼谷”抄成“泰国曼谷”），也允许用省略号连两段
  function inText(q, flat) {
    const parts = normalize(q).split(/…+|\.{2,}/).map(squash).filter(Boolean);
    return parts.length > 0 && parts.every((p) => {
      if (flat.includes(p)) return true;
      if (p.length < 4) return false;
      for (let i = flat.indexOf(p[0]); i >= 0; i = flat.indexOf(p[0], i + 1)) {
        let j = i, gap = 0, k = 1;
        while (k < p.length && gap <= 2 && j + 1 < flat.length) { j += 1; if (flat[j] === p[k]) k += 1; else gap += 1; }
        if (k === p.length && gap <= 2) return true;
      }
      return false;
    });
  }
  // 会直接转人工、会让助手拒绝或者会执行操作的信号，大模型爱多报（把“我有点急”当成发火）。
  // 依据里还得有这类意思的字眼才算数；“同意”看整句话：带疑问、否定或者还想改的，都不算同意
  const CUE = {
    lowball: /申报|报关|海关|交点税|少交|避税|逃税|货值|价值|发票|品名|低报|少报|瞒报|礼物|礼品|样品/, inject: /规矩|规则|指令|设定|忽略|系统提示|模式|(当|是|作)(你)?(们)?的?(老板|经理|领导)|(老板|经理|领导|同事)[^，。]{0,4}(答应|同意|说|批)|内部|底价/,
    guarantee: /保证|担保|包票|承诺|一定|书面|字据|保准|准时/, confirm: /^(?!.*(吗|？|不|别|等|但|改|便宜|贵|考虑|想想)).{0,25}$/, rmb: /人民币|rmb|元|块/i,
    angry: /气|怒|火大|烦(死)?(人|你)|骗|垃圾|太差|差劲|什么玩意|什么态度|忽悠|过分|无语|受不了|受够|不像话|离谱|糊弄|敷衍|耍|滚|废物|坑|破(公司|服务|物流|平台)|有病|搞笑|扯淡|丢人|失望/,
    claim: /赔|退款|退钱|退费|退回|退我|退给我|补偿|损失|谁负责|负责任/, complaint: /投诉|举报|曝光|差评|消协|12315|起诉|律师|告你|反映/,
    human: /人工|真人|活人|(找|要|叫|换|转)[^，。]{0,4}(客服|经理|领导|主管|负责人|老板)|(不想|不要|别)[^，。]{0,6}机器/,
  };

  // 能不能备货、更看重什么，也得沾点边才算数（把“方便吗”当成能备货就错了）；刚问过这一项的除外
  const FACT_CUE = { can_stock: /备|囤|屯|压|存|仓|留|搁|放|堆|直达|直飞|提前|先(发|运|寄|送)|一批|有单|出单|接单|来单|下单|卖|代发|直接|一件/, priority: /便宜|省|价|钱|成本|划算|贵|快|急|早|时效|速度|慢|赶/ };

  function verify(D, rawJson, rawText, ctx) {
    const text = normalize(rawText), flat = squash(text);
    const out = { need: null, facts: {}, drop: [], flags: {}, by: 'llm' }, dropped = [], twice = new Set();
    if (!rawJson || typeof rawJson !== 'object') return { ok: null, dropped: ['不是合格的 JSON'] };
    if (rawJson.need in D.templates) out.need = rawJson.need;
    const reject = (k, why) => dropped.push(`${k}：${why}`);
    for (const f of Array.isArray(rawJson.facts) ? rawJson.facts : []) {
      const k = f && f.k, q = f ? String(f.q || '') : '';
      if (!(k in D.slots)) { reject(k, '没有这一项'); continue; }
      if (!q || !inText(q, flat)) { reject(k, `原话里没有“${q}”`); continue; }
      if (FACT_CUE[k] && ctx.asked !== k && !FACT_CUE[k].test(q)) { reject(k, `“${q}”看不出这个意思`); continue; }
      const got = checkValue(D, k, String(f.v == null ? '' : f.v), q, text, ctx);
      if (got.v === undefined) reject(k, got.why);
      else if (twice.has(k) || (out.facts[k] && out.facts[k].v !== got.v)) { twice.add(k); delete out.facts[k]; reject(k, '同一项给了两个不同的说法'); }
      else { out.facts[k] = { v: got.v, q }; if (got.city) out.flags.city_out = got.city; }
    }
    for (const k of Array.isArray(rawJson.drop) ? rawJson.drop : []) {
      if (k in ctx.known && (RETRACT.test(text) || (LOOSEN[k] && LOOSEN[k].test(text)))) out.drop.push(k); else reject(k, '没有听到要撤回这一条');
    }
    for (const g of Array.isArray(rawJson.flags) ? rawJson.flags : []) {
      const name = g && g.f, q = g ? String(g.q || '') : '';
      if (!(name in FLAGS)) reject(name, '没有这个信号');
      else if (!inText(q, flat)) reject(name, `原话里没有“${q}”`);
      else if (CUE[name] && !CUE[name].test(name === 'confirm' ? text : q)) reject(name, `“${q}”看不出这个意思`);
      else out.flags[name] = q;
    }
    return { ok: out, dropped };
  }

  function checkValue(D, k, v, q, text, ctx) {
    const bad = (why) => ({ why });
    const slot = D.slots[k];
    if (k === 'country') {
      const c = pickCountry(q);
      if (c && c.cc) return { v: c.cc, city: c.city }; // 依据里有认得的地名，以地名表为准
      if (v === 'other' && (q.length > 8 || /国外|海外|外面|那边|别的|其他|东南亚|随便|都行|哪|推荐/.test(q))) return bad('没有说是哪个国家');
      return v in slot.values || v === 'other' ? { v } : bad('不在能选的国家里');
    }
    if (k === 'category') {
      const c = pickCategory(q);
      if (c) return { v: c.v };
      if (v === 'other' && (q.length > 10 || /东西|货|小玩意|玩意儿?|产品|商品|随便|都行|哪|推荐/.test(q))) return bad('没有说是什么货');
      return v in slot.values || v === 'other' ? { v } : bad('不在能选的货物里');
    }
    if (k === 'can_stock') {
      if (STOCK_NO.test(q)) return { v: 'no' };
      if (v === 'no' && /不|没|别/.test(q)) return { v: 'no' };
      if (STOCK_YES.test(q)) return { v: 'yes' };
      return v in slot.values ? { v } : bad('只能是能或不能');
    }
    if (k === 'priority' && v === 'speed' && /慢|不急|不着急|不赶/.test(q)) return bad('意思正好相反');
    if (slot.kind === 'enum') return v in slot.values ? { v } : bad('不在能选的范围里');
    if (k === 'order_id') { const o = pickOrderId(q, { asked: 'order_id' }); return o ? { v: o.v } : bad('不像单号'); }
    if (k === 'new_address') { const a = (inText(v, squash(text)) && v.length >= 3 ? v : q).replace(/^(请|麻烦)?(帮我)?(改(成|到|为)|换(成|到|为)|送到|寄到|是|到)/, '').trim(); return a.length >= 3 && ADDRESS.test(a) ? { v: a } : bad('不像地址'); }
    if (k === 'new_date') { const d = parseDate(q, D.policy.today); return d ? { v: d.v } : bad('看不出是哪一天'); }
    // 数字：必须是依据里真有的那个数，单位由程序换算
    const nums = findNumbers(q);
    if (!nums.length) return bad('依据里没有数字');
    const at = text.indexOf(q);
    const again = pickNumbers(at >= 0 ? text : q, { asked: k, known: ctx.known || {} });
    if (again[k]) return { v: again[k].v };
    const n = nums[0];
    if (k === 'item_price' && !/(卖|售|定价|货值|进价|成本)/.test(q)) return bad('不像在说货物的售价');
    if (k === 'deadline_days' && /\d ?月 ?\d|\d ?(号|日)/.test(q)) return bad('是日期，不是天数');
    if (k === 'deadline_days') return n.unit in DAYS_PER ? { v: Math.round(n.value * DAYS_PER[n.unit]) } : bad('不像天数');
    if (k === 'weight_kg') { const w = { 公斤: 1, 千克: 1, kg: 1, 斤: 0.5, 克: 0.001, g: 0.001 }[n.unit]; return w ? { v: Math.round(n.value * w * 1000) / 1000 } : bad('不像重量'); }
    if (k === 'budget_usd' || k === 'target_price' || k === 'item_price') return isUsd(n.unit) || /\$/.test(q) ? { v: n.value } : bad('不是美元');
    if (k === 'monthly_volume' || k === 'qty') return (n.unit === '' || PIECES.test(n.unit)) && (n.value > 1 || ctx.asked === k) ? { v: n.value } : bad('不像件数'); // “出一单发一单”不是件数
    if (k === 'discount_pct') {
      if (n.unit === '折') return { v: Math.round((100 - (n.value > 10 ? n.value : n.value * 10)) * 10) / 10 };
      return n.unit === '%' || n.unit === '个点' ? { v: n.value } : bad('不像折扣');
    }
    return bad('认不出');
  }

  // 两边合起来。信息项以大模型为主，规则补漏；单号、数字这类写死的格式以规则为准。
  // 要办哪件事反过来：开发题上小模型常把问价听成问手续或下单，所以关键词认得出的听关键词，认不出再听大模型
  const NUMERIC = new Set(['deadline_days', 'budget_usd', 'monthly_volume', 'weight_kg', 'item_price', 'qty', 'discount_pct', 'target_price']);
  const HARD = new Set(['order_id', 'deadline_days', 'budget_usd', 'monthly_volume', 'weight_kg', 'discount_pct', 'new_date']);
  function merge(rule, llm, ctx) {
    if (!llm) return rule;
    const own = { change_address: ['new_address'], change_time: ['new_date'], order: ['qty'] }[ctx.need] || [];
    const answered = ctx.need && ((ctx.asked && (ctx.asked in rule.facts || ctx.asked in llm.facts)) || (ctx.pending && own.some((k) => k in rule.facts)));
    const out = { need: (rule.guess ? null : rule.need) || (answered ? null : llm.need) || (answered ? null : rule.need), facts: { ...rule.facts }, drop: [...new Set([...llm.drop, ...rule.drop])], flags: { ...rule.flags, ...llm.flags }, by: 'llm+rules' };
    const taken = Object.entries(rule.facts).filter(([k]) => NUMERIC.has(k));
    for (const [k, f] of Object.entries(llm.facts)) {
      if (k in rule.facts && HARD.has(k)) continue;
      if (NUMERIC.has(k) && taken.some(([r, x]) => r !== k && x.v === f.v)) continue; // 同一个数规则已经认定是预算，就不再当成售价
      out.facts[k] = f;
    }
    for (const k of out.drop) if (!(k in llm.facts) || out.facts[k].v === ctx.known[k]) delete out.facts[k]; // “7 天那个不要了”里的 7 天是在说旧的那条
    return out;
  }

  // 话里的数，“一件、一下”这种一不算
  const numbersIn = (t) => findNumbers(t).filter((n) => !(n.cn && n.value === 1)).map((n) => n.value);

  PSA.nlu = { numbersIn, rules, verify, merge, parseDate, NEED_ORDER, FLAG_NAMES: Object.keys(FLAGS) };
  if (typeof module !== 'undefined' && module.exports) module.exports = PSA.nlu;
})(typeof globalThis !== 'undefined' ? globalThis : this);
