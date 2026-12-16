// Shared by the lyrics on screen (stage.js) and the settings panel, so a font looks the same in both.
// Each font: [CSS family, weight, letter spacing, width]. Office fonts (Chiller, Showcard, Stencil) fall back if missing.
const FONTS = {
  bold: ['"Segoe UI Black", "Arial Black", sans-serif', 900, '0', 'normal'],
  wide: ['"Arial Black", "Segoe UI Black", sans-serif', 900, '0.08em', 'normal'],
  impact: ['Impact, Haettenschweiler, sans-serif', 400, '0.02em', 'normal'],
  sport: ['Bahnschrift, "Segoe UI", sans-serif', 700, '0.02em', 'condensed'],
  serif: ['Georgia, "Times New Roman", serif', 700, '0', 'normal'],
  rounded: ['"Arial Rounded MT Bold", "Segoe UI", sans-serif', 700, '0', 'normal'],
  comic: ['"Comic Sans MS", "Segoe Print", cursive', 700, '0', 'normal'],
  mono: ['"Cascadia Code", Consolas, monospace', 700, '0', 'normal'],
  marker: ['"Ink Free", "Segoe Print", cursive', 700, '0', 'normal'],
  script: ['"Segoe Script", "Segoe Print", cursive', 700, '0', 'normal'],
  horror: ['Chiller, "Ink Free", fantasy', 400, '0.04em', 'normal'],
  retro: ['"Showcard Gothic", "Arial Black", sans-serif', 400, '0.03em', 'normal'],
  stencil: ['Stencil, Impact, sans-serif', 400, '0.05em', 'normal'],
}

const rand = (lo, hi) => lo + Math.random() * (hi - lo)
const sign = () => (Math.random() < 0.5 ? -1 : 1)

// Animations: [keyframes, ms, easing]. Times scale with the speed setting.
const ENTER = {
  twist: [[{ opacity: 0, transform: 'translateY(.3em) rotateY(90deg)' }, { opacity: 1, transform: 'none' }], 260, 'cubic-bezier(.2,.8,.2,1)'],
  pop: [[{ opacity: 0, transform: 'scale(0)' }, { opacity: 1, transform: 'scale(1.3)', offset: 0.6 }, { transform: 'scale(.92)', offset: 0.8 }, { opacity: 1, transform: 'none' }], 420, 'ease-out'],
  drop: [[{ opacity: 0, transform: 'translateY(-3em)' }, { opacity: 1, transform: 'translateY(.25em)', offset: 0.55 }, { transform: 'translateY(-.2em)', offset: 0.78 }, { opacity: 1, transform: 'none' }], 560, 'ease-in'],
  rise: [[{ opacity: 0, transform: 'translateY(1.4em)' }, { opacity: 1, transform: 'none' }], 360, 'cubic-bezier(.2,.8,.2,1)'],
  slide: [[{ opacity: 0, transform: 'translateX(-2em) skewX(-20deg)' }, { opacity: 1, transform: 'none' }], 320, 'cubic-bezier(.2,.8,.2,1)'],
  spin: [[{ opacity: 0, transform: 'rotate(-540deg) scale(.1)' }, { opacity: 1, transform: 'none' }], 520, 'cubic-bezier(.2,.8,.2,1)'],
  zoom: [[{ opacity: 0, transform: 'scale(3.2)', filter: 'blur(6px)' }, { opacity: 1, transform: 'scale(.94)', filter: 'blur(0)', offset: 0.7 }, { opacity: 1, transform: 'none', filter: 'blur(0)' }], 360, 'ease-in'],
  glitch: [[{ opacity: 0, transform: 'translate(-.3em,0) skewX(30deg)' }, { opacity: 1, transform: 'translate(.25em,-.1em)', offset: 0.2 }, { opacity: 0.3, transform: 'translate(-.15em,.1em) skewX(-15deg)', offset: 0.4 }, { opacity: 1, transform: 'translate(.1em,0)', offset: 0.6 }, { opacity: 0.6, transform: 'translate(-.05em,0)', offset: 0.8 }, { opacity: 1, transform: 'none' }], 420, 'steps(1, end)'],
  // Oozes down from above, stretched, and settles with a small wobble.
  drip: [[{ opacity: 0, transform: 'translateY(-.7em) scaleY(2.2) scaleX(.7)', filter: 'blur(3px)' }, { opacity: 1, transform: 'translateY(.12em) scaleY(.82) scaleX(1.1)', filter: 'blur(0)', offset: 0.6 }, { transform: 'translateY(-.04em) scaleY(1.06) scaleX(.97)', offset: 0.82 }, { opacity: 1, transform: 'none', filter: 'blur(0)' }], 620, 'cubic-bezier(.3,0,.2,1)'],
}
const EXIT = {
  twist: () => [[{ opacity: 1, transform: 'none' }, { opacity: 0, transform: 'rotateY(90deg)' }], 220, 'ease-in'],
  fade: () => [[{ opacity: 1 }, { opacity: 0 }], 380, 'ease-out'],
  fall: () => [[{ opacity: 1, transform: 'none' }, { opacity: 0, transform: 'translateY(5em) rotate(25deg)' }], 600, 'cubic-bezier(.5,0,.9,.4)'],
  rise: () => [[{ opacity: 1, transform: 'none' }, { opacity: 0, transform: 'translateY(-3em) scale(1.1)' }], 450, 'ease-in'],
  scatter: () => [[{ opacity: 1, transform: 'none' }, { opacity: 0, transform: `translate(${rand(-4, 4)}em, ${rand(-3, 3)}em) rotate(${rand(-120, 120)}deg)` }], 520, 'cubic-bezier(.2,.8,.2,1)'],
  shrink: () => [[{ opacity: 1, transform: 'none' }, { opacity: 0, transform: 'scale(0)' }], 300, 'ease-in'],
  blur: () => [[{ opacity: 1, transform: 'none', filter: 'blur(0)' }, { opacity: 0, transform: 'scale(1.3)', filter: 'blur(10px)' }], 420, 'ease-out'],
}
// Idle loops run on a wrapper, each word a little later than the one before.
const IDLE = {
  float: [[{ transform: 'translateY(-.08em)' }, { transform: 'translateY(.08em)' }], 2600, 'ease-in-out', 'alternate', -350],
  bounce: [[{ transform: 'none' }, { transform: 'translateY(-.4em) scale(.95,1.06)', offset: 0.2 }, { transform: 'scale(1.08,.92)', offset: 0.42 }, { transform: 'none', offset: 0.55 }, { transform: 'none' }], 1100, 'ease-in-out', 'normal', 120],
  wave: [[{ transform: 'translateY(.14em)' }, { transform: 'translateY(-.14em)' }], 700, 'ease-in-out', 'alternate', -180],
  sway: [[{ transform: 'rotate(-6deg)' }, { transform: 'rotate(6deg)' }], 1800, 'ease-in-out', 'alternate', -300],
  pulse: [[{ transform: 'scale(1)' }, { transform: 'scale(1.13)' }], 450, 'ease-in-out', 'alternate', -90],
  jelly: [[{ transform: 'none' }, { transform: 'scale(1.15,.85)', offset: 0.25 }, { transform: 'scale(.9,1.1)', offset: 0.5 }, { transform: 'scale(1.05,.95)', offset: 0.75 }, { transform: 'none' }], 1200, 'ease-in-out', 'normal', 100],
  shake: [[{ transform: 'none' }, { transform: 'translate(.03em,-.03em) rotate(1.5deg)', offset: 0.25 }, { transform: 'translate(-.03em,.02em)', offset: 0.5 }, { transform: 'translate(.02em,.03em) rotate(-1.5deg)', offset: 0.75 }, { transform: 'none' }], 260, 'linear', 'normal', -60],
  // A dying light: mostly on, with a couple of quick dips.
  flicker: [[{ opacity: 1 }, { opacity: 0.25, offset: 0.04 }, { opacity: 1, offset: 0.08 }, { opacity: 1, offset: 0.52 }, { opacity: 0.45, offset: 0.55 }, { opacity: 0.9, offset: 0.58 }, { opacity: 0.3, offset: 0.6 }, { opacity: 1, offset: 0.64 }, { opacity: 1 }], 2600, 'linear', 'normal', -700],
}
