/**
 * node scripts/bake_blossom_v3.mjs <private-winter-art-directory>
 * Run bake_blossom.mjs first if motion-v2/blossom is absent. Use only the
 * private art workspace, never the installed skin, as the source of masters.
 */
import { createHash } from 'node:crypto'
import fs from 'node:fs/promises'
import { createRequire } from 'node:module'
import path from 'node:path'
import { makeSettle } from './bake_blossom.mjs'
import { makeCheer } from './blossom_cheer.mjs'
import { makeTyping } from './blossom_typing.mjs'

const root = path.resolve(process.argv[2])
const sharp = createRequire(path.join(root, 'package.json'))('sharp')
const base = path.join(root, 'motion-v2', 'blossom')
const output = path.join(root, 'motion-v3', 'blossom')
await fs.mkdir(output, {recursive:true})
const tags = ['idle', 'typing', 'mouse', 'slam', 'offwork', 'offwork_sleep']
const meta = JSON.parse(await fs.readFile(path.join(base, 'meta.json'), 'utf8'))
const geometry = await fs.readFile(path.join(base, 'surface.bin'))
const header = Buffer.from(geometry.subarray(0, 18))
const gridSize = 111 * 111, side = 440
if (header.toString('ascii',0,4) !== 'GS01' || header.readUInt16LE(4) !== 111)
  throw Error('Unexpected base mesh')

// Store the return journey by reference so that playback and wake-up can
// reuse the identical decoded colour and depth samples.
async function encode(tag, {frames, grids, fps}) {
  if (!frames.length || frames.length !== grids.length ||
      grids.some(g => g.length !== gridSize) || frames.some(f => f.length !== side*side*4))
    throw Error('Invalid samples for '+tag)
  const ids = new Map(), pages = []
  const sequence = frames.map(frame => {
    const key = createHash('sha256').update(frame).digest('hex')
    if (!ids.has(key)) ids.set(key, pages.push(frame)-1)
    return ids.get(key)
  })
  if (pages.length < frames.length) meta.sequences[tag] = sequence
  else delete meta.sequences[tag]
  const raw = {width:side, height:side*pages.length, pageHeight:side, channels:4}
  const file = path.join(output,tag+'.webp')
  // Preserve exact stationary pixels between keystrokes.
  await sharp(Buffer.concat(pages),{raw}).webp({
    loop:0, quality:94, lossless:tag==='typing', alphaQuality:100,
    smartSubsample:true, effort:3, delay:pages.map(()=>Math.round(1000/fps))
  }).toFile(file)
  if ((await sharp(file).metadata()).pages !== pages.length) throw Error('Lost frames in '+tag)
  console.log(tag, pages.length, 'textures,', frames.length, 'frames at', fps, 'fps')
  return Buffer.concat(grids)
}

async function night() {
  const cheer = await makeCheer(root)
  const settle = await makeSettle()
  if (cheer.fps !== settle.fps || !cheer.frames.at(-1).equals(settle.frames[0]))
    throw Error('Celebration must finish at the seated pose')
  meta.offwork_fps = cheer.fps
  meta.wake_start = cheer.frames.length - 1
  return encode('offwork', {
    fps:cheer.fps,
    frames:cheer.frames.concat(settle.frames.slice(1)),
    grids:cheer.grids.concat(settle.grids.slice(1))
  })
}

const chunks = [header]
let offset = header.length
for (const [id, tag] of tags.entries()) {
  const pos = 6+2*id, end = offset + geometry.readUInt16LE(pos)*gridSize
  let grids = geometry.subarray(offset, end)
  if (tag === 'typing') {
    const typing = await makeTyping(root)
    meta.fps = typing.fps
    meta.typing_loop_start = typing.loopStart
    meta.typing_cyclic = typing.cyclic
    grids = await encode(tag, typing)
  } else if (tag === 'offwork') {
    grids = await night()
  } else {
    await fs.copyFile(path.join(base,tag+'.webp'),path.join(output,tag+'.webp'))
  }
  header.writeUInt16LE(grids.length/gridSize, pos)
  chunks.push(grids)
  offset = end
}
if (offset !== geometry.length) throw Error('Incomplete base mesh')
meta.mouse_fps = 60
meta.mouse_tracking = true
await fs.copyFile(path.join(base, 'poster.webp'),path.join(output, 'poster.webp'))
await fs.writeFile(path.join(output,'surface.bin'), Buffer.concat(chunks))
await fs.writeFile(path.join(output,'meta.json'), JSON.stringify(meta,null,2)+'\n')
