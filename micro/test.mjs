import {execFileSync} from 'node:child_process'
import {readFileSync} from 'node:fs'
import assert from 'node:assert/strict'
import test from 'node:test'
import {chromium, webkit} from 'playwright-core'

// Discard every pixel except the centre of each square. Recreate the symbol
// at a different scale and run the browser tests on that scan alone.
const scan = execFileSync('python', ['-B', '-c', `
from PIL import Image
import zxingcpp
with Image.open('micro/standard.png') as image:
    assert image.mode == '1' and image.width == image.height == 185 * 7
    modules = image.resize((185,185),Image.Resampling.NEAREST)
    assert modules.resize(image.size,Image.Resampling.NEAREST).tobytes()==image.tobytes()
    clean = modules.resize((740,740),Image.Resampling.NEAREST).convert('L')
r = zxingcpp.read_barcode(clean)
assert str(r.extra['Version']) == '40' and r.ec_level == 'L'
print(r.bytes.decode('ascii'))
`], {encoding:'ascii'}).trim()
assert.equal(scan, readFileSync('micro/payload.txt','ascii'))
assert.ok(scan.startsWith('data:text/html,'))
assert.equal(scan.length,2953)
assert.doesNotMatch(scan, /https?:\/\//i)

// Stop the clock for the long playthrough. Read the same map, markers, and
// status text a player sees, without referring to minified variable names.
function observe() {
  window.setInterval = fn => { window.tick = fn }
  const proto = CanvasRenderingContext2D.prototype
  const fill = proto.fillRect, write = proto.fillText
  const state = window.hud = {tiles: new Set(), enemies: [], text: ''}
  const style = Object.getOwnPropertyDescriptor(proto, 'fillStyle')
  let color
  Object.defineProperty(proto,'fillStyle',{
    ...style,
    set(value) {
      color = value
      if (!window.skip) style.set.call(this,value)
    },
  })
  proto.fillRect = function (x, y, w, h) {
    if (color === '#685c56') state.tiles.add(256*y+x)
    if (color === 'lime') {
      state.exit = 256*(y+1)+x+1
      state.enemies = []
    }
    if (color === 'red') state.enemies.push([x,y])
    if (color === 'white' && w === 3 && y < 48) {
      state.x = x+1
      state.y = y+1
    }
    if (color === 'white' && w === 2) state.angle = Math.atan2(y-state.y,x-state.x)
    // Skip rasterizing intermediate frames on the long walk.
    if (!window.skip) fill.call(this,x,y,w,h)
  }
  proto.fillText = function (text,x,y) {
    if (y !== 164) state.text = text
    if (!window.skip) write.call(this,text,x,y)
  }
}

function play(shoot) {
  const state = window.hud
  const start = Math.floor(state.y)*256 + Math.floor(state.x)
  const queue = [start], previous = new Map([[start,null]])
  for (const position of queue) {
    for (const next of [position+1,position-1,position+256,position-256]) {
      if (state.tiles.has(next) && !previous.has(next)) {
        queue.push(next)
        previous.set(next,position)
      }
    }
  }
  if (!previous.has(state.exit)) throw Error('Unreachable exit')
  const path = []
  for (let tile=state.exit; tile!==start; tile=previous.get(tile)) path.unshift(tile)
  if (shoot) onkeydown({keyCode:32})
  window.skip = true
  let frames=0
  for (const tile of path) {
    while (!state.text.includes('ENTER')) {
      const dx = tile%256+.5-state.x, dy = (tile>>8)+.5-state.y
      if (Math.hypot(dx,dy)<.15) break
      const delta = Math.atan2(dy,dx)-state.angle
      const keyCode = Math.cos(delta)>.997 ? 38 : Math.sin(delta)>0 ? 39 : 37
      onkeydown({keyCode})
      tick()
      onkeyup({keyCode})
      if (++frames>2400) throw Error('Stuck near '+[state.x,state.y])
    }
  }
  onkeyup({keyCode:32})
  window.skip = false
  tick()
  return {text:state.text, count:state.enemies.length, frames, steps:path.length}
}

for (const browserType of [chromium,webkit]) {
  test(browserType.name()+' loads the scanned game in airplane mode', async () => {
    const browser = await browserType.launch(browserType === chromium ? {channel:'chrome'} : {})
    try {
      const page = await browser.newPage({offline:true,hasTouch:true,viewport:{width:844,height:390}})
      const errors = []
      page.on('pageerror', e => errors.push(e.message))
      page.on('request', r => errors.push('Request: '+r.url().slice(0,24)))
      if (browserType === chromium) await page.addInitScript(observe)
      await page.goto(scan,{waitUntil:'commit'})
      const canvas = page.locator('canvas')
      await canvas.waitFor({timeout:5000})
      // WebKit can retain a reference to the loader before the game script.
      assert.equal(await page.evaluate(()=>document.scripts[document.scripts.length-1].textContent),
        readFileSync('micro/standalone.html','ascii').split('<script>')[1].split('</script>')[0])
      if (browserType === chromium) {
        await page.evaluate(()=>tick())
        const box = await canvas.boundingBox()
        await page.mouse.move(box.x+box.width*.3,box.y+box.height*.95)
        await page.mouse.down()
        assert.ok(await page.evaluate(()=>{const y=hud.y; tick(); return hud.y<y}))
        await page.mouse.up()
        await page.keyboard.down('s')
        await page.evaluate(()=>tick())
        await page.keyboard.up('s')
        const win = await page.evaluate(play,true)
        console.log(win)
        assert.match(win.text,/CLEAR/)
        assert.ok(win.count<6)
        await page.keyboard.down('Enter')
        await page.evaluate(()=>{tick();tick()})
        await page.keyboard.up('Enter')
        assert.equal(await page.evaluate(()=>hud.enemies.length),6)
        const loss = await page.evaluate(play,false)
        console.log(loss)
        assert.match(loss.text,/DIED/)
        await canvas.tap()
        await page.evaluate(()=>tick())
        assert.match(await page.evaluate(()=>hud.text),/100%/)
      } else {
        await page.waitForTimeout(160)
        const initial = await canvas.screenshot()
        await page.keyboard.down('ArrowLeft')
        await page.waitForTimeout(200)
        await page.keyboard.up('ArrowLeft')
        assert.ok(!initial.equals(await canvas.screenshot()))
      }
      assert.deepEqual(errors,[])

      // Independently decode the PNG with the optional walkthrough. This
      // page uses a fixed-layout QR reader, with no browser barcode API.
      const viewer = await browser.newPage({
        offline:true,viewport:{width:390,height:844},
        reducedMotion:browserType===webkit?'reduce':'no-preference',
      })
      const file = new URL('./inspect.html', import.meta.url).href
      viewer.on('request', request => {
        if (request.url() !== file) errors.push(request.url().slice(0,32))
      })
      viewer.on('pageerror', error => errors.push(error.message))
      viewer.setDefaultTimeout(5000)
      await viewer.goto(file)
      await viewer.evaluate(() => document.fonts.ready)
      assert.ok(await viewer.evaluate(() => document.fonts.check('24px Hangar')))
      await viewer.click('#run')
      await viewer.waitForFunction(()=>rows.length>0)
      await viewer.click('#run')
      const paused = await viewer.evaluate(()=>rows.length)
      await viewer.waitForTimeout(100)
      assert.equal(await viewer.evaluate(()=>rows.length),paused)
      assert.equal(await viewer.locator('#line').isHidden(),browserType===webkit)
      for (let i=0;i<4;i++) await viewer.click('#step')
      await viewer.waitForFunction(()=>current===4)
      assert.equal(await viewer.evaluate(()=>url),scan)
      assert.equal(await viewer.evaluate(()=>html),readFileSync('micro/standalone.html','ascii'))
      assert.ok(await viewer.evaluate(()=>document.body.scrollWidth<=innerWidth))
      await viewer.click('#play')
      await viewer.frameLocator('iframe').locator('canvas').waitFor()
      await viewer.click('#back')
      assert.equal(await viewer.locator('#run').textContent(),'Replay')
      // Both README links must work directly in a new tab.
      for (const anchor of ['play','read']) {
        const linked = await browser.newPage({offline:true,viewport:{width:844,height:390}})
        const address = file+'#'+anchor
        linked.on('request', r => {
          if (r.url().split('#')[0] !== file) errors.push(r.url().slice(0,32))
        })
        linked.on('pageerror', e => errors.push(e.message))
        linked.setDefaultTimeout(5000)
        await linked.goto(address)
        if (anchor==='play') {
          const screen = linked.frameLocator('iframe').locator('canvas')
          await screen.waitFor()
          assert.equal(await linked.locator('iframe').getAttribute('src'),scan)
          await linked.waitForTimeout(160)
          const initial = await screen.screenshot()
          await linked.keyboard.down('ArrowRight')
          await linked.waitForTimeout(200)
          await linked.keyboard.up('ArrowRight')
          assert.ok(!initial.equals(await screen.screenshot()), 'Keyboard should work on launch')
          await linked.click('#back')
          await linked.locator('#run').waitFor()
        } else {
          await linked.waitForFunction(()=>active && rows.length>0)
          await linked.click('#run')
          assert.equal(await linked.locator('#run').textContent(),'Resume')
        }
        await linked.close()
      }
      assert.deepEqual(errors,[])
    } finally {
      await browser.close()
    }
  })
}
