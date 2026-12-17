// Register the left keycaps and front lip in the 12 original typing poses.
// The first pose matches idle, so entering and leaving the clip share a desk.
import { strict as assert } from 'node:assert'

const side = 440
const bytes = side * side * 4

function smooth(t) {
  t = Math.min(1, Math.max(0, t))
  return t * t * (3 - 2 * t)
}

// At rows 357..375 the only silhouette within this span is the sleeve.
// Integrated coverage gives its subpixel position without threshold noise.
function sleeveEdge(frame, y) {
  let coverage = 0
  for (let x = 40; x < 85; x++) coverage += frame[4 * (side * y + x) + 3]
  return 85 - coverage / 255
}

function register(frame, rest) {
  const delta = sleeveEdge(frame, 357) - sleeveEdge(rest, 357)
  for (let y = 358; y < side; y++) {
    const edge = y < 376 ? sleeveEdge(rest, y) + delta * (1 - smooth((y - 357) / 19)) : 0
    // The extended index finger reaches row 407. Leave one pixel for
    // antialiasing before locking the front lip. The mouse starts at x=348.
    const lip = smooth((y - 408) / 4)
    for (let x = 0; x < (lip ? 348 : 116); x++) {
      const wrist = smooth((y - 357 - .22 * Math.max(0, x - 75)) / 19)
      const weight = Math.max(lip, wrist * (1 - smooth((x - 106) / 10)))
      if (!weight) continue
      const i = 4 * (side * y + x)
      if (weight === 1) {
        frame.writeUInt32LE(rest.readUInt32LE(i), i)
        continue
      }
      const a = frame[i + 3], b = rest[i + 3]
      const alpha = a * (1 - weight) + b * weight
      if (!alpha) continue
      const t = b * weight / alpha
      for (let c = i; c < i + 3; c++) frame[c] = Math.round(frame[c] + t * (rest[c] - frame[c]))
      if (y < 376 && x < 80) {
        // Keep a single edge when the moving cuff meets the stationary rim.
        frame[i + 3] = Math.min(Math.max(a, b), Math.round(255 * smooth((x - edge + 1.5) / 2)))
      } else {
        // The raised-hand pose has a narrow transparent slit at the contact.
        const cover = x < 116 && y >= 376 ? b * (1 - smooth((x - 112) / 4)) : 0
        frame[i + 3] = Math.round(Math.max(alpha, cover))
      }
    }
  }
}

export async function stabilizeTyping(sharp, source, dest) {
  const input = sharp(source, { animated: true })
  const { width, pageHeight, pages, delay, loop } = await input.metadata()
  assert.deepEqual([width, pageHeight, pages], [side, side, 12])
  const data = await input.ensureAlpha().raw().toBuffer()
  const rest = data.subarray(0, bytes)
  for (let i = 1; i < pages; i++) register(data.subarray(i * bytes, (i + 1) * bytes), rest)
  const raw = { width, height: pageHeight * pages, channels: 4, pageHeight }
  await sharp(data, { raw }).webp({ lossless: true, effort: 3, delay, loop }).toFile(dest)
  assert.equal((await sharp(dest).metadata()).pages, pages)
}
