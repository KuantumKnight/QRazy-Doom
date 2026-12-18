import assert from 'node:assert/strict'
import {execFileSync} from 'node:child_process'
import {readFileSync} from 'node:fs'
import test from 'node:test'
import {pathToFileURL} from 'node:url'
import {chromium, webkit} from 'playwright-core'

const file = pathToFileURL('offline/QRazy-Doom.svg').href
const original = readFileSync('dist/qr.png')
const scan = bytes => execFileSync('python', ['-B', '-c',
  'import io,sys,carrier;from PIL import Image;print(carrier.scan(Image.open(io.BytesIO(sys.stdin.buffer.read()))))'
], {input: bytes, encoding: 'utf8'}).trim()

for (const [name, engine, options] of [['Chrome', chromium, {channel: 'chrome'}], ['WebKit', webkit, {}]]) {
  test(name + ' plays all of Episode 1 from a single local QR image', {timeout: 35000}, async t => {
    const browser = await engine.launch({headless: true, ...options})
    t.after(() => browser.close())
    const mobile = name === 'WebKit'
    const page = await browser.newPage({
      offline: true, isMobile: mobile, hasTouch: mobile,
      viewport: mobile ? {width: 390, height: 844} : {width: 1280, height: 800}
    })
    const errors = []
    page.on('pageerror', error => errors.push(error.message))
    page.on('request', request => {
      const url = request.url()
      if (url !== file && !/^(blob:|data:|about:)/.test(url)) errors.push(url.slice(0, 120))
    })
    await page.goto(file)
    const image = page.locator('#qr-image')
    const uri = await image.getAttribute('href')
    assert.ok(original.equals(Buffer.from(uri.split(',')[1], 'base64')))
    assert.equal(scan(await image.screenshot()), scan(original))
    if (mobile) await image.tap()
    else await image.click()
    // Standalone SVG uses XML node names. Get the one child browsing context
    // directly, since an HTML frame locator expects an uppercase IFRAME tag.
    const [frame] = page.mainFrame().childFrames()
    await frame.locator('html[data-state="playing"]').waitFor({timeout: 12000})
    const canvas = frame.locator('canvas')
    const maps = await canvas.evaluate(() => {
      const data = window.Module.FS.readFile('/doom1.wad')
      const view = new DataView(data.buffer, data.byteOffset, data.byteLength)
      const count = view.getUint32(4, true)
      const start = view.getUint32(8, true)
      const names = []
      for (let i = 0; i < count; i++) {
        const pos = start + i * 16 + 8
        const name = String.fromCharCode(...data.slice(pos, pos + 8)).replace(/\0+$/, '')
        if (/^E1M\d$/.test(name)) names.push(name)
      }
      return names.sort()
    })
    assert.deepEqual(maps, Array.from({length: 9}, (_, i) => 'E1M' + (i + 1)))
    await page.waitForTimeout(1800)
    const r = await canvas.boundingBox()
    const ammo = () => page.screenshot({clip: {
      x: r.x + .036 * r.width, y: r.y + .852 * r.height,
      width: .098 * r.width, height: .082 * r.height
    }})
    const before = await ammo()
    if (mobile) await frame.locator('.fire').tap()
    else await page.keyboard.press('Space', {delay: 180})
    await page.waitForTimeout(650)
    assert.ok(!before.equals(await ammo()), 'Fire should consume ammo')
    assert.deepEqual(errors, [])
  })
}
