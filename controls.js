const $ = selector => document.querySelector(selector)
const dialog = $('dialog')
const sound = $('#sound')
const expand = $('#expand')
const pad = $('#pad')
const knob = pad.querySelector('span')
const held = new Set()
const physical = new Map()
const releases = new Map()
const specials = {
  ArrowLeft: 37, ArrowUp: 38, ArrowRight: 39, ArrowDown: 40, Escape: 27, Enter: 13, Space: 32
}

function key(code, down) {
  clearTimeout(releases.get(code))
  releases.delete(code)
  if (held.has(code) === down) return
  if (down) held.add(code)
  else held.delete(code)
  const label = code.replace(/^(Key|Digit)/, '')
  const value = specials[code] || label.charCodeAt(0)
  $('#canvas').dispatchEvent(new KeyboardEvent(down ? 'keydown' : 'keyup', {
    bubbles: true, cancelable: true, key: code === 'Space' ? ' ' : label.length === 1 ? label.toLowerCase() : label,
    code, keyCode: value, which: value
  }))
}

function pulse(code) {
  key(code, true)
  releases.set(code, setTimeout(() => key(code, false), 100))
}

function reset() {
  held.forEach(code => key(code, false))
  // A real key can be released while the QR dialog or another window has focus.
  for (const event of physical.values()) {
    $('#canvas').dispatchEvent(new KeyboardEvent('keyup', {
      bubbles: true, cancelable: true, code: event.code, key: event.key,
      keyCode: event.keyCode, which: event.which
    }))
  }
  physical.clear()
  knob.style.transform = ''
  document.querySelectorAll('.held').forEach(el => el.classList.remove('held'))
}

function move(event) {
  if (!pad.hasPointerCapture(event.pointerId)) return
  const r = pad.getBoundingClientRect()
  const x = (event.clientX - r.left) / r.width * 2 - 1
  const y = (event.clientY - r.top) / r.height * 2 - 1
  const scale = 52 / Math.max(1, Math.hypot(x, y))
  knob.style.transform = 'translate(' + x * scale + '%, ' + y * scale + '%)'
  key('ArrowLeft', x < -.32)
  key('ArrowRight', x > .32)
  key('ArrowUp', y < -.32)
  key('ArrowDown', y > .32)
}

function focusGame() {
  $('#canvas').focus({preventScroll: true})
}

export function controls(canvas) {
  canvas.oncontextmenu = event => event.preventDefault()
  $('#menu').disabled = false
  $('#menu').onclick = () => { focusGame(); pulse('Escape') }
  pad.onpointerdown = event => {
    focusGame()
    pad.setPointerCapture(event.pointerId)
    move(event)
  }
  pad.onpointermove = move
  pad.onlostpointercapture = () => {
    knob.style.transform = ''
    for (const code of ['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown']) key(code, false)
  }
  for (const button of document.querySelectorAll('[data-key]')) {
    const code = button.dataset.key
    let started
    button.onpointerdown = event => {
      event.preventDefault()
      focusGame()
      button.setPointerCapture(event.pointerId)
      button.classList.add('held')
      started = performance.now()
      key(code, true)
    }
    const release = () => {
      if (!button.classList.contains('held')) return
      button.classList.remove('held')
      // Keep a short tap down across at least one game tick, even at low FPS.
      const delay = Math.max(0, 110 - (performance.now() - started))
      releases.set(code, setTimeout(() => key(code, false), delay))
    }
    button.onpointerup = button.onpointercancel = button.onlostpointercapture = release
    button.onclick = event => { if (!event.detail) pulse(code) }
  }
  window.addEventListener('blur', reset)
  document.addEventListener('visibilitychange', reset)
  const audio = window.Module.SDL2?.audioContext
  if (audio) {
    function reflect() {
      const active = audio.state === 'running'
      sound.setAttribute('aria-pressed', active)
      sound.title = active ? 'Mute sound' : 'Enable sound'
      sound.setAttribute('aria-label', sound.title)
    }
    sound.disabled = false
    audio.onstatechange = reflect
    reflect()
    sound.onclick = () => {
      if (audio.state === 'running') audio.suspend()
      else audio.resume()
      focusGame()
    }
  } else sound.hidden = true
}

$('#qr').onclick = () => {
  reset()
  if (!$('#code').src) $('#code').src = $('.save').href
  dialog.showModal()
}
$('#close').onclick = () => dialog.close()
dialog.onclose = focusGame
for (const type of ['keydown', 'keyup']) {
  window.addEventListener(type, event => {
    if (!event.isTrusted) return
    const button = event.target instanceof HTMLButtonElement && ['Space', 'Enter'].includes(event.code)
    if (type === 'keydown' && (dialog.open || button)) {
      event.stopImmediatePropagation()
      return
    }
    if (event.code === 'KeyW' || event.code === 'KeyS') {
      event.stopImmediatePropagation()
      event.preventDefault()
      key(event.code === 'KeyW' ? 'ArrowUp' : 'ArrowDown', type === 'keydown')
    } else if (type === 'keydown') {
      physical.set(event.code, event)
    } else {
      physical.delete(event.code)
    }
  }, true)
}
dialog.onclick = event => { if (event.target === dialog) dialog.close() }
if (!document.fullscreenEnabled) expand.hidden = true
expand.onclick = async () => {
  if (document.fullscreenElement) await document.exitFullscreen()
  else await document.documentElement.requestFullscreen()
  focusGame()
}
