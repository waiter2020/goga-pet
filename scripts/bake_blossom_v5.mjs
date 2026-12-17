// node scripts/bake_blossom_v5.mjs <private art root containing the 1.6 skin and sharp>
import { strict as assert } from 'node:assert'
import { createHash } from 'node:crypto'
import { copyFile, mkdir, readFile, writeFile } from 'node:fs/promises'
import { createRequire } from 'node:module'
import { join, resolve } from 'node:path'
import { stabilizeTyping } from './blossom_keys_v5.mjs'
import { liftSegment, earlySegment } from './blossom_lift.mjs'

const root = resolve(process.argv[2])
const sharp = createRequire(join(root, 'package.json'))('sharp')
const src = join(root, 'motion-v4', 'blossom')
const out = join(root, 'motion-v5', 'blossom')
const meta = JSON.parse(await readFile(join(src, 'meta.json'), 'utf8'))
const data = await readFile(join(src, 'surface.bin'))
const counts = Array.from({length: 6}, (_, i) => data.readUInt16LE(6 + i * 2))
const side = 440, grid = 111, bytes = side * side * 4, samples = grid * grid
const start = 18 + counts.slice(0, 4).reduce((a,b) => a+b) * samples
assert.equal(data.toString('ascii', 0, 4), 'GS01')
assert.equal(data.readUInt16LE(4), grid)
assert.deepEqual(counts, [87,12,31,26,85,1])
assert.equal(data.length, start + 86 * samples)
assert.equal(meta.offwork_fps, 18)
assert.equal(meta.wake_start, 41)
assert.equal(meta.sequences.offwork.length, 85)

await mkdir(out, {recursive:true})
for (const file of ['idle.webp','mouse.webp','slam.webp','offwork_sleep.webp','poster.webp']) {
  await copyFile(join(src,file),join(out,file))
}
await stabilizeTyping(sharp,join(src,'typing.webp'),join(out,'typing.webp'))

const raw = await sharp(join(src,'offwork.webp'), {animated:true}).ensureAlpha().raw().toBuffer()
assert.equal(raw.length, 59 * bytes)
const poses = meta.sequences.offwork.map((page, i) => ({
  pixels: raw.subarray(page*bytes, (page+1)*bytes),
  depth: data.subarray(start + i*samples, start + (i+1)*samples)
}))
// Preserve every original timestamp outside the lift and return. In particular,
// the sleep and wake paths have exactly the same elapsed duration as before.
const timeline = Array.from({length: 84*3+1}, (_, i) => poses[Math.round(i/3)])
const keys = [9,11,15,17].map(i => poses[i])
const times = [27,32,38,50]
for (let k=0; k<3; k++) {
  const draw = liftSegment(k, keys[k], keys[k+1], keys[2])
  for (let i=times[k]; i<=times[k+1]; i++) {
    const t=(i-times[k])/(times[k+1]-times[k])
    timeline[i]=draw(k===2 ? t+t*t*(1-t) : t)
  }
}
timeline.fill(timeline[50],50,77)
for (let i=77;i<=99;i++) timeline[i]=timeline[126-i]
// A relaxed hand, a fist and a palm have different outlines. Project each
// wrist independently before crossing the stationary keyboard.
const lower = [poses[0], poses[3], poses[6], timeline[27]]
for (const [a,b,start,end] of [[0,1,0,9],[1,2,9,18],[2,3,18,27],[3,1,99,107]]) {
  const draw=earlySegment(a,b,lower[a],lower[b],poses[3],keys[2],poses[6])
  for(let i=start+1;i<end;i++) {
    const t=(i-start)/(end-start)
    timeline[i]=draw(t*t*(3-2*t))
  }
  timeline[end]=lower[b]
}
for(let i=108;i<116;i++)timeline[i]=timeline[116-i]

// Encode distinct textures only. Depth is indexed by time even during a hold.
const pages = [], ids = new Map()
meta.sequences.offwork = timeline.map(({pixels,depth}) => {
  assert.equal(pixels.length,bytes)
  assert.equal(depth.length,samples)
  const hash=createHash('sha256').update(pixels).digest('hex')
  if (!ids.has(hash)) {
    ids.set(hash,pages.length)
    pages.push(pixels)
  }
  return ids.get(hash)
})
meta.offwork_fps *= 3
meta.wake_fps *= 3
meta.wake_start *= 3
const clip = join(out,'offwork.webp')
await sharp(Buffer.concat(pages), {
  raw: {width:side, height:side*pages.length, pageHeight:side, channels:4}
}).webp({lossless:true, effort:3, loop:0, delay:pages.map(()=>Math.round(1000/meta.offwork_fps))}).toFile(clip)
assert.equal((await sharp(clip).metadata()).pages,pages.length)
data.writeUInt16LE(timeline.length,14)
await writeFile(join(out,'surface.bin'),Buffer.concat([
  data.subarray(0,start), ...timeline.map(p=>p.depth), data.subarray(-samples)
]))
await writeFile(join(out,'meta.json'),JSON.stringify(meta,null,2)+'\n')
console.log('Celebration:',pages.length,'distinct poses,',timeline.length,'samples')
