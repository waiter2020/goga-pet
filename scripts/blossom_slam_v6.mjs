// Every Enter press starts and ends in the shared rest pose. Keep that
// pose intact and register the intervening photographs against its desk.
import { strict as assert } from 'node:assert'
import { join, resolve } from 'node:path'

const side = 440, bytes = side * side * 4
const offset = (x, y) => (x + y * side) * 4
const mix = (a, b, t) => Math.round(a + (b - a) * t)
function ease(t) {
  t = Math.min(1, Math.max(0, t))
  return t * t * (3 - 2 * t)
}

// Vertical offsets from the first pink key, in stored WebP page order.
// The four-frame hold at impact is expanded by the existing metadata.
const shifts = [0,1,7,8,8,8,8,7,5,4,4,4,3,8,7,4,3,4,7,8,7,1,0]

// In page 8 neither hand occludes any key. Its back row is five texels
// higher than at rest. Preserve the idle outer keys, front rim and mouse.
function makePlate(rest, clear) {
  const plate = Buffer.from(rest)
  for (let y = 383; y < 410; y++) for (let x = 68; x < 348; x++) {
    const p = offset(x, y)
    const v = y - 5 * (409 - y) / 26, q = offset(x, Math.floor(v))
    const fingers = ease((x - 88) / 14) * ease((314 - x) / 11)
    const back = ease((391 - y) / 4) * ease((x - 68) / 6)
    const amount = Math.max(fingers, back) * ease((408 - y) / 7)
    for (let c = 0; c < 4; c++) {
      const key = mix(clear[q + c], clear[q + c + side * 4], v % 1)
      plate[p + c] = mix(rest[p + c], key, amount)
    }
  }
  return plate
}

// Only these poses overlap the keys. Constrain skin tones to each hand's
// precise reach to avoid selecting the coloured keys and the bib.
function handMask(frame, i) {
  const impact = i === 13 || i === 14
  const resting = i === 1 || i === 21
  if (!resting && (i < 12 || i > 17)) return null
  const ranges = impact ? [[94,193],[223,311]] : resting ? [[100,187],[231,308]] : [[83,184],[235,334]]
  const bottom = impact ? 410 : resting ? 401 : 393
  const mask = new Float32Array(side * side)
  for (const [left, right] of ranges) for (let y = 373; y < bottom; y++) for (let x = left; x < right; x++) {
    const p = offset(x, y), r = frame[p], g = frame[p+1], b = frame[p+2]
    const warmth = ease((r - g - 12) / 15) * ease((r - b - 17) / 18)
    const modifier = y > 393 ? ease((309 - x) / 7) : 1
    mask[p/4] = warmth * ease((r - 68) / 32) * modifier
  }
  return mask
}

function stabilize(frame, plate, i) {
  const base = Buffer.from(frame)
  const hands = handMask(base, i)
  for (let y = 360; y < side; y++) for (let x = 0; x < side; x++) {
    const p = offset(x, y)
    // The gap between the mouse rim and the moving cuff runs diagonally.
    if (y >= 410 || (x >= 348 && y >= Math.max(372, 390 - .51 * (x - 348)))) {
      frame.writeUInt32LE(plate.readUInt32LE(p), p)
      continue
    }
    if (x >= 348 && y >= 383) {
      frame.writeUInt32LE(0, p)
      continue
    }
    const k = p/4, alpha = hands ? hands[k] : 0
    const nearWrist = hands ? ease((x - 61) / 25) * ease((341 - x) / 14)
      * Math.max(ease((202 - x) / 14), ease((x - 211) / 12)) : 0
    const v = y - shifts[i] * ease((y - 360) / 22) * (1 - nearWrist)
    const q = offset(x, Math.floor(v))
    if (y < 383) {
      // Extend the exposed cloth to the back row, without stretching fingers.
      const keep = Math.max(ease((x - 332) / 14), alpha)
      for (let c = 0; c < 4; c++) {
        const cloth = mix(base[q+c], base[q+c+4*side], v % 1)
        frame[p+c] = mix(cloth, base[p+c], keep)
      }
      if (x >= 334 && y >= 364) {
        const slope = 385 - .46 * (x - 337)
        frame[p+3] = Math.round(frame[p+3] * ease((slope - y) / 2))
      }
      continue
    }
    // Fill the small gaps behind the back row before reapplying the hand
    // with its contact shadow. The exposed keycaps stay in desk coordinates.
    const shadow = hands ? (hands[k-side*2] + hands[k-side*3-2] + hands[k-side*3+2]) / 3
      * ease((410 - y) / 2) : 0
    const inside = ease((x - 68) / 6) * ease((338 - x) / 8)
    const behind = inside * ease((387 - y) / 3) * (1 - plate[p+3] / 255) * base[q+3]
    const opacity = plate[p+3] + behind
    for (let c = 0; c < 3; c++) {
      const exposed = mix(plate[p+c], base[q+c], opacity ? behind / opacity : 0)
      frame[p+c] = mix(exposed * (1 - shadow * .22), base[p+c], alpha)
    }
    frame[p+3] = mix(opacity, base[p+3], alpha)
  }
}

export async function stabilizeSlam(sharp, srcDir, destDir) {
  assert.notEqual(resolve(srcDir), resolve(destDir))
  const source = sharp(join(srcDir, 'slam.webp'), { animated: true })
  const { width, pageHeight, pages, delay, loop } = await source.metadata()
  assert.deepEqual([width, pageHeight, pages], [side, side, shifts.length])
  const data = await source.ensureAlpha().raw().toBuffer()
  const page = i => data.subarray(i * bytes, (i+1) * bytes)
  assert(page(0).equals(page(pages - 1)))
  const plate = makePlate(page(0), page(8))
  for (let i = 1; i < pages - 1; i++) stabilize(page(i), plate, i)
  const dest = join(destDir, 'slam.webp')
  const raw = { width, height: pages * pageHeight, channels: 4, pageHeight }
  await sharp(data, { raw }).webp({ lossless: true, effort: 3, delay, loop }).toFile(dest)
  assert.equal((await sharp(dest).metadata()).pages, pages)
}
