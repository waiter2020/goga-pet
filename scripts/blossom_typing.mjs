/**
 * Bake the winter typing gesture. A single downward glance precedes a
 * looping, articulated hand pass on the idle portrait and a fixed desk.
 * Inputs are the private art masters, not the installed WebP frames.
 */
import {execFileSync} from 'node:child_process'
import fs from 'node:fs/promises'
import {createRequire} from 'node:module'
import path from 'node:path'

const S = 440, G = 111, ENTER = 16, PERIOD = 48
const raw = {width: S, height: S, channels: 4}
const byte = x => Math.min(255, Math.max(0, Math.round(x)))
const mix = (a, b, f) => a + (b - a) * f
function smooth(a, b, x) {
  const t = Math.min(1, Math.max(0, (x - a) / (b - a)))
  return t * t * (3 - 2 * t)
}

// Trace the contact edge in d0. Everything below it belongs to the desk.
// d3 reveals the keys on the left, m0 the keys on the right. Neither of
// those alternate poses contributes a moving pixel to the foreground.
const edge = `M0 0H440V383H315
  L305 383 Q298 384 293 388 L288 394 Q283 398 277 394 L279 388
  L270 397 Q264 400 258 396 L260 390 L252 397 Q248 401 240 396
  Q232 397 233 391 L234 382 L231 379 H183
  L181 393 Q181 398 170 395 L167 387 L167 397 Q166 402 156 399
  L151 389 L152 396 Q151 403 142 399 L135 390 Q136 399 126 395
  L116 382 L111 379 L106 378 L105 384 L84 384 H0 Z`

async function handLayers(sharp, base, left, right) {
  const svg = Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" width="440" height="440">
    <path d="${edge}" fill="white"/></svg>`)
  const alpha = await sharp(svg).extractChannel(3).raw().toBuffer()
  const shadow = await sharp(alpha, {raw: {...raw, channels: 1}})
    .blur(3.2).greyscale().raw().toBuffer()
  const desk = Buffer.from(base)
  for (let y = 370; y <= 405; y++) for (let x = 99; x <= 315; x++) {
    const i = y * S + x, j = 4 * i
    const plate = x < 210 ? left : right
    const f = smooth(99, 107, x) * smooth(309, 299, x) *
      (x < 210 ? smooth(188, 178, x) : smooth(227, 236, x)) *
      smooth(406, 399, y) * (plate[j + 3] / 255)
    for (let c = 0; c < 3; c++) desk[j+c] = byte(mix(base[j+c], plate[j+c], f))
  }
  return {base, alpha, shadow, desk}
}

// Alternating beats. Contact is brief and the return takes longer than
// the press. Successive strokes transfer weight between adjacent fingers.
function pose(frame, right) {
  const phase = (frame + PERIOD - (right ? 12 : 0)) % PERIOD
  const arc = phase * 2 * Math.PI / PERIOD
  const tap = (at, offset = 0) => {
    const t = (phase - at - offset + 1.5 * PERIOD) % PERIOD - PERIOD / 2
    return smooth(-7.5, -0.6, t) * smooth(10, 0.8, t)
  }
  const wrist = 3.7 - 3.5 * (tap(5, -1) + tap(28, -1))
  const spread = (right ? -1 : 1) * (2.5 * Math.cos(arc) + 0.5 * Math.sin(2 * arc))
  const tips = [0, 1, 2, 3].map(i => {
    const a = tap(5, (i - 1) * 1.05), b = tap(28, (2 - i) * 1.2)
    return [6.5, 9, 10, 8][i] *
      (1 - a * [0.5, 0.85, 1, 0.68][i] - b * [0.65, 1, 0.65, 0.38][i])
  })
  if (right) tips.reverse()
  return {wrist, spread, tips}
}

function fingertip(tips, u) {
  const f = Math.min(3, Math.max(0, u)), j = Math.min(2, Math.floor(f))
  return mix(tips[j], tips[j + 1], smooth(j, j + 1, f))
}

function drawHands(dst, layers, frame, gain) {
  if (gain === 0) return
  const {base, alpha, shadow, desk} = layers
  for (const right of [false, true]) {
    const {wrist, spread, tips} = pose(frame, right)
    const x0 = right ? 219 : 62, x1 = right ? 358 : 197
    for (let y = 294; y < 406; y++) for (let x = x0; x < x1; x++) {
      // Wrist motion tapers to zero at the sleeve's contact with the
      // rear edge of the keyboard. Keep the central apron still, too.
      const cuff = smooth(344, 381, y)
      const weight = right
        ? smooth(224, 237, x) * mix(smooth(358, 303, x), smooth(309, 286, x), cuff)
        : smooth(194, 179, x) * mix(smooth(62, 117, x), smooth(105, 127, x), cuff)
      const strength = gain * smooth(294, 347, y) * weight
      if (!strength) continue
      const u = x - spread * strength
      // The distal joints follow each key independently. Invert the
      // knuckle-to-tip motion so every pixel is sampled once from d0.
      let v = y + wrist * strength
      for (let n = 0; n < 4; n++) {
        const finger = right ? (u - 235 - 0.5 * (395 - v)) / 15
                             : (u - 130 + 0.43 * (395 - v)) / 15
        v = y + strength * mix(wrist, fingertip(tips, finger), smooth(358, 392, v))
      }
      const ix = Math.floor(u), iy = Math.floor(v)
      const p = iy * S + ix, q = y * S + x
      const fx = u - ix, fy = v - iy
      const a = (1-fx)*(1-fy), b = fx*(1-fy), c = (1-fx)*fy, d = fx*fy
      const cover = (a*alpha[p] + b*alpha[p+1] + c*alpha[p+S] + d*alpha[p+S+1]) / 255
      const shade = (a*shadow[p] + b*shadow[p+1] + c*shadow[p+S] + d*shadow[p+S+1]) / 255
      const contact = (1 - 0.42 * shade * weight) * (1 - cover)
      for (let channel = 0; channel < 3; channel++) {
        const k = p*4 + channel, j = q*4 + channel
        const color = (a*base[k]*alpha[p] + b*base[k+4]*alpha[p+1] +
          c*base[k+4*S]*alpha[p+S] + d*base[k+4*S+4]*alpha[p+S+1]) / 255
        dst[j] = byte(mix(base[j], color + desk[j] * contact, gain))
      }
    }
  }
}

// Only the head ever needs optical flow. Bake every intermediate sample
// directly, without rounding to indices in a shorter, nonuniform clip.
async function headPlates(root, sharp, idle, down) {
  const scratch = path.join(root, 'motion-v3', 'typing')
  const engine = path.join(root, 'vfi', 'rife-ncnn-vulkan-20221029-windows')
  const input = path.join(scratch, 'input'), output = path.join(scratch, 'output')
  await fs.mkdir(input, {recursive:true})
  await fs.mkdir(output, {recursive:true})
  const png = i => String(i).padStart(5, '0') + '.png'
  for (const [i, pose] of [idle, down].entries()) {
    await sharp(pose, {raw}).flatten({background:'#18d461'}).png().toFile(path.join(input, png(i)))
  }
  execFileSync(path.join(engine, 'rife-ncnn-vulkan.exe'), [
    '-i', input, '-o', output, '-m', 'rife-v4.6', '-n', String(2 * ENTER),
    '-g', '0', '-j', '2:1:2', '-f', '%05d.png'
  ], {cwd:engine, windowsHide:true, stdio:['ignore','ignore','pipe']})
  return i => sharp(path.join(output, png(i+1))).removeAlpha().raw().toBuffer()
}

function headWeight(x, y) {
  return smooth(263, 238, y) * (1 - smooth(199, 206, y) * smooth(42, 59, Math.abs(x-220)))
}

function drawHead(dst, plate) {
  for (let y = 0; y < 263; y++) for (let x = 108; x < 327; x++) {
    const p = y*S + x, i = 3*p, j = 4*p
    const w = headWeight(x, y)
    if (!w) continue
    const r = plate[i], g = plate[i+1], b = plate[i+2]
    const m = Math.max(0, (g - .62*r - .38*b - 2) / 158.26)
    if (m > .955) {
      dst[j+3] = byte(dst[j+3] * (1-w))
      continue
    }
    dst[j]   = byte(mix(dst[j],   (r - 24*m) / (1-m), w))
    dst[j+1] = byte(mix(dst[j+1], (g - 212*m) / (1-m), w))
    dst[j+2] = byte(mix(dst[j+2], (b - 97*m) / (1-m), w))
    dst[j+3] = byte(mix(dst[j+3], 255*(1-m), w))
  }
}

export async function makeTyping(root) {
  const sharp = createRequire(path.join(root, 'package.json'))('sharp')
  const still = name => sharp(path.join(root, 'stills', name + '.png')).ensureAlpha().raw().toBuffer()
  const [idle, down, left, right] = await Promise.all(['d0','d4','d3','m0'].map(still))
  if ([idle, down, left, right].some(buf => buf.length !== S*S*4))
    throw Error('Expected four 440px RGBA typing masters')
  const layers = await handLayers(sharp, idle, left, right)
  const plate = await headPlates(root, sharp, idle, down)
  // The legacy GS01 stores the idle and lowered d4 depth keys at
  // indices 0 and 16 in its second sequence. Keep the desk at d0.
  const surface = await fs.readFile(path.join(root, 'motion-v2', 'blossom', 'surface.bin'))
  const start = 18 + surface.readUInt16LE(6) * G * G
  if (surface.toString('ascii', 0, 4) !== 'GS01' || surface.readUInt16LE(4) !== G ||
      surface.readUInt16LE(8) !== 25 || start + 25*G*G > surface.length)
    throw Error('Expected the motion-v2 GS01 typing depth keys')
  const gridAt = n => surface.subarray(start + n*G*G, start + (n+1)*G*G)
  const d0 = gridAt(0), d4 = gridAt(16)
  const frames = [], grids = []
  const resting = Buffer.from(idle)
  for (let y = 0; y < 263; y++) for (let x = 108; x < 327; x++) {
    const j = (y*S+x)*4, w = headWeight(x, y)
    for (let c = 0; c < 4; c++) resting[j+c] = byte(mix(idle[j+c], down[j+c], w))
  }
  for (let i = 0; i < ENTER + PERIOD; i++) {
    const frame = Buffer.from(i < ENTER ? idle : resting)
    if (i && i < ENTER) drawHead(frame, await plate(i))
    drawHands(frame, layers, i - ENTER, smooth(0, ENTER, i))
    const grid = Buffer.from(d0)
    for (let p = 0; p < G*G; p++) {
      const w = headWeight(4*(p%G), 4*Math.floor(p/G))
      grid[p] = byte(mix(d0[p], d4[p], Math.min(1,i/ENTER)*w))
    }
    frames.push(frame)
    grids.push(grid)
  }
  return {frames, grids, loopStart: ENTER, fps:60, cyclic:true}
}
