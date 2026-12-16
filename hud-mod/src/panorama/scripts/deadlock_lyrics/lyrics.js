// Overlyric HUD layer for Deadlock: the song line from the lyrics companion, drawn over the
// HUD word by word on slanted and curved lines. UI only: it reads nothing from the game.
// Data path: a hidden HTML panel opens the bridge page (https), which reads the
// companion on this PC and passes each update in its page title ("dll:" + JSON).
'use strict'

const CONFIG = {
  bridgeUrl: '__BRIDGE_URL__', // set by build_hud_mod.py
  heroX: -140, // the hero's screen spot, from the center, at 1080 tall
  heroY: 0.56,
}

const INK = '#14062Bff'
const stage = $('#DLStage')
const pill = $('#DLPill')
const root = $.GetContextPanel()

let S = null
let colors = ['#FF2E97']
let feed = null
let feedAt = 0
let lastTitleAt = 0
let key = ''
let count = 0
let lines = []

// ---------------------------------------------------------------------------
// Bridge
// ---------------------------------------------------------------------------

const html = $.CreatePanel('HTML', root, 'DLBridge')
html.style.width = '2px'
html.style.height = '2px'
html.style.opacity = '0'
html.hittest = false
$.RegisterEventHandler('HTMLStartRequest', html, () => false)
$.RegisterEventHandler('HTMLTitle', html, (_, title) => onTitle(String(title || '')))

function openBridge() {
  lastTitleAt = Date.now()
  html.SetURL(CONFIG.bridgeUrl)
}

function onTitle(title) {
  if (title.indexOf('dll:') !== 0) return
  lastTitleAt = Date.now()
  if (title.indexOf('dll:off:') === 0) {
    feed = null
    return
  }
  let f
  try {
    f = JSON.parse(title.slice(4))
  } catch (e) {
    return
  }
  if (!S || f.sr !== S.__rev) {
    S = f.S
    S.__rev = f.sr
    colors = f.C && f.C.length ? f.C : colors
    retireAll(true)
    key = ''
  }
  feed = f
  feedAt = Date.now()
}

// ---------------------------------------------------------------------------
// Lines
// ---------------------------------------------------------------------------

const rand = (lo, hi) => lo + Math.random() * (hi - lo)
const spd = () => 100 / S.speed
const safe = (s) => (s.charAt(0) === '#' ? '​' + s : s) // '#' starts a localization token

function size() {
  const sx = root.actualuiscale_x || 1
  const sy = root.actualuiscale_y || 1
  return [root.actuallayoutwidth / sx || 1920, root.actuallayoutheight / sy || 1080]
}

function songNow(now) {
  return feed.pm + (feed.p ? now - feedAt : 0)
}

function tick() {
  $.Schedule(0.05, tick)
  const now = Date.now()
  if (now - lastTitleAt > 10000) openBridge() // no word from the bridge: reload it
  if (!S) return
  const live = feed && feed.st === 'ok' && feed.p
  if (!live) {
    if (key !== '') retireAll(false)
    key = ''
  } else {
    const k = feed.ti + '\n' + feed.i
    if (k !== key) {
      key = k
      if (!feed.l || !feed.l.trim()) retireAll(false)
      else spawn(now)
    }
  }
  const staying = lines.filter((l) => !l.leaving)
  staying.slice(0, Math.max(0, staying.length - S.lines)).forEach((l) => retire(l, false))
  staying.forEach((l) => {
    if (l.ready && now > l.lastAt + S.stay * 1000) retire(l, false)
  })
  lines = lines.filter((l) => !l.gone)
  drawPill(now)
}

function shadowFor(colored, color, px) {
  // Panorama draws one text shadow: colored words glow, white words get the solid ink shadow.
  if (colored && S.glow > 0) return '0px 0px ' + Math.round(px * 0.25 * (S.glow / 100) + 2) + 'px ' + (1 + S.glow / 40).toFixed(1) + ' ' + color + 'ff'
  if (S.shadow) return Math.round(px * 0.07) + 'px ' + Math.round(px * 0.07) + 'px 0px 8 ' + INK
  return 'none'
}

function spawn(now) {
  const n = count++
  const parts = feed.l.split(/\s+/).filter((p) => p)
  const lineColor = colors[n % colors.length]
  const base = 30 * (S.size / 100)
  const panel = $.CreatePanel('Panel', stage, '')
  panel.hittest = false
  panel.style.width = '100%'
  panel.style.height = '100%'
  const enter = S.enter
  const words = parts.map((text, k) => {
    const last = k === parts.length - 1
    const colored = S.accent === 'all' || (S.accent === 'last' && last) || (S.accent === 'random' && (last || Math.random() < 0.3))
    const color = colored ? (S.accent === 'all' ? colors[(n + k) % colors.length] : lineColor) : '#ffffff'
    const px = colored ? base * (S.accent_size / 100) : base
    const slot = $.CreatePanel('Panel', panel, '')
    slot.AddClass('dlSlot')
    slot.hittest = false
    const idle = $.CreatePanel('Panel', slot, '')
    idle.AddClass('dlIdle')
    idle.hittest = false
    const label = $.CreatePanel('Label', idle, '')
    label.AddClass('dlWord')
    label.AddClass('dlIn_' + enter)
    label.hittest = false
    label.text = safe(text)
    label.style.fontSize = Math.round(px) + 'px'
    label.style.color = color + 'ff'
    label.style.textShadow = shadowFor(colored, color, px)
    if (S.case === 'upper') label.style.textTransform = 'uppercase'
    if (S.case === 'lower') label.style.textTransform = 'lowercase'
    label.style.transitionDuration = (0.26 * spd()).toFixed(2) + 's'
    return { text, k, slot, idle, label, px, at: 0, shown: false }
  })
  const line = { n, panel, words, leaving: false, gone: false, ready: false, color: lineColor, lastAt: now, cx: 0, cy: 0 }
  lines.push(line)
  // Words need one layout pass before they can be measured and placed.
  $.Schedule(0.03, () => layout(line, now))
}

function layout(line, born) {
  if (line.leaving) return
  const [W, H] = size()
  const base = 30 * (S.size / 100)
  const widths = line.words.map((w) => (w.label.actuallayoutwidth / (w.label.actualuiscale_x || 1)) || w.text.length * w.px * 0.55)
  const heights = line.words.map((w) => (w.label.actuallayoutheight / (w.label.actualuiscale_y || 1)) || w.px * 1.2)
  const gap = 0.3 * base
  const length = widths.reduce((s, w) => s + w, 0) + gap * (widths.length - 1)
  const bendDeg = line.n % 2 === 1 ? 50 * (S.curve / 50) : 0
  const bend = (line.n >> 1) % 2 ? 1 : -1
  const radius = bendDeg > 0 ? length / ((bendDeg * Math.PI) / 180) : 0
  const slope = (Math.random() < 0.5 ? -1 : 1) * rand(8, 25) * (S.tilt / 50)
  const sr = (slope * Math.PI) / 180
  const half = length / 2
  const reach = half * Math.abs(Math.sin(sr)) + (radius ? radius * (1 - Math.cos(half / radius)) : 0) + base
  const [cx, cy] = place(W, H, half, reach, base)
  line.cx = cx
  line.cy = cy
  let along = -half
  line.words.forEach((w, k) => {
    const mid = along + widths[k] / 2
    along += widths[k] + gap
    let x = mid
    let y = 0
    let angle = 0
    if (radius) {
      const th = mid / radius
      x = radius * Math.sin(th)
      y = -bend * radius * (1 - Math.cos(th))
      angle = (-bend * th * 180) / Math.PI
    }
    // Slope turns the whole line: rotate the word's spot and add to its lean.
    const rx = x * Math.cos(sr) + y * Math.sin(sr)
    const ry = -x * Math.sin(sr) + y * Math.cos(sr)
    w.slot.style.position = Math.round(cx + rx - widths[k] / 2) + 'px ' + Math.round(cy + ry - heights[k] / 2) + 'px 0px'
    w.slot.style.transform = 'rotateZ( ' + (angle - slope).toFixed(1) + 'deg )'
  })

  // When each word shows.
  const now = Date.now()
  const total = line.words.reduce((s, w) => s + w.text.length, 0) || 1
  const span = Math.max(600, (feed.nm - feed.lm) * 0.85)
  const song = songNow(now)
  let letters = 0
  line.words.forEach((w, k) => {
    let delay = k * 70 * spd()
    if (S.reveal === 'line') delay = 0
    else if (S.reveal === 'sung') delay = Math.max(0, feed.lm + (letters / total) * span - song)
    else if (S.reveal === 'letter') delay = letters * 35 * spd()
    letters += w.text.length
    w.at = now + delay
    $.Schedule(delay / 1000, () => show(line, w))
  })
  line.lastAt = Math.max.apply(null, line.words.map((w) => w.at))
  line.ready = true
}

// Of 16 tries, the spot clear of the crosshair, on screen, farthest from the last two lines.
function place(W, H, half, reach, base) {
  const recent = lines.filter((l) => !l.leaving && l.ready).slice(-2)
  const hx = W / 2 + CONFIG.heroX * (H / 1080)
  const hy = H * CONFIG.heroY
  const bands = {
    scatter: () => [rand(Math.min(W / 2, 0.06 * W + half), Math.max(W / 2, 0.94 * W - half)), rand(0.12 * H, 0.84 * H)],
    hero: () => [hx + rand(-0.17, 0.17) * W, hy + rand(-0.28, 0.11) * H],
    top: () => [W / 2 + rand(-0.12, 0.12) * W, rand(0.1, 0.3) * H],
    center: () => [W / 2 + rand(-0.1, 0.1) * W, rand(0.26, 0.38) * H],
    bottom: () => [W / 2 + rand(-0.06, 0.06) * W, rand(0.66, 0.84) * H],
  }
  const band = bands[S.place] || bands.scatter
  const clear = S.clear_center && (S.place === 'scatter' || S.place === 'hero')
  let best = [W / 2, H / 3]
  let bestScore = -Infinity
  for (let i = 0; i < 16; i++) {
    const [x, y] = band()
    let score = recent.length ? Math.min.apply(null, recent.map((l) => Math.sqrt((l.cx - x) ** 2 + ((l.cy - y) * 2.5) ** 2))) : 0
    if (clear && Math.abs(x - W / 2) < half + W * 0.12 && Math.abs(y - H / 2) < reach + H * 0.08) score -= 1e6
    if (y - reach < 0.03 * H || y + reach > 0.97 * H) score -= 1e5
    if (score > bestScore) {
      bestScore = score
      best = [x, y]
    }
  }
  return best
}

function show(line, w) {
  if (line.leaving || w.shown) return
  w.shown = true
  w.label.RemoveClass('dlIn_' + S.enter)
  w.label.AddClass('dlShown')
  if (S.idle !== 'none') {
    w.idle.style.animationDelay = (w.k * 0.12 * spd()).toFixed(2) + 's'
    w.idle.AddClass('dlIdle_' + S.idle)
  }
}

function retire(line, fast) {
  if (line.leaving) return
  line.leaving = true
  const exit = fast ? 'fade' : S.exit
  const step = S.leave === 'word' && !fast ? 0.09 * spd() : 0
  let last = 0
  line.words.forEach((w, k) => {
    const delay = k * step
    last = Math.max(last, delay)
    $.Schedule(delay, () => {
      w.label.AddClass('dlOut')
      w.label.AddClass('dlOut_' + exit)
      if (exit === 'scatter') {
        w.label.style.transform = 'translate3d( ' + Math.round(rand(-120, 120)) + 'px, ' + Math.round(rand(-90, 90)) + 'px, 0px ) rotateZ( ' + Math.round(rand(-120, 120)) + 'deg )'
      }
    })
  })
  $.Schedule(last + 0.7 * spd(), () => {
    line.panel.DeleteAsync(0)
    line.gone = true
  })
}

function retireAll(fast) {
  lines.forEach((l) => retire(l, fast))
}

// ---------------------------------------------------------------------------
// Now-playing bar
// ---------------------------------------------------------------------------

let pillKey = ''
function drawPill(now) {
  const show = S && S.pill && feed && feed.ti && feed.p
  pill.SetHasClass('dlHidden', !show)
  if (!show) return
  const words = (feed.l || '').split(/\s+/).filter((w) => w)
  const ms = songNow(now)
  const span = Math.max(1, (feed.nm - feed.lm) * 0.85)
  const total = words.reduce((s, w) => s + w.length, 0)
  const done = ((ms - feed.lm) / span) * total
  let sung = words.length - 1
  for (let k = 0, letters = 0; k < words.length; k++) {
    letters += words[k].length
    if (done < letters) {
      sung = k
      break
    }
  }
  const sec = Math.max(0, Math.floor(ms / 1000))
  const accent = lines.length ? lines[lines.length - 1].color : colors[0]
  const pk = feed.ti + '|' + feed.i + '|' + sung + '|' + sec + '|' + accent
  if (pk === pillKey) return
  pillKey = pk
  pill.RemoveAndDeleteChildren()
  const label = (text, cls) => {
    const l = $.CreatePanel('Label', pill, '')
    l.AddClass('dlPillText')
    if (cls) l.AddClass(cls)
    l.text = safe(text)
    return l
  }
  label(Math.floor(sec / 60) + ':' + String(sec % 60).padStart(2, '0'), 'dlPillTime')
  const dot = $.CreatePanel('Panel', pill, '')
  dot.AddClass('dlPillDot')
  dot.style.backgroundColor = accent + 'ff'
  ;(words.length ? words : ['♪']).forEach((w, k) => {
    const l = label(w, '')
    if (k === sung) {
      l.style.backgroundColor = accent + 'ff'
      l.style.color = '#14062Bff'
    }
  })
  if (feed.n) label(feed.n, 'dlPillNext')
}

openBridge()
tick()
