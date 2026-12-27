// Run from the repository root with `node docs/render-menu.mjs`.
// GitHub strips custom CSS, so render the game's own styles into static links.
import { mkdirSync, readFileSync } from 'node:fs'
import { chromium } from 'playwright-core'

const read = name => readFileSync('micro/' + name)
const room = read('corridor.png').toString('base64')
const theme = read('reader.html.in').toString().split('<style>')[1].split('</style>')[0]
  .replace('@FONT@', read('hangar.woff2').toString('base64'))
  .replace('@ROOM@', room)

mkdirSync('docs/menu', { recursive: true })
const browser = await chromium.launch({ channel: 'chrome' })
try {
  const page = await browser.newPage({
    offline: true, viewport: { width: 960, height: 660 }, deviceScaleFactor: 2,
  })
  await page.setContent(`<!doctype html><meta charset="utf-8">
    <style>
      ${theme}
      body { background: transparent }
      body::before { content: none }
      header {
        position: relative; isolation: isolate; background: #080706;
        height: 204px; flex-direction: column; justify-content: center; gap: 18px;
      }
      header::before {
        content: ""; position: absolute; inset: 0; z-index: -1; opacity: .38;
        background: url(data:image/png;base64,${room}) center / cover;
        image-rendering: pixelated
      }
      h1 { font-size: 84px }
      header p { margin: 0; font-size: 26px; color: #ede4d1; text-shadow: 2px 2px #000 }
      nav { gap: 0; background: #211 }
      button { width: 320px; height: 78px; font-size: 36px; justify-content: center }
      #play { gap: 16px }
      #play::before { transform: scale(1.5) }
      .phone header, .phone nav { width: 648px }
      .phone h1 { font-size: 72px }
      .phone button { width: 216px; height: 96px }
      h2 {
        width: max-content; padding: 4px; margin: 0;
        -webkit-text-stroke: 3px #180f0c; paint-order: stroke fill;
        text-shadow: 0 2px #796b58, 1px 4px #120c0a;
      }
    </style>
    <header>
      <h1>QRazy <span>Doom</span></h1>
      <p>E1M1 · Hangar in <span>2,953 bytes</span></p>
    </header>
    <nav>
      <button id="play">Play</button>
      <button id="read">Read QR</button>
      <button id="full">Full QR</button>
    </nav>
    <h2 id="offline">Play offline</h2>
    <h2 id="controls">Controls</h2>
    <h2 id="inside">Inside the QR</h2>
    <h2 id="verify">Verify the scan</h2>`)
  await page.evaluate(() => document.fonts.ready)
  const menu = ['header', 'play', 'read', 'full']
  for (const small of [false, true]) {
    await page.evaluate(on => document.body.classList.toggle('phone', on), small)
    const items = small ? menu : [...menu, 'offline', 'controls', 'inside', 'verify']
    for (const name of items) {
      const item = page.locator(name === 'header' ? name : '#' + name)
      const path = 'docs/menu/' + name + (small ? '-mobile' : '') + '.png'
      await item.screenshot({ path, omitBackground: true })
    }
  }
} finally {
  await browser.close()
}
