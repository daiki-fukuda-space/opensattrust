// Generate assets/og.jpg (1200x630) from the hero, plus PNG favicons from assets/favicon.svg.
// Usage (site/ served on 127.0.0.1:8765): node tools/make_og.mjs
import { chromium } from 'playwright-core';
import fs from 'fs';
import { execFileSync } from 'child_process';
const exe = process.env.CHROME || '/usr/bin/google-chrome';
const b = await chromium.launch({ executablePath: exe, args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
const p = await b.newPage({ viewport: { width: 1200, height: 630 }, deviceScaleFactor: 1 });
await p.goto('http://127.0.0.1:8765/index.html?og=1', { waitUntil: 'networkidle' });
await p.waitForTimeout(4500);
await p.screenshot({ path: 'assets/og.png', clip: { x: 0, y: 0, width: 1200, height: 630 } });
const svg = fs.readFileSync('assets/favicon.svg', 'utf8');
for (const [n, f] of [[32, 'favicon-32.png'], [180, 'apple-touch-icon.png']]) {
  const q = await b.newPage({ viewport: { width: n, height: n } });
  await q.setContent(`<html><body style="margin:0;background:transparent">${svg.replace('<svg ', `<svg width="${n}" height="${n}" `)}</body></html>`);
  await q.screenshot({ path: 'assets/' + f, omitBackground: true }); await q.close();
}
await b.close(); console.log('og + favicons written');
// PNG -> progressive JPEG (~130 KB) for social cards
execFileSync('python3', ['-c', "from PIL import Image; Image.open('assets/og.png').convert('RGB').save('assets/og.jpg', quality=86, optimize=True, progressive=True)"]);
fs.unlinkSync('assets/og.png');
