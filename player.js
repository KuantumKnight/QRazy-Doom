import { controls } from './controls.js'

const $ = selector => document.querySelector(selector)
const status = $('#status')
const progress = $('progress')
const canvas = $('#canvas')
const dialog = $('dialog')
const release = window.release
const boot = $('#boot')
const steps = [...document.querySelectorAll('#steps li')]
const skip = $('#skip')
let intro = Promise.resolve()
let fastForward
const skipped = new Promise(resolve => { fastForward = resolve })

function finishStep(item) {
  item.removeAttribute('aria-current')
  item.className = 'done'
  item.querySelector('b').textContent = '✓'
}

// Show milestones in order without blocking the decoder or the engine.
function stage(index, detail) {
  intro = intro.then(() => {
    if (document.documentElement.dataset.state === 'error') return
    if (index > 0) finishStep(steps[index - 1])
    const current = steps[index]
    current.setAttribute('aria-current', 'step')
    current.querySelector('small').textContent = detail
    status.textContent = current.querySelector('div').firstChild.textContent + ' · ' + detail
    $('#phase').textContent = '0' + (index + 1) + ' / 04'
    boot.dataset.step = String(index + 1)
    progress.value = index
    if (!skip.hidden) {
      const duration = [460, 760, 640, 540][index]
      return Promise.race([skipped, new Promise(resolve => setTimeout(resolve, duration))])
    }
  })
}

function skipIntro() {
  skip.hidden = true
  boot.classList.add('instant')
  fastForward()
}
skip.onclick = skipIntro
if (matchMedia('(prefers-reduced-motion: reduce)').matches) skipIntro()

function fail(error) {
  console.error(error)
  document.documentElement.dataset.state = 'error'
  skipIntro()
  boot.hidden = false
  status.textContent = error.message || 'Unable to start the game.'
  progress.hidden = true
  $('#retry').hidden = false
}

$('#retry').onclick = () => location.reload()

async function inflate(data, format) {
  const stream = new Blob([data]).stream().pipeThrough(new DecompressionStream(format))
  return new Uint8Array(await new Response(stream).arrayBuffer())
}

async function verify(data, hash) {
  const result = new Uint8Array(await crypto.subtle.digest('SHA-256', data))
  if (Array.from(result, n => n.toString(16).padStart(2, '0')).join('') !== hash) {
    throw new Error('Game verification failed. Reload the original QR image.')
  }
}

// Read raw RGBA16 samples. An HTML canvas would discard half their bits.
async function readGame() {
  const { side: width, border, corner, bytes, pngBytes, digest } = release
  const response = await fetch(release.image || 'qr.png')
  if (!response.ok) throw new Error('Cannot load qr.png. Check the connection and try again.')
  const png = new Uint8Array(await response.arrayBuffer())
  const view = new DataView(png.buffer)
  if (png.length !== pngBytes || view.getUint32(0) !== 0x89504e47 ||
      view.getUint32(16) !== width || view.getUint32(20) !== width ||
      view.getUint16(24) !== 0x1006 || view.getUint32(37) !== 0x49444154 ||
      view.getUint32(33) !== png.length - 57) {
    throw new Error('The QR image changed. Use the original PNG without optimization.')
  }
  const source = URL.createObjectURL(new Blob([png], { type: 'image/png' }))
  $('#preview').src = source
  stage(1, width + ' × ' + width + ' · RGBA16')
  const rows = await inflate(png.subarray(41, -16), 'deflate')
  const stride = 1 + width * 8
  if (rows.length !== stride * width) throw new Error('Incomplete QR image.')
  // The quiet zone contains light data pixels. The three finder squares
  // carry four bytes each so their visible channels stay pure black or white.
  const near = pos => pos >= border && pos < border + corner
  const far = pos => near(width - 1 - pos)
  const data = new Uint8Array(bytes + 6)
  let j = 0
  for (let y = 0; y < width; y++) {
    if (rows[y * stride]) throw new Error('Unsupported PNG filter.')
    let i = y * stride + 1
    for (let x = 0; x < width && j < bytes; x++, i += 8) {
      data[j++] = rows[i + 1]
      data[j++] = rows[i + 3]
      data[j++] = rows[i + 5]
      data[j++] = rows[i + 7]
      if ((near(y) && (near(x) || far(x))) || (far(y) && near(x))) continue
      data[j++] = (rows[i] << 2) | ((rows[i + 2] & 63) >> 4)
      data[j++] = (rows[i + 2] << 4) | ((rows[i + 4] & 63) >> 2)
      data[j++] = (rows[i + 4] << 6) | (rows[i + 6] & 63)
    }
  }
  const payload = data.subarray(0, bytes)
  stage(2, 'SHA-256 · ' + bytes.toLocaleString('en-US') + ' B')
  await verify(payload, digest)
  // Share the exact verified PNG even after the player goes offline.
  $('.save').href = source
  return payload
}

async function readPart(source, [start, length, method]) {
  const chunk = source.subarray(start, start + length)
  return method === 0 ? chunk : inflate(chunk, 'deflate-raw')
}

async function sharewareWad(archive) {
  const parts = await Promise.all(release.disks.map(entry => readPart(archive, entry)))
  const joined = new Uint8Array(await new Blob(parts).arrayBuffer())
  return readPart(joined, release.wad)
}

async function loadWad(archive) {
  const wad = release.disks ? await sharewareWad(archive) : await inflate(archive, 'gzip')
  await verify(wad, release.wadHash)
  return wad
}

const config = [
  'key_up 72', 'key_down 80', 'key_left 75', 'key_right 77',
  'key_strafeleft 30', 'key_straferight 32', 'key_fire 57', 'key_use 18',
  'key_speed 42', 'use_mouse 0', 'screenblocks 10', 'usegamma 1',
  'sfx_volume 8', 'music_volume 6', 'snd_sfxdevice 3', 'snd_musicdevice 3', ''
].join('\n')

async function launch() {
  if (!release) throw new Error('Missing game build. Reload the page.')
  if (!window.isSecureContext || !crypto.subtle) {
    throw new Error(release.image ? 'Open the saved file directly in Chrome or Edge.' : 'Open the HTTPS site or use localhost.')
  }
  if (!window.DecompressionStream || !window.WebAssembly) throw new Error('Open this page in a current browser.')
  const shareware = release.edition === 'Shareware'
  const filename = shareware ? 'doom1.wad' : 'doom.wad'
  const label = shareware ? 'Shareware · Ep. 01' : release.edition + ' · Private'
  document.title = 'QRazy Doom · ' + label
  $('.edition').textContent = label.toUpperCase()
  $('dialog p').textContent = 'DOOM ' + label
  if (shareware) {
    $('#offline').hidden = Boolean(release.image)
    document.querySelectorAll('[data-key=Digit6],[data-key=Digit7]').forEach(b => b.remove())
    $('#slots').textContent = '1–5'
  }
  stage(0, (release.image ? 'LOCAL' : 'PNG') + ' · ' + (release.pngBytes / 1e6).toFixed(2) + ' MB')
  const payload = await readGame()
  const [wasmBinary, wad] = await Promise.all([
    inflate(payload.subarray(0, release.wasmBytes), 'gzip'),
    loadWad(payload.subarray(release.wasmBytes))
  ])
  stage(3, 'E1M1 · ' + filename.toUpperCase())
  window.Module = {
    canvas, wasmBinary,
    // The WebAssembly port blocks on OPL initialization. Keep SDL sound effects.
    arguments: ['-iwad', filename, '-window', '-nogui', '-nomusic', '-config', 'default.cfg',
      '-width', '640', '-height', '480', '-warp', '1', '1', '-skill', '3'],
    preRun() {
      Module.FS.writeFile('/' + filename, wad)
      Module.FS.writeFile('/default.cfg', config)
    },
    // The runtime already suspends and resumes the loop for its own async I/O.
    // Skip frames here to avoid resuming it twice while a sleep is pending.
    preMainLoop() { return !dialog.open && !document.hidden },
    onAbort(reason) { fail(new Error('Engine stopped. Reload to play again. ' + (reason || ''))) },
    onExit() { fail(new Error('Game closed. Reload to start again.')) },
    postRun() {
      intro.then(() => {
        if (document.documentElement.dataset.state === 'error') return
        finishStep(steps[steps.length - 1])
        progress.value = steps.length
        status.textContent = 'Game ready'
        controls(canvas)
        document.documentElement.dataset.state = 'playing'
        boot.hidden = true
        $('#qr').disabled = false
        canvas.focus({ preventScroll: true })
      }).catch(fail)
    }
  }
  const script = document.createElement('script')
  script.src = release.loader || 'chocolate-doom.js'
  script.integrity = release.integrity
  script.onerror = () => fail(new Error('Cannot load the verified browser engine.'))
  document.head.append(script)
}

launch().catch(fail)
