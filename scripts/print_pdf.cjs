// 用 Chromium 把一个本地网页打印成 PDF：node scripts/print_pdf.cjs 输入.html 输出.pdf
const { chromium } = require('playwright');
const { pathToFileURL } = require('url');
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  await page.goto(pathToFileURL(process.argv[2]).href);
  await page.pdf({ path: process.argv[3], preferCSSPageSize: true, printBackground: true });
  await browser.close();
})();
