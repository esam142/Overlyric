// Overlyric on screen: the ranked overlay (overlay.html) and the control
// panel's preview (overlay.html?preview=1) both run this. It reads /now, which
// carries the song line and the settings, and animates each line word by word.
'use strict'

const params = new URLSearchParams(location.search)
const PREVIEW = params.has('preview')
const FORCE_DEMO = params.has('demo')
const stage = document.getElementById('stage')
const pill = document.getElementById('pill')
// 3D mode: lines live in #world, which the guessed camera (from /view) turns and moves.
const world = document.createElement('div')
world.id = 'world'
stage.appendChild(world)
if (PREVIEW) document.body.classList.add('preview')

const INK = '#14062B'
// FONTS comes from looks.js, shared with the settings panel.

// ENTER, EXIT, IDLE, rand and sign come from looks.js too.

// Whole-line motion over the line's time on screen, added on top of where it sits: [keyframes(power), easing].
// Moving along the line's own depth axis makes it come at you (or leave) in both flat and 3D modes.
const DRIFT = {
  toward: (k) => [[{ transform: 'translateZ(0)' }, { transform: `translateZ(${340 * k}px)` }], 'cubic-bezier(.25,.1,.4,1)'],
  past: (k) => [[{ transform: 'translateZ(0)' }, { transform: `translateZ(${520 * k}px) translateY(${-30 * k}px)` }], 'cubic-bezier(.6,0,.9,.5)'],
  away: (k) => [[{ transform: 'translateZ(0)' }, { transform: `translateZ(${-420 * k}px) translateY(${-60 * k}px)` }], 'cubic-bezier(.2,.6,.4,1)'],
  swirl: (k) => [[{ transform: 'translateZ(0) rotateZ(0)' }, { transform: `translateZ(${160 * k}px) rotateZ(${sign() * 14 * k}deg)` }], 'ease-in-out'],
}

const DEMO = [
  'Neon on the walls and sparks along the street',
  'Every word I sing lands right beneath my feet',
  'The city hums beneath a brass-gold moon',
  'Every alley sings a different tune',
  'Walk the lane, the words will follow you',
  'Hold the line until the chorus breaks',
]

// Right-to-left scripts (Arabic, Hebrew, Persian, Urdu) read from the right; their letters join, so never split them.
const RTL_CHAR = /[֐-ࣿיִ-﷿ﹰ-﻿]/
const RTL_ALL = /[֐-ࣿיִ-﷿ﹰ-﻿]/g
const LATIN_ALL = /[A-Za-zÀ-ɏ]/g
const isRtl = (text) => (text.match(RTL_ALL) || []).length > (text.match(LATIN_ALL) || []).length

// Word indexes in the order they sit on screen, left to right. A right-to-left line is reversed,
// but a run of left-to-right words inside it (English in an Arabic line) keeps its own order.
function visualOrder(texts, rtl) {
  if (!rtl) return texts.map((_, i) => i)
  const out = []
  let run = []
  for (let i = texts.length - 1; i >= 0; i--) {
    if (!RTL_CHAR.test(texts[i]) && /[A-Za-zÀ-ɏ]/.test(texts[i])) run.unshift(i)
    else {
      out.push(...run, i)
      run = []
    }
  }
  return out.concat(run)
}

// About how many syllables a word has: vowel groups in Latin script; for Arabic-like scripts (short vowels unwritten) half the letters.
function syllables(word) {
  if (RTL_CHAR.test(word)) return Math.max(1, Math.round((word.match(RTL_ALL) || []).length / 2))
  const groups = (word.toLowerCase().match(/[aeiouyà-ÿ]+/g) || []).length
  return Math.max(1, groups - (groups > 1 && /[^aeiou]e$/i.test(word) ? 1 : 0))
}

// When each word of the line starts, on the song clock. Real times when the lyrics have them;
// otherwise spread by syllables over the time to the next line, but never slower than about
// 1.3 syllables a second, so a long music break after a line doesn't stretch the singing.
function wordStarts(f, parts) {
  if (Array.isArray(f.word_ms) && f.word_ms.length === parts.length) return f.word_ms
  const syl = parts.map(syllables)
  const total = syl.reduce((a, b) => a + b, 0) || 1
  const span = Math.min(Math.max(600, f.next_ms - f.line_ms) * 0.88, Math.max(600, total * 750))
  let before = 0
  return syl.map((n) => {
    const at = f.line_ms + (before / total) * span
    before += n
    return at
  })
}


let S = null // settings
let colors = ['#FF2E97']
let srev = -1
let feed = null
let feedAt = 0
let lastOk = 0
let key = ''
let count = 0
let lines = []
let view = { yaw: 0, pitch: 0, x: 0, z: 0, fov: 90 }
let viewSource = null
let cam = null // { M: world matrix, f: focal length in px, K: px per game unit }
const DEG = Math.PI / 180
const NEAR = 0.18 // as a share of the focal length: closer than this, a line has been walked through

function songNow(f, now) {
  return f.position_ms + (f.playing ? now - feedAt : 0)
}

function demoFeed(now) {
  const each = Number(params.get('every')) || 3600 // ?every=1200 tries a fast song
  const t = now % (each * DEMO.length)
  const index = Math.floor(t / each)
  return { status: 'ok', playing: true, title: 'Demo song', artist: 'Overlyric', index, line: DEMO[index],
    next: DEMO[(index + 1) % DEMO.length], line_ms: index * each, next_ms: (index + 1) * each, position_ms: t, demo: true }
}

async function poll() {
  try {
    const f = await (await fetch('/now', { cache: 'no-store' })).json()
    feed = f
    feedAt = performance.now()
    lastOk = feedAt
    if (f.srev !== srev) {
      srev = f.srev
      S = f.settings
      colors = f.colors
      restyle()
    }
  } catch {
    // companion offline: the frame loop hides everything after 2 s
  }
}

function restyle() {
  const [family, weight, spacing, stretch] = FONTS[S.font] || FONTS.bold
  stage.style.setProperty('--font', family)
  stage.style.setProperty('--weight', weight)
  stage.style.setProperty('--spacing', spacing)
  stage.style.setProperty('--stretch', stretch)
  stage.style.textTransform = { upper: 'uppercase', lower: 'lowercase' }[S.case] || 'none'
  pill.style.setProperty('--font', family)
  stage.style.setProperty('--alpha', S.opacity / 100)
  stage.classList.toggle('world', is3D())
  if (is3D() && !PREVIEW && !viewSource) {
    viewSource = new EventSource('/view') // reconnects by itself
    viewSource.onmessage = (e) => (view = JSON.parse(e.data))
  } else if (!is3D() && viewSource) {
    viewSource.close()
    viewSource = null
  }
  if (!is3D()) stage.style.perspective = ''
  // Show the new look right away: the current line comes back in the new style.
  retireAll(performance.now(), true)
  key = ''
}

function effective(now) {
  const real = feed && feed.status === 'ok' && feed.playing && feed.line !== undefined
  if (PREVIEW && (FORCE_DEMO || !real)) return demoFeed(now)
  return feed
}

function is3D() {
  return S && S.space === 'world'
}

// The preview has no game: it walks slowly ahead while looking around.
let fake = null
function previewView(now) {
  if (!fake) fake = { yaw: 0, pitch: 0, x: 0, z: 0, fov: 90, at: now }
  const dt = Math.min(0.1, (now - fake.at) / 1000)
  fake.at = now
  fake.yaw = 22 * Math.sin(now / 5200)
  fake.pitch = 4 * Math.sin(now / 3700)
  const v = S.walk_speed * 0.6 * dt
  fake.x += Math.sin(fake.yaw * DEG) * v
  fake.z -= Math.cos(fake.yaw * DEG) * v
  return fake
}

// Deadlock's view: field of view as Source games define it (across a 4:3 frame), camera behind and right of the hero.
function camera(v) {
  const f = ((2 / 3) * innerHeight) / Math.tan((v.fov / 2) * DEG)
  const K = f / S.ahead // a line spawned 'ahead' units away shows at its normal screen size
  const yaw = v.yaw * DEG
  const pitch = v.pitch * DEG
  const fwd = [Math.sin(yaw) * Math.cos(pitch), -Math.sin(pitch), -Math.cos(yaw) * Math.cos(pitch)]
  const right = [Math.cos(yaw), 0, Math.sin(yaw)]
  const pivot = [v.x * K, -86 * K, v.z * K]
  const pos = [0, 1, 2].map((i) => pivot[i] - fwd[i] * 135 * K + right[i] * 34 * K)
  const M = new DOMMatrix().translate(0, 0, f).rotateAxisAngle(1, 0, 0, v.pitch).rotateAxisAngle(0, 1, 0, v.yaw)
    .translate(-pos[0], -pos[1], -pos[2])
  return { M, f, K, yaw: v.yaw, pitch: v.pitch }
}

// Turn and move the world, hide lines behind or right on top of the camera, and keep each line's screen spot fresh.
function moveWorld(now) {
  cam = camera(PREVIEW ? previewView(now) : view)
  world.style.transform = cam.M.toString()
  stage.style.perspective = `${cam.f}px`
  for (const l of lines) {
    if (!l.p) continue // a flat line on its way out after a mode switch
    const q = cam.M.transformPoint(l.p)
    const depth = cam.f - q.z
    const near = depth / cam.f
    l.el.style.visibility = near > NEAR ? '' : 'hidden'
    l.el.style.opacity = near > NEAR && near < NEAR + 0.25 ? String((near - NEAR) / 0.25) : ''
    if (near > NEAR) {
      l.cx = innerWidth / 2 + (q.x * cam.f) / depth
      l.cy = innerHeight / 2 + (q.y * cam.f) / depth
    }
  }
}

// A short "Lyrics on/off" note when the switch flips, so the hotkey answers even between lines.
const toast = document.body.appendChild(Object.assign(document.createElement('div'), { id: 'toast', className: 'hidden' }))
let lastOn = null
let toastUntil = 0

function powerToast(on, now) {
  if (lastOn !== null && on !== lastOn) {
    toast.textContent = on ? 'Lyrics on' : 'Lyrics off'
    toastUntil = now + 1400
  }
  lastOn = on
  toast.classList.toggle('hidden', now > toastUntil)
}

// SONG LYRICS under EXIT GAME in Deadlock's Esc menu (the lyrics app guesses when that menu is open). The overlay
// lets clicks through, so it asks the overlay app to catch them only while the pointer is on this entry.
const menu = document.body.appendChild(Object.assign(document.createElement('div'), { id: 'menu', className: 'hidden' }))
menu.innerHTML = '<span class="dot"></span><span>SONG LYRICS</span><span class="state"></span>'
const host = window.lyricsOverlay // only inside the overlay app
let menuShown = false
let catching = false

function catchClicks(on) {
  if (host && on !== catching) host.clickable((catching = on))
}
menu.addEventListener('pointerenter', () => catchClicks(true))
menu.addEventListener('pointerleave', () => catchClicks(false))
menu.addEventListener('pointerdown', () => host && host.openSettings())

function drawMenu(show) {
  if (show !== menuShown) {
    menuShown = show
    menu.classList.toggle('hidden', !show)
    if (!show) catchClicks(false)
  }
  if (show) Object.assign(menu.lastChild, { textContent: S.on ? 'ON' : 'OFF', className: S.on ? 'state' : 'state off' })
}

// "Wait for the singer": the lyrics app's guess (feed.voice) of whether the singer is singing right now.
let lastVoice = null
let voiceRose = false

function frame(now) {
  requestAnimationFrame(frame)
  if (!S) return
  const voice = feed ? feed.voice : null
  voiceRose = lastVoice === false && voice === true
  lastVoice = voice
  if (is3D()) moveWorld(now)
  const offline = now - lastOk > 2000
  const f = offline && !PREVIEW ? null : effective(now)
  if (!PREVIEW) powerToast(S.on, now)
  drawMenu(!PREVIEW && !offline && !!(feed && feed.menu && feed.focus))
  const hideAll = !PREVIEW && (offline || !S.on || (S.only_in_game && feed && !feed.focus))
  stage.classList.toggle('hidden', hideAll)
  pill.classList.toggle('hidden', hideAll || !S.pill || !f || !f.title || !f.playing)

  const live = f && f.status === 'ok' && f.playing
  if (!live) {
    if (key !== '') retireAll(now)
    key = ''
  } else {
    const k = `${f.title}\n${f.index}`
    if (k !== key) {
      key = k
      if (f.line.trim() === '') retireAll(now)
      else {
        if (S.next_line === 'replace') retireAll(now, true) // the old line clears out as the new one comes
        spawn(f, now)
      }
    }
  }

  const staying = lines.filter((l) => !l.leaving)
  staying.slice(0, Math.max(0, staying.length - S.lines)).forEach((l) => retire(l, now))
  for (const l of staying) if (now > l.lastAt + S.stay * 1000) retire(l, now)
  for (const l of lines) step(l, now)
  lines = lines.filter((l) => {
    const done = l.leaving && l.words.every((w) => w.gone)
    if (done) l.el.remove()
    return !done
  })
  if (f) drawPill(f, now)
}

function spd() {
  return 100 / S.speed
}

function spawn(f, now) {
  const n = count++
  const W = innerWidth
  const H = innerHeight
  const unit = H / 1440
  const base = 46 * unit * (S.size / 100)
  const lineColor = colors[n % colors.length]
  const parts = f.line.split(/\s+/).filter(Boolean)

  const el = document.createElement('div')
  el.className = 'line'
  ;(is3D() ? world : stage).appendChild(el)

  // Words, measured before they are placed.
  const words = parts.map((text, k) => {
    const last = k === parts.length - 1
    const colored = S.accent === 'all' || (S.accent === 'last' && last) || (S.accent === 'random' && (last || Math.random() < 0.3))
    const color = colored ? (S.accent === 'all' ? colors[(n + k) % colors.length] : lineColor) : S.plain_color
    const size = colored ? base * (S.accent_size / 100) : base
    const slot = document.createElement('div')
    slot.className = 'slot'
    const idle = document.createElement('span')
    idle.className = 'idle'
    const w = document.createElement('span')
    w.className = 'w'
    w.style.fontSize = `${size}px`
    w.style.color = color
    w.style.textShadow = shadowFor(color, colored ? color : lineColor, size)
    w.dir = 'auto' // punctuation lands on the right side of an Arabic word
    const split = S.reveal === 'letter' && !RTL_CHAR.test(text)
    if (split) {
      for (const ch of text) {
        const l = document.createElement('span')
        l.className = 'l'
        l.textContent = ch
        w.appendChild(l)
      }
    } else {
      w.textContent = text
    }
    idle.appendChild(w)
    slot.appendChild(idle)
    el.appendChild(slot)
    return { text, slot, idle, w, size, split, width: 0, gone: false, shown: false, at: 0 }
  })
  for (const w of words) w.width = w.w.offsetWidth

  // Layout along a straight or curved path, then the whole line turns sideways and slopes.
  const gap = 0.3 * base
  const length = words.reduce((s, w) => s + w.width, 0) + gap * (words.length - 1)
  const bendDeg = n % 2 === 1 ? 50 * (S.curve / 50) : 0
  const bend = (n >> 1) % 2 ? 1 : -1
  const radius = bendDeg > 0 ? length / ((bendDeg * Math.PI) / 180) : 0
  let along = -length / 2
  for (const i of visualOrder(parts, isRtl(f.line))) {
    const w = words[i]
    const mid = along + w.width / 2
    along += w.width + gap
    let x = mid
    let y = 0
    let angle = 0
    if (radius) {
      const th = mid / radius
      x = radius * Math.sin(th)
      y = -bend * radius * (1 - Math.cos(th))
      angle = (-bend * th * 180) / Math.PI
    }
    w.slot.style.transform = `translate(${x}px, ${y}px) translate(-50%, -50%) rotate(${angle}deg)`
  }
  const slope = sign() * rand(8, 25) * (S.tilt / 50)
  const turn = (n % 2 ? 1 : -1) * rand(20, 40) * (S.tilt / 50)
  // How far the line reaches up or down from its center, so it stays on screen.
  const half = length / 2
  const reach = half * Math.abs(Math.sin((slope * Math.PI) / 180)) + (radius ? radius * (1 - Math.cos(half / radius)) : 0) + base
  const [cx, cy] = placeLine(length, base, reach)
  let p = null
  if (is3D() && cam) {
    // Pin the line in the world where it would show on screen, a little nearer or farther; it faces the camera.
    const k = rand(0.85, 1.3)
    const d = cam.f * k
    p = cam.M.inverse().transformPoint(new DOMPoint((cx - W / 2) * k, (cy - H / 2) * k, cam.f - d))
    el.style.transform = `translate3d(${p.x}px, ${p.y}px, ${p.z}px) rotateY(${-cam.yaw}deg) rotateX(${-cam.pitch}deg) ` +
      `rotateY(${turn}deg) rotateZ(${-slope}deg) scale(${k})`
  } else {
    el.style.transform = `translate(${cx}px, ${cy}px) rotateY(${turn}deg) rotateZ(${-slope}deg)`
  }

  // When each word shows, on the page clock. Fast lines speed everything up so words never pile up.
  const total = parts.reduce((s, p) => s + p.length, 0) || 1
  const enterMs = (ENTER[S.enter] || ENTER.twist)[1]
  const needs = { word: (parts.length - 1) * 70, letter: (total - 1) * 35 }[S.reveal] || 0
  const lineGap = f.next_ms > f.line_ms ? f.next_ms - f.line_ms : 4000
  const tempo = S.adapt ? Math.min(1, Math.max(0.25, (0.35 * lineGap) / ((needs + enterMs) * spd()))) : 1
  const wordMs = 70 * spd() * tempo
  const songMs = songNow(f, now)
  const starts = wordStarts(f, parts)
  let letters = 0
  words.forEach((w, k) => {
    if (S.reveal === 'line') w.at = now
    else if (S.reveal === 'letter') w.at = now + letters * 35 * spd() * tempo
    else if (S.reveal === 'sung') w.at = now + Math.max(0, starts[k] - songMs)
    else w.at = now + k * wordMs
    letters += w.text.length
  })
  for (const w of words) w.tempo = tempo
  // The line travels the same way whatever the song's pace: fast songs move faster.
  const drift = DRIFT[S.drift]
  if (drift) {
    const [frames, easing] = drift(S.drift_power / 100)
    const life = S.next_line === 'replace' ? Math.max(1200, lineGap) : S.stay * 1000
    // shortcut: 3D culling still uses the line's start spot, fine while it moves a few hundred px; track it if lines travel far
    el.animate(frames, { duration: life, easing, fill: 'forwards', composite: 'add' })
  }
  const line = { el, words, n, color: lineColor, cx, cy, p, length, tempo, shift: 0, leaving: false, leaveAt: 0, lastAt: Math.max(...words.map((w) => w.at)) }
  lines.push(line)
}

function shadowFor(color, glowColor, size) {
  const layers = []
  if (S.shadow) layers.push(`${0.06 * size}px ${0.06 * size}px 0 ${INK}`)
  if (S.glow > 0) {
    const g = S.glow / 100
    layers.push(`0 0 ${0.12 * size * g}px ${glowColor}`, `0 0 ${0.35 * size * g}px ${glowColor}aa`)
  }
  return layers.join(', ') || 'none'
}

// Where a new line goes: of 16 tries, the spot clear of the crosshair and farthest from the last two lines.
function placeLine(length, base, reach) {
  const W = innerWidth
  const H = innerHeight
  const half = Math.min(length / 2, W * 0.42)
  const unit = W / 2560
  const recent = lines.filter((l) => !l.leaving).slice(-2)
  const band = {
    scatter: () => [rand(Math.min(W / 2, 0.06 * W + half), Math.max(W / 2, 0.94 * W - half)), rand(0.12 * H, 0.84 * H)],
    hero: () => [W / 2 - 140 * unit + rand(-450, 450) * unit, 0.56 * H + rand(-300, 120) * unit],
    top: () => [W / 2 + rand(-0.12, 0.12) * W, rand(0.1, 0.3) * H],
    center: () => [W / 2 + rand(-0.1, 0.1) * W, rand(0.26, 0.38) * H],
    bottom: () => [W / 2 + rand(-0.06, 0.06) * W, rand(0.66, 0.84) * H],
  }[S.place] || (() => [W / 2, H / 2])
  const clear = S.clear_center && (S.place === 'scatter' || S.place === 'hero')
  let best = null
  let bestScore = -Infinity
  for (let i = 0; i < 16; i++) {
    const [x, y] = band()
    let score = Math.min(Infinity, ...recent.map((l) => Math.hypot(l.cx - x, (l.cy - y) * 2.5)))
    if (!isFinite(score)) score = 0
    // The crosshair box: the middle third across, the middle quarter down.
    if (clear && Math.abs(x - W / 2) < half + W * 0.12 && Math.abs(y - H / 2) < reach + H * 0.08) score -= 1e6
    if (y - reach < 0.03 * H || y + reach > 0.97 * H) score -= 1e5 // off screen: worse than near another line
    if (score > bestScore) {
      bestScore = score
      best = [x, y]
    }
  }
  return best
}

// While the singer pauses, the next word waits (up to 1.5 s), and the rest of the line waits with it.
// When the singer starts again, a word due within 0.7 s comes in right away.
function waitForSinger(line, now) {
  const dt = now - (line.stepAt ?? now)
  line.stepAt = now
  const next = line.words.find((w) => !w.shown)
  if (!next || line.leaving || PREVIEW || S.reveal !== 'sung' || !S.voice_gate) return
  const late = now - (next.at + line.shift)
  if (feed.voice === false && late >= 0 && (next.held || 0) < 1500) {
    next.held = (next.held || 0) + dt
    line.shift += dt
  } else if (voiceRose && late < 0 && late > -700) {
    line.shift += late
  }
}

function step(line, now) {
  waitForSinger(line, now)
  for (const w of line.words) {
    if (!w.shown && !line.leaving && now >= w.at + line.shift) {
      w.shown = true
      show(w)
    }
    if (line.leaving && !w.out && now >= w.leaveAt) {
      w.out = true
      if (!w.shown) {
        w.gone = true
        continue
      }
      const [frames, ms, easing] = (EXIT[line.exit] || EXIT.fade)()
      w.anim?.cancel()
      const duration = line.quick ? Math.min(180, ms * spd()) : ms * spd() * line.tempo
      const a = w.w.animate(frames, { duration, easing, fill: 'forwards' })
      a.onfinish = () => {
        w.gone = true
        w.slot.remove()
      }
    }
  }
}

function show(w) {
  const [frames, ms, easing] = ENTER[S.enter] || ENTER.twist
  if (w.split) {
    w.w.style.opacity = 1
    ;[...w.w.children].forEach((l, i) => l.animate(frames, { duration: ms * spd() * w.tempo, easing, delay: i * 35 * spd() * w.tempo, fill: 'backwards' }))
  } else {
    w.anim = w.w.animate(frames, { duration: ms * spd() * w.tempo, easing, fill: 'backwards' })
    w.w.style.opacity = 1
  }
  const idle = IDLE[S.idle]
  if (idle) {
    const [frames2, ms2, easing2, direction, phase] = idle
    const k = [...w.slot.parentNode.children].indexOf(w.slot)
    w.idle.animate(frames2, { duration: ms2 * spd(), easing: easing2, direction, iterations: Infinity, delay: k * phase * spd() })
  }
}

function retire(line, now, quick = false) {
  if (line.leaving && (!quick || line.quick)) return
  line.leaving = true
  line.quick = quick
  line.exit = S.exit
  // A quick exit also hurries words still waiting to leave from a slow exit.
  line.words.forEach((w, k) => {
    if (!w.out) w.leaveAt = now + (S.leave === 'word' && !quick ? k * 90 * spd() * line.tempo : 0)
  })
}

function retireAll(now, fast = false) {
  for (const l of lines) retire(l, now, fast)
}

// The now-playing bar: time, a dot in the line's color, the line with the sung word lit, the next line faded.
let pillKey = ''
function drawPill(f, now) {
  if (pill.classList.contains('hidden')) return
  const words = (f.line || '').split(/\s+/).filter(Boolean)
  const ms = songNow(f, now)
  const starts = wordStarts(f, words)
  let sung = 0
  while (sung + 1 < words.length && starts[sung + 1] <= ms) sung++
  const sec = Math.max(0, Math.floor(ms / 1000))
  const accent = lines.length ? lines[lines.length - 1].color : colors[0]
  const pk = `${f.title}|${f.index}|${sung}|${sec}|${accent}`
  if (pk === pillKey) return
  pillKey = pk
  pill.style.setProperty('--accent', accent)
  pill.replaceChildren()
  const time = document.createElement('span')
  time.className = 'time'
  time.textContent = `${Math.floor(sec / 60)}:${String(sec % 60).padStart(2, '0')}`
  const dot = document.createElement('span')
  dot.className = 'dot'
  pill.append(time, dot)
  const shown = words.length ? words : ['♪']
  for (const k of visualOrder(shown, isRtl(f.line || ''))) {
    const s = document.createElement('span')
    s.className = k === sung ? 'pw sung' : 'pw'
    s.textContent = shown[k]
    s.dir = 'auto'
    pill.append(s)
  }
  if (f.next) {
    const nx = document.createElement('span')
    nx.className = 'next'
    nx.textContent = f.next
    nx.dir = 'auto'
    pill.append(nx)
  }
}

setInterval(poll, 100)
poll()
requestAnimationFrame(frame)
