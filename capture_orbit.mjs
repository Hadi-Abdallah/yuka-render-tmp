import { chromium } from 'playwright';
import { mkdir, rename } from 'node:fs/promises';

const size = { width: 1376, height: 1032 };
const path = 'tablet-capture';
await mkdir(path, { recursive: true });
const chrome = await chromium.launch({ channel: 'chromium', args: ['--disable-dev-shm-usage'] });
const session = await chrome.newContext({
  viewport: size, deviceScaleFactor: 1, hasTouch: true, isMobile: true,
  recordVideo: { dir: path, size },
});
const page = await session.newPage();
const video = page.video();
const site = 'https://dar-al-otoor-orbit.hadiabdallah-0837.chatgpt.site/';
const opened = await page.goto(site, { waitUntil: 'domcontentloaded', timeout: 45_000 });
if (!opened?.ok()) throw new Error(`The public page did not load: ${opened?.status()}`);
await page.locator('.product-track').waitFor({ state: 'visible', timeout: 25_000 });
await page.evaluate(async () => {
  await document.fonts.ready;
  await Promise.allSettled([...document.querySelectorAll('.product-track img')].map(i => i.decode()));
});
const viewport = await page.evaluate(() => [innerWidth, innerHeight]);
if (viewport[0] !== size.width || viewport[1] !== size.height) throw new Error(`Viewport was ${viewport}`);
const control = await session.newCDPSession(page);

async function readSelection() {
  return page.locator('#carousel-status').textContent();
}

async function swipe(direction, length, duration, yFraction) {
  const location = await page.evaluate(({ direction, yFraction }) => {
    const track = document.querySelector('.product-track');
    const stage = document.querySelector('.stage');
    for (const selector of ['.product-track', '.carousel']) {
      const element = document.querySelector(selector);
      const r = element.getBoundingClientRect();
      for (const frac of [yFraction, .57, .45, .69, .33]) {
        for (const xFrac of direction < 0 ? [.62,.56,.52,.47] : [.43,.48,.53,.57]) {
          const x = Math.round(r.left + r.width * xFrac);
          const y = Math.round(r.top + r.height * frac);
          const hit = document.elementFromPoint(x,y);
          if (x>30 && x<innerWidth-30 && y>30 && y<innerHeight-30 && hit &&
              stage.contains(hit) && (track.contains(hit) || element.contains(hit))) {
            return { x, y, width:r.width };
          }
        }
      }
    }
    throw new Error('No visible touch target in the carousel');
  }, { direction, yFraction });
  const shift = Math.min(length, location.width*.37,
    direction<0 ? location.x-34 : size.width-location.x-34);
  const start = performance.now();
  const count = Math.ceil(duration/17);
  const at = (dx,dy) => [{ x: Math.round(location.x+dx), y: Math.round(location.y+dy), id: 0, radiusX: 7, radiusY: 7, force: .54 }];
  await control.send('Input.dispatchTouchEvent', { type:'touchStart', touchPoints:at(0,0) });
  for(let n=1; n<=count; n++) {
    const t=n/count;
    const due=start+t*duration;
    await new Promise(resolve=>setTimeout(resolve,Math.max(0,due-performance.now())));
    const ease=t*t*(3-2*t);
    const drift=(direction<0 ? 9 : -7)*Math.sin(Math.PI*t)*.65+4*t;
    await control.send('Input.dispatchTouchEvent', { type:'touchMove', touchPoints:at(direction*shift*ease,drift) });
  }
  await control.send('Input.dispatchTouchEvent', { type:'touchEnd', touchPoints:[] });
}
const pause = ms => new Promise(resolve => setTimeout(resolve,ms));
await pause(650);
const before = [];
before.push(await readSelection());
await swipe(-1,258,490,.57);
await pause(1000);
before.push(await readSelection());
await swipe(-1,322,420,.52);
await pause(1250);
before.push(await readSelection());
await swipe(1,251,520,.60);
await pause(1150);
before.push(await readSelection());
await swipe(-1,294,510,.54);
await pause(1800);
before.push(await readSelection());
console.log('Carousel selections:', before.map(v=>v?.trim()));
if (new Set(before).size < 3) throw new Error('Browser recording did not navigate enough carousel categories');
await session.close();
await rename(await video.path(),path+'/browser.webm');
await chrome.close();

