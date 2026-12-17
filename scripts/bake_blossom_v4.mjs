// node scripts/bake_blossom_v4.mjs <private art directory containing sharp>
// Read only the two shipped skins. No synthesis, optical flow or frame retiming.
import { strict as assert } from 'node:assert'
import { createHash } from 'node:crypto'
import { copyFile, mkdir, readFile, writeFile } from 'node:fs/promises'
import { createRequire } from 'node:module'
import { join, resolve } from 'node:path'

const root = resolve(process.argv[2])
const sharp = createRequire(join(root, 'package.json'))('sharp')
const out = join(root, 'motion-v4', 'blossom')
const tags = ['idle', 'typing', 'mouse', 'slam', 'offwork', 'offwork_sleep']
const side = 440, grid = 111, bytes = side * side * 4
const hash = buffer => createHash('sha256').update(buffer).digest('hex')

async function load(dir, expected) {
  const meta = JSON.parse(await readFile(join(dir, 'meta.json'), 'utf8'))
  const data = await readFile(join(dir, 'surface.bin'))
  assert.equal(data.toString('ascii', 0, 4), 'GS01')
  assert.equal(data.readUInt16LE(4), grid)
  const counts = tags.map((_, i) => data.readUInt16LE(6 + 2 * i))
  assert.deepEqual(counts, expected)
  const meshes = {}
  let offset = 18
  for (const [i, tag] of tags.entries()) {
    const end = offset + counts[i] * grid * grid
    meshes[tag] = data.subarray(offset, end)
    offset = end
  }
  assert.equal(offset, data.length)
  return { dir, meta, meshes }
}

const base = await load(join(root, 'blossom'), [39, 12, 25, 26, 85, 1])
const tracking = await load(join(root, 'motion-v3', 'blossom'), [87, 64, 31, 41, 411, 18])
const meta = structuredClone(base.meta)
assert.equal(meta.offwork_fps, 18)
assert.equal(meta.sequences.offwork.length, 85)
assert.equal(meta.sequences.offwork[41], 25)
meta.wake_start = 41
meta.wake_fps = meta.offwork_fps
meta.classic_keys = true
for (const key of ['blink_start', 'idle_fps', 'mouse_loop_start', 'mouse_fps', 'mouse_tracking']) {
  meta[key] = tracking.meta[key]
}
await mkdir(out, { recursive: true })
const header = Buffer.alloc(18)
header.write('GS01')
header.writeUInt16LE(grid, 4)
const blocks = [header]
for (const [i, tag] of tags.entries()) {
  const src = ['idle', 'mouse'].includes(tag) ? tracking : base
  const mesh = src.meshes[tag]
  blocks.push(mesh)
  header.writeUInt16LE(mesh.length / (grid * grid), 6 + i * 2)
  meta.sequences[tag] = src.meta.sequences[tag]
  if (!tag.startsWith('offwork')) {
    await copyFile(join(src.dir, tag + '.webp'), join(out, tag + '.webp'))
  }
}
await copyFile(join(base.dir, 'poster.webp'), join(out, 'poster.webp'))

// Desk registration for the original 64 stored pages. The front edge of
// the keyboard drifts 5 pixels and the stationary mouse drifts 9 pixels.
// Never substitute the resting fingers for empty keys. For the raised
// hands, use the unobstructed keys from the original fists-up pose.
const raw = await sharp(join(base.dir, 'offwork.webp'), { animated: true }).ensureAlpha().raw().toBuffer()
assert.equal(raw.length, 64 * bytes)
const page = i => raw.subarray(i * bytes, (i + 1) * bytes)
const rest = page(0), keys = page(6)
assert(rest.equals(page(25)))
const ramp = t => Math.max(0, Math.min(1, t))
function registerDesk(frame, i) {
  if (i === 0 || i === 25) return frame
  const result = Buffer.from(frame)
  for (let y = 371; y < side; y++) {
    for (let x = 0; x < side; x++) {
      const p = 4 * (y * side + x)
      // Follow the lower outline of the sleeve where it meets the mouse.
      if (x >= 348) {
        const wrist = i === 1 || i === 24 || i === 26
        const cut = wrist ? 385 - .39 * (x - 348) : 383 - .61 * (x - 348)
        if (y >= Math.max(371, 386 - .36 * (x - 348))) {
          result.writeUInt32LE(rest.readUInt32LE(p), p)
        } else if (y > cut) {
          // Clear the old rim without importing the sleeve from the idle pose.
          result[p + 3] = Math.round(frame[p + 3] * ramp(cut + 1 - y))
        }
        continue
      }
      const edge = ramp((y - 402) / 5)
      const raised = i >= 2 && i <= 23 && x < 348
      const key = raised ? ramp((y - 380) / 5) : 0
      if (edge === 1) {
        result.writeUInt32LE(rest.readUInt32LE(p), p)
      } else if (key || edge) {
        for (let c = p; c < p + 4; c++) {
          const front = frame[c] + key * (keys[c] - frame[c])
          result[c] = Math.round(front + edge * (rest[c] - front))
        }
      }
    }
  }
  return result
}

// Preserve holds as indices, even when the same pose occurs on the way back.
const pages = [], lookup = new Map()
const indices = Array.from({ length: 64 }, (_, i) => {
  const pixels = registerDesk(page(i), i)
  const id = hash(pixels)
  if (!lookup.has(id)) {
    lookup.set(id, pages.length)
    pages.push(pixels)
  }
  return lookup.get(id)
})
meta.sequences.offwork = meta.sequences.offwork.map(i => indices[i])
async function encode(tag, frames) {
  const dest = join(out, tag + '.webp')
  const raw = { width: side, height: side * frames.length, channels: 4, pageHeight: side }
  await sharp(Buffer.concat(frames), { raw })
    .webp({ lossless: true, effort: 3, delay: frames.map(() => Math.round(1000 / meta.offwork_fps)) })
    .toFile(dest)
  const info = await sharp(dest).metadata()
  assert.equal(info.pages || 1, frames.length)
  console.log(tag, frames.length, 'stored pages')
}
await encode('offwork', pages)
// No second lossy encode of the sleeping face at the clip boundary.
await encode('offwork_sleep', [pages[meta.sequences.offwork.at(-1)]])
await writeFile(join(out, 'surface.bin'), Buffer.concat(blocks))
await writeFile(join(out, 'meta.json'), JSON.stringify(meta, null, 2) + '\n')
