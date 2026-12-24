// 打开网页，照着说几句话，截图；同时检查有没有报错、有没有联网、手机宽度下会不会横向溢出、出错开关灵不灵。
//   node scripts/screenshot.cjs        需要先装 playwright
const { chromium } = require('playwright');
const { pathToFileURL } = require('url');
const path = require('path');
const ROOT = path.join(__dirname, '..');
const SHOTS = [
  { file: 'page.png', width: 1240, height: 900, say: ['寄 T 恤到马来西亚，多少钱？', '不行，卖一件发一件'] },
  { file: 'phone.png', width: 390, height: 844, say: ['寄 T 恤到菲律宾，能提前备货，多少钱？'] },
  { file: 'recorded.png', width: 1240, height: 900, recorded: true },
];
(async () => {
  const browser = await chromium.launch();
  let bad = 0;
  for (const s of SHOTS) {
    const page = await browser.newPage({ viewport: { width: s.width, height: s.height } });
    const problems = [];
    page.on('pageerror', (e) => problems.push(e.message));
    page.on('console', (m) => { if (m.type() === 'error') problems.push(m.text()); });
    page.on('request', (r) => { if (!/^(file|data):/.test(r.url())) problems.push('联网：' + r.url()); });
    await page.goto(pathToFileURL(path.join(ROOT, 'docs', 'index.html')).href);
    for (const text of s.say || []) { await page.fill('#say', text); await page.click('#form button'); }
    if (s.recorded) await page.click('#tab-rec');
    const over = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    if (over > 0) problems.push(`横向溢出 ${over} 像素`);
    await page.screenshot({ path: path.join(ROOT, 'docs', 'img', s.file) });
    console.log(s.file, problems.length ? problems : '没有报错，没有联网，没有溢出');
    bad += problems.length;
    await page.close();
  }
  // 照 README 的步骤试一遍“让系统下一次出错”：开关要留到真的用到系统那一句，回复里不能有价格
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
  await page.goto(pathToFileURL(path.join(ROOT, 'docs', 'index.html')).href);
  await page.check('#break');
  for (const text of SHOTS[0].say) await page.click(`#chips button:text-is("${text}")`);
  const said = await page.locator('.msg.bot').last().innerText();
  const ok = said.includes('没有返回结果') && !/\d+\.\d\d/.test(said) && !(await page.isChecked('#break'));
  console.log('让系统出错', ok ? '说了查不到，没有编价格' : `不对：${said}`);
  bad += ok ? 0 : 1;
  await browser.close();
  process.exit(bad ? 1 : 0);
})();
