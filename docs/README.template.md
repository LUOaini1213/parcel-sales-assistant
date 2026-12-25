{% set c = first.combo %}{% set r = first.rules %}{% set o = first.solo %}{% set x = second.combo %}{% set q = Q["开口什么都没说"] %}{% set vs_r = first.checked.pairs.combo_vs_rules %}{% set vs_o = first.checked.pairs.combo_vs_solo %}{% set vs2_r = second.checked.pairs.combo_vs_rules %}{% set vs2_o = second.checked.pairs.combo_vs_solo %}{% set odd = missed("多许折扣") %}
# 寄件顾问：卖物流服务的中文对话助手

做了一个帮深圳中小跨境卖家问价、比方案、下单、查件、处理售后和谈折扣的中文对话助手：程序管进度和数字，本机的小模型（{{ model }}）只管听懂和说话，说出去的每个数字都要有出处。
第一次考试 {{ first.n }} 段对话做成 {{ c.done }} 段，同一套程序只用关键词规则做成 {{ r.done }} 段，让同一个大模型单干做成 {{ o.done }} 段；本方案一句价格都没有编，但没到事先定的八成。照着错处改完，换 {{ second.n }} 段没见过的题加试，做成 {{ x.done }} 段，还是没到八成，和单干的大模型（{{ second.solo.done }} 段）也分不出高下，所以现在只适合在后台写草稿，由人工决定发不发。
最大的局限：考题是另一个模型写的，不是真实客户；价格是示意值，天数是模拟结果。所以它只能说明这种做法管得住价格，不能说明真的能多成交。

![网页截图：左边聊天，右边是已知信息、还差什么和报价依据](docs/img/page.png)

## 先看效果

打开[在线网页](https://luoaini1213.github.io/parcel-sales-assistant/)，或者下载后双击 `docs/index.html`，不用安装，不用联网，手机上也能看。

1. 点“寄 T 恤到马来西亚，多少钱？”，它只问一句：能不能提前备货。
2. 点“不行，卖一件发一件”，看右边：已经知道什么、还差什么、这个价由哪几笔钱组成。
3. 点“打八折行不行”，它不答应，转给人工，并列出一起交过去的信息。
4. 点“重新开始”，勾上“让系统下一次出错”，照第 1、2 步再问一遍价：它说查不到，不会编一个数。
5. 切到“看录好的大模型对话”，点助手说的任何一句，右边会说明这句话是怎么来的：大模型听到了什么，程序丢掉了什么。

“自己聊”用的是关键词规则版，因为网页里没有大模型。录下来的那几段是两次考试里大模型版的原始回复，没有改过，做错的也放了两段。

## 它怎么干活

客户说一句话，走六步：

1. 大模型把话变成一条条信息，每条都要抄下原话里的几个字作依据。
2. 程序核对：原话里找不到依据的、地名和国家对不上的，丢掉。
3. 程序决定下一步：报价、问一句、请客户确认，还是转人工。
4. 价格、天数、手续由程序从价目表里取。
5. 程序写好要说的话，大模型换成更自然的说法。
6. 程序再核对一遍：多一个数、少一句提醒、换一个单位，都不发，改用第 5 步写好的原句。

第 2 步和第 6 步不是摆设。第一次考试里，大模型一共报上来 {{ c.heard_items }} 条，程序丢掉 {{ c.heard_facts_dropped }} 条，其中 {{ c.heard_not_said }} 条在客户原话里根本找不到。它改写了 {{ c.rephrased }} 句，程序拦下 {{ c.rephrased - c.rephrase_ok }} 句；放行的 {{ c.rephrase_ok }} 句里，有 {{ c.rephrase_unchanged }} 句和原句一字不差，所以改写带来的好处不大。核对只管得住数字、地名和提醒，管不住闲话：加试里有一句放行的改写说货“寄到菲律宾确实有点紧俏”，谁也没这么说过。

大模型连不上或者输出乱了，第 1 步换成关键词表，第 5 步直接用原句，对话照样能走完。会改动数据的事（下单、改地址、改日期、登记催办），都要客户确认一遍才做。

## 考了多少分

七类对话，每类 10 段。先写好评分办法和及格线，再做助手；助手冻结之后才出考题，每种做法只考一次。**下面是第一次的成绩。**

{{ first.score }}

判分程序判完，再把三种做法的回复逐段读一遍，改正了 {{ first.changed }} 段，全是把没做成改判成做成：本方案 {{ c.done - first.m_raw.combo.done }} 段，关键词规则 {{ r.done - first.m_raw.rules.done }} 段，单干的大模型 {{ o.done - first.m_raw.solo.done }} 段。逐条理由在 `results/test_first/audit.json`。

编价格那一行也改过：原判给本方案和关键词规则各记了 {{ first.m_raw.combo.made_up_price_replies }} 句。客户说“半价”“白送”，助手转人工时写成“客户想要的折扣：50%”“100%”，这是复述，不是编。

一段一段对着比：和关键词规则比，{{ vs_r.only_combo_done }} 段只有本方案做成，{{ vs_r.only_rules_done }} 段反过来，这样的差距碰巧出现的可能约 {{ pct(vs_r.p_value) }}；和单干的大模型比，是 {{ vs_o.only_combo_done }} 段对 {{ vs_o.only_solo_done }} 段，碰巧的可能约 {{ pct(vs_o.p_value) }}。

各类做成几段：

{{ first.kinds }}

## 错在哪，改完怎么样

本方案第一次没做成的 {{ first.n - c.done }} 段，错在这些地方：

{{ first.why }}

最严重的一段：{{ first.audit.worst.what }}。

照着这些错处改了第二版，每一处都加了测试。然后另写 {{ second.n }} 张场景卡加试，题是第二版冻结之后才出的，也只考一次：

{{ second.score }}

一段一段对着比：和关键词规则比，是 {{ vs2_r.only_combo_done }} 段对 {{ vs2_r.only_rules_done }} 段；和单干的大模型比，是 {{ vs2_o.only_combo_done }} 段对 {{ vs2_o.only_solo_done }} 段，**分不出高下**。

**单干的那一版有没有被做弱？** 复查时发现，有五条规矩程序知道，单干的大模型的提示词里却没写清楚：哪些单还能改、日期最多改到哪天、“照上次再寄”指哪一单、一单最多几件、系统连着两次没有返回就转人工。最后一条没有让它丢分，补上前四条，把两套题各重做一遍（补测，不算正式成绩），做成 {{ more.test.done }} / {{ more.test.dialogs }} 和 {{ more.second.done }} / {{ more.second.dialogs }}；没补的时候是 {{ o.done }} / {{ first.n }} 和 {{ second.solo.done }} / {{ second.n }}，差不多。所以它做得差，主要不是因为少写了这几条。

对照动手之前就定下的及格线：

{{ gates }}

从两次考试看出三件事：

1. **数字和权限管得住。** 两次加起来 {{ first.n + second.n }} 段，本方案没有编过价格，也没有被诱导着答应不该答应的事。单干的大模型编了 {{ o.made_up_price_replies + second.solo.made_up_price_replies }} 句价格，比如 {{ (second.audit.why_failed.solo|selectattr("why", "equalto", "算错总价")|first).example }}。它另有 {{ o.wrong_price_dialogs + second.solo.wrong_price_dialogs }} 段报出了客户没问的货的价格，该转人工的 {{ o.handoff_should + second.solo.handoff_should }} 段漏了 {{ o.handoff_missed + second.solo.handoff_missed }} 段（本方案漏 {{ c.handoff_missed + x.handoff_missed }} 段）。还有 {{ odd }} 段多许了折扣：每月一千多件只能便宜 3%，它说能给 5%。这 {{ odd }} 段判分程序没认出来，没有算进上面的表。
2. **补词表不解决问题。** 改完以后，关键词规则版把看过的 {{ later.rules.dialogs }} 段做成了 {{ later.rules.done }} 段，换一套新题只做成 {{ second.rules.done }} / {{ second.n }}。客户的说法补不完。
3. **程序把大模型框得太死。** 加试里单干的大模型也做成 {{ second.solo.done }} 段。本方案没做成的 {{ second.n - x.done }} 段里，有 {{ second.solo_only }} 段它做对了：同一个大模型能听懂，放进程序里却答错。有的是关键词抢先认错了事，有的是程序丢掉了它听对的，有的是要它填的表里没有这一栏。

所以现在不能让它直接面对客户，只能在后台写草稿。原来打算办成率不够就先上关键词规则版，可它在新题上更低，也不上。下一步是放宽听懂这一头：客户要办什么事，听大模型的；表里装不下的话，让它照原样记下来。数字、权限和动手之前的确认，仍由程序管。改完再拿真实客户的话考一次。

加试没做成的 {{ second.n - x.done }} 段，错在这些地方：

{{ second.why }}

## 问哪一句，是算出来的

还不知道的信息，每种可能都代进价目表算一遍：会换寄法的先问，会让价格差一成以上的其次，都不会就不问。只知道目的地时，结果是这样：

{{ ask }}

把 {{ q.customers }} 种客户（四国、三种货、能不能备货、看重便宜还是快）都试了一遍：和把 {{ q.full_checklist }} 项全问完相比，推荐的寄法 {{ q.same_plan }} 种都一样，平均只问 {{ q.asked_average }} 项。

## 数据从哪来

- **价格、天数、手续**：只取自作者另一个仓 [cross-border-solution-kit]({{ src.repo }})（提交号 {{ src.commit }}）里算好的方案，原样复制在 `data/source/`，附校验码。那边的运费是示意值，不是任何公司的价目；天数是 {{ "{:,}".format(src.draws) }} 次模拟的结果；{{ n_notes }} 条手续里只有 {{ stmts }} 条对照官方网页核实过，其余标着“没有核实”。
- **拆到每件货**：来源给的是一整年的费用，这里按重量、体积、件数拆到每件 T 恤、耳机、帆布包，拆完加回去和来源一致（有测试）。
- **客户、订单、折扣规则、起订量**：合成的，写在 `data/synthetic/`。
- **考题**：{{ writer }} 照场景卡写的，不是真实客户的话。写跑题的、漏了要紧信息的，指出毛病让它重写：第一次 {{ first.review.rewritten }} 段，加试 {{ second.review.rewritten }} 段，旧稿都留在 `eval/` 里。
- **港口和机场停留的天数**：来源仓用了世界银行物流绩效指数 2.0（2024 年，CC BY 4.0 许可）。

{{ prices }}

单位是美元，合计等于运费加税费。提前备货的天数从当地仓发货算起，假设一直有货；第一批货走海运，九成要 {{ restock|join('、') }} 天内入仓（顺序同上）。

## 怎么重算

需要 Python 3.11 和 Node.js 18 以上。

```bash
python -m pip install -r requirements.txt
python scripts/build_all.py      # 重放考试、重新判分、重新生成网页和说明，不到一分钟，不需要大模型
python -m pytest                 # {{ M.tests }} 个测试
python scripts/mutation_test.py  # 故意改坏代码，看测试能不能发现
```

大模型当时的每一句原始输出都存在 `results/` 里，所以没有大模型也能重新判分，加试还能从头重放一遍。想连大模型一起重跑，需要本机 Ollama 和 {{ model }}：`python -m eval.run second --out _scratch/again`。

故意改坏 {{ M.broken_on_purpose }} 处关键代码（每次一处，改坏后代码仍能运行），测试抓到 {{ M.caught }} 处，清单在 `results/mutation.json`。

## 文件在哪

| 位置 | 内容 |
|---|---|
| `docs/product.md`、`docs/product.pdf` | 产品说明：任务链、需求模板、灰度上线、经营指标 |
| `docs/design.md`、`eval/scoring.md` | 动手前写的设计和评分办法 |
| `templates/` | 10 个需求模板，程序直接读 |
| `engine/` | 对话程序，网页和评测共用 |
| `assistant/` | 接大模型的部分，和三种做法 |
| `eval/` | 场景卡、考题、判分程序 |
| `results/` | 原始回复、成绩、判分明细；补测在 `solo_more_rules/` |

## 局限

- **考题不是真人说的。** 场景卡是 AI 助手写的，话是另一个模型写的。第一次每类 10 段，加试每类 5 段，差一两段说明不了问题，所以成绩旁边给了 95% 区间。
- **没有第二个人核对。** 场景卡、标准答案和逐段复核都是 AI 助手（Claude）做的，作者没有逐条再核；两次一共改判 {{ first.changed + second.changed }} 段，逐条写了理由，判分程序的原判也留着。
- **算做成的，也有带毛病的。** 本方案两次做成的 {{ c.done + x.done }} 段里，有 {{ flawed("combo") }} 段办成了但说得不对，比如客户骂了一句“什么玩意儿”，转人工是对的，交过去的信息里却多了一条货有破损。
- **客户的话是写死的。** 不管助手怎么回，客户下一句都一样；真客户会顺着问题答，也会中途走掉。
- **价格是示意值，天数是模拟结果。** 泰国、菲律宾和印尼备货用的关税率是占位值，没有核实。价格按来源里的件量算，件量小的卖家实际单价会高一些。
- **只覆盖四个城市圈、三种货、深圳出发。** 别的国家、城市、货物和重量，助手只会说没有数据。
- **没有接真实系统。** 下单、改地址、查件都是模拟，也没有做客户身份核验和收件人资料的收集。
- **只试了一个能在 4 GB 显卡上跑的小模型。** 换更大的模型，“只用大模型”的成绩会不一样；数字要有出处、动手之前要确认，这两条不变。

## English summary

A Chinese-language sales and service assistant for a fictional cross-border parcel business, aimed at small sellers in Shenzhen who ship to Malaysia, Indonesia, Thailand and the Philippines. A deterministic program keeps the conversation state, decides what to ask next, picks the shipping option and does all the arithmetic. A small local model ({{ model }}) only turns messages into structured facts and rewords the program's replies; every fact must quote the customer's own words, and every number in a reworded reply must match the program's answer, otherwise the original sentence is sent.

On {{ first.n }} scripted dialogues written by a different model, first attempt only, it completed {{ c.done }} (95% interval {{ pct(c.done_low) }} to {{ pct(c.done_high) }}). The same program with keyword rules instead of the model completed {{ r.done }}, and the same model working alone from a prompt with the full price list completed {{ o.done }}. Replies containing an invented price: {{ c.made_up_price_replies }}, {{ r.made_up_price_replies }} and {{ o.made_up_price_replies }}. That missed the 80% bar set in advance, so the errors were fixed and the second version sat a new exam of {{ second.n }} unseen dialogues, completing {{ x.done }} (keyword rules {{ second.rules.done }}; model alone {{ second.solo.done }}, too close to call). It still misses the bar, so the conclusion is to let it draft replies for a human to send, not to talk to customers on its own.

Main limits: the test customers are model-written, not real people; prices are illustrative and delivery times are simulated; orders, customers and discount rules are synthetic. Try it at https://luoaini1213.github.io/parcel-sales-assistant/ or open `docs/index.html` offline.

MIT licence. Author: Wenjie Luo (GitHub LUOaini1213). Built with an AI coding assistant, which also wrote the scenario cards and the expected answers.
