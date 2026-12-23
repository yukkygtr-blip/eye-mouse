// 説明動画を書き出す。使い方: npm install && python timeline.py ja && npm run render ja （英語は en）
// 場面の時刻と原稿は scenes.<言語>.json、画面の文字は words.js。原稿や時刻を変えたら、先に narration.py で声も作り直す。
// Playwright（Chromium）と ffmpeg が必要。node render.mjs ja --stills 出力先 1.5 30 … で、確認用の静止画を出す。
import { execFileSync } from 'node:child_process';
import { createServer } from 'node:http';
import { createRequire } from 'node:module';
import { mkdirSync, mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { extname, join, normalize } from 'node:path';

const { chromium } = createRequire(import.meta.url)('playwright');
const here = import.meta.dirname, FPS = 30, WORKERS = 4;
const [lang = 'ja', flag, folder, ...times] = process.argv.slice(2);
const types = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.woff2': 'font/woff2' };
const server = createServer((request, response) => {
  const path = join(here, normalize(new URL(request.url, 'http://x').pathname));
  try {
    const body = readFileSync(path);
    response.writeHead(200, { 'Content-Type': types[extname(path)] ?? 'application/octet-stream' }).end(body);
  } catch { response.writeHead(404).end(); }
}).listen(0, '127.0.0.1');
await new Promise(done => server.once('listening', done));

async function open() {
  const browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
  const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
  page.on('pageerror', error => { console.error(error); process.exitCode = 1; });
  await page.goto(`http://127.0.0.1:${server.address().port}/demo.html?lang=${lang}`);
  await page.waitForFunction('window.ready', null, { timeout: 30000 });
  return { page, close: () => browser.close() };
}
const shoot = async (page, t, path) => {
  await page.evaluate(time => window.renderAt(time), t);
  await page.screenshot({ path, type: 'jpeg', quality: 93 });
};

if (flag === '--stills') {
  mkdirSync(folder, { recursive: true });
  const { page, close } = await open();
  for (const t of times) await shoot(page, Number(t), join(folder, `t${t}.jpg`));
  await close();
} else {
  const work = mkdtempSync(join(tmpdir(), 'eye-mouse-demo-'));
  let next = 0, total = Infinity;
  await Promise.all(Array.from({ length: WORKERS }, async () => {
    const { page, close } = await open();
    total = Math.round(await page.evaluate('window.LENGTH') * FPS);
    while (next < total) {
      const i = next++;
      await shoot(page, i / FPS, join(work, `${String(i).padStart(5, '0')}.jpg`));
      if (i % 150 === 0) console.log(`${i} / ${total}`);
    }
    await close();
  }));
  execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-framerate', String(FPS), '-i', join(work, '%05d.jpg'),
    '-i', join(here, `narration.${lang}.m4a`), '-map', '0:v', '-map', '1:a', '-c:a', 'copy', '-c:v', 'libx264',
    '-preset', 'slow', '-crf', '20', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', join(here, lang === 'ja' ? 'eye_mouse_demo.mp4' : `eye_mouse_demo_${lang}.mp4`)]);
  rmSync(work, { recursive: true });
}
server.close();
