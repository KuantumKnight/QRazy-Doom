import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { existsSync, mkdirSync } from 'node:fs'
import test from 'node:test'
import { chromium, webkit } from 'playwright-core'

assert.ok(existsSync('dist/qr.png'), 'Run python build_web.py first')
mkdirSync('.cache', {recursive: true})
const scan = new URL(execFileSync('python', ['-B', '-c',
  "from pathlib import Path;import carrier;print(carrier.read_png(Path('dist/qr.png').read_bytes())[0])"
], {encoding: 'utf8'}).trim())
assert.equal(scan.protocol, 'https:')

// Use the actual scanned URL, intercepting every request locally, including
// requests for missing files. No public site or live network is needed.
async function localSite(page, {damage = false} = {}) {
  const requests = []
  const errors = []
  page.on('pageerror', error => errors.push(error.message))
  await page.route('**/*', async route => {
    const url = new URL(route.request().url())
    // WebKit also routes local object URLs created from the verified PNG.
    if (url.protocol === 'blob:' && url.origin === scan.origin) return route.continue()
    if (url.origin !== scan.origin || !url.pathname.startsWith(scan.pathname)) {
      errors.push('Unexpected request ' + url)
      return route.abort()
    }
    const file = url.pathname.slice(scan.pathname.length) || 'index.html'
    requests.push(file)
    if (damage && file === 'qr.png') {
      damage = false
      return route.fulfill({body: 'truncated', contentType: 'image/png'})
    }
    if (!/^[\w.-]+$/.test(file) || !existsSync('dist/' + file)) {
      errors.push('Missing asset ' + file)
      return route.abort()
    }
    await route.fulfill({path: 'dist/' + file})
  })
  await page.goto(scan.href)
  return {requests, errors}
}

async function running(page) {
  await page.waitForFunction(() => document.documentElement.dataset.state !== 'loading', null, {timeout: 15000})
  assert.equal(await page.locator('html').getAttribute('data-state'), 'playing', await page.locator('#status').textContent())
  assert.equal(await page.evaluate(() => Module.FS.stat('/doom1.wad').size), 4196020)
  assert.equal(await page.evaluate(() => Module.wasmBinary.length), 2283167)
  assert.equal(await page.evaluate(() => release.url), scan.href)
  assert.equal(await page.locator('#steps li.done').count(), 4)
  assert.equal(await page.locator('progress').getAttribute('value'), '4')
  await page.waitForTimeout(1800) // Let the initial wipe and weapon raise finish.
}

async function gameCrop(page, x, y, w, h) {
  const r = await page.locator('canvas').boundingBox()
  return page.screenshot({clip: {
    x: r.x + r.width * x, y: r.y + r.height * y, width: r.width * w, height: r.height * h
  }})
}

async function layout(page, name, width, height) {
  await page.setViewportSize({width, height})
  await page.waitForTimeout(180)
  const problems = await page.evaluate(() => {
    const bad = []
    if (document.documentElement.scrollWidth > innerWidth || document.documentElement.scrollHeight > innerHeight + 1) {
      bad.push('viewport overflow')
    }
    const canvas = document.querySelector('canvas').getBoundingClientRect()
    const buttons = [...document.querySelectorAll('main button, #pad')].filter(el => el.offsetWidth)
    for (const button of buttons) {
      const r = button.getBoundingClientRect()
      const id = button.id || button.textContent
      if (r.left < 0 || r.right > innerWidth || r.top < 0 || r.bottom > innerHeight) bad.push(id + ' off screen')
      if (r.left < canvas.right && r.right > canvas.left && r.top < canvas.bottom && r.bottom > canvas.top) {
        bad.push(id + ' obscures gameplay')
      }
      const hit = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2)
      if (!button.contains(hit)) bad.push(id + ' blocked')
    }
    return bad
  })
  await page.screenshot({path: '.cache/' + name + '-' + width + '.png'})
  assert.deepEqual(problems, [], name + ' ' + width + 'x' + height + ': ' + problems.join(', '))
}

for (const [name, engine, options] of [['chrome', chromium, {channel: 'chrome'}], ['webkit', webkit, {}]]) {
  test(name + ' loads the scanned QR and responds to touch', {timeout: 45000}, async t => {
    const browser = await engine.launch({headless: true, ...options})
    t.after(() => browser.close())
    const page = await browser.newPage({isMobile: true, hasTouch: true, viewport: {width: 390, height: 844}})
    const {requests, errors} = await localSite(page)
    await running(page)
    assert.equal(requests.filter(file => file === 'qr.png').length, 1)
    assert.ok(!requests.some(file => /\.(wad|zip|wasm)$/i.test(file)))
    assert.equal(await page.locator('.weapons button').count(), 5)
    for (const [width, height] of [[320,480], [320,568], [568,320], [844,390], [390,844]]) {
      await layout(page, name, width, height)
    }
    await page.locator('#qr').tap()
    assert.ok(await page.locator('#offline').isVisible())
    assert.equal(await page.locator('#offline').getAttribute('href'), 'QRazy-Doom.svg')
    await page.waitForFunction(() => document.querySelector('dialog').open && document.querySelector('#code').naturalWidth === release.side, null, {timeout: 5000})
    const preview = await page.locator('#code').screenshot()
    const rescan = execFileSync('python', ['-B', '-c',
      'import sys,io,carrier;from PIL import Image;print(carrier.scan(Image.open(io.BytesIO(sys.stdin.buffer.read()))))'
    ], {input: preview, encoding: 'utf8'}).trim()
    assert.equal(rescan, scan.href)
    assert.equal(requests.filter(file => file === 'qr.png').length, 1)
    await page.locator('#close').tap()
    await page.waitForTimeout(300)
    // Check visible ammo digits, away from the animated face and weapon.
    const ammo = () => gameCrop(page, .036, .852, .098, .082)
    const initial = await ammo()
    await page.locator('.fire').tap()
    await page.waitForTimeout(650)
    assert.ok(!initial.equals(await ammo()), 'A single quick tap should consume ammo after resuming')
    const center = () => gameCrop(page, .25, .23, .5, .27)
    const level = await center()
    await page.locator('#menu').tap()
    await page.waitForTimeout(400)
    assert.ok(!level.equals(await center()), 'Menu should open over the game')
    assert.deepEqual(errors, [])
  })
}

test('the intro fits on a small phone and can be skipped', {timeout: 25000}, async t => {
  const browser = await chromium.launch({channel: 'chrome', headless: true})
  t.after(() => browser.close())
  const page = await browser.newPage({viewport: {width: 320, height: 568}, isMobile: true, hasTouch: true})
  const {requests, errors} = await localSite(page)
  await page.waitForSelector('#boot[data-step="2"]', {timeout: 7000})
  const fits = await page.evaluate(() => {
    const boot = document.querySelector('#boot').getBoundingClientRect()
    const items = document.querySelectorAll('#preview, #steps li, #skip')
    return [...items].every(item => {
      const r = item.getBoundingClientRect()
      return r.width > 0 && r.left >= boot.left && r.right <= boot.right && r.top >= boot.top && r.bottom <= boot.bottom
    })
  })
  assert.ok(fits, 'QR, all four steps and skip button must be inside the boot screen')
  await page.locator('#skip').tap({timeout: 2000})
  await running(page)
  assert.ok(await page.locator('#boot').evaluate(el => el.classList.contains('instant')))
  assert.equal(requests.filter(file => file === 'qr.png').length, 1)
  assert.deepEqual(errors, [])
})

test('a damaged PNG stops launch, then retry restores keyboard gameplay', {timeout: 35000}, async t => {
  const browser = await chromium.launch({channel: 'chrome', headless: true})
  t.after(() => browser.close())
  const page = await browser.newPage({viewport: {width: 1280, height: 800}, reducedMotion: 'reduce'})
  const {requests, errors} = await localSite(page, {damage: true})
  await page.waitForSelector('html[data-state=error] #retry', {timeout: 8000})
  assert.ok(!requests.includes('chocolate-doom.js'))
  await page.locator('#retry').click()
  await page.waitForLoadState()
  await running(page)
  assert.ok(await page.locator('#boot').evaluate(el => el.classList.contains('instant')))
  await layout(page, 'desktop', 1280, 800)
  await page.keyboard.down('Space')
  await page.waitForTimeout(290)
  await page.locator('#qr').click()
  await page.keyboard.up('Space')
  await page.locator('#close').click()
  await page.waitForTimeout(650)
  const ammo = () => gameCrop(page, .036, .852, .098, .082)
  const afterRelease = await ammo()
  await page.waitForTimeout(780)
  assert.ok(afterRelease.equals(await ammo()), 'Releasing Space in the QR dialog must stop firing')
  const view = () => gameCrop(page, .05, .1, .25, .22)
  const start = await view()
  await page.keyboard.press('w', {delay: 350})
  await page.waitForTimeout(350)
  assert.ok(!start.equals(await view()), 'W should move the player')
  assert.deepEqual(errors, [])
})
