// usage: node render_many.js file1.svg out1.png [file2.svg out2.png ...]
const { chromium } = require('playwright');
const fs = require('fs');
(async () => {
  const b = await chromium.launch(); const pg = await b.newPage();
  const a = process.argv.slice(2);
  for (let i = 0; i < a.length; i += 2) {
    const svg = fs.readFileSync(a[i], 'utf8');
    const m = svg.match(/width="(\d+)" height="(\d+)"/);
    await pg.setViewportSize({ width: +m[1], height: +m[2] });
    await pg.setContent(`<html><body style="margin:0;background:#fff">${svg}</body></html>`);
    await pg.locator('svg').screenshot({ path: a[i + 1] });
  }
  await b.close();
})();
