// node scripts/bake_blossom_v6.mjs <private art root>
// "one" and "wake" are two local Wan first/last-frame takes with the same
// camera. Each has a 480px green backing, with the portrait at (20,24).
// Use the 2x RIFE sequences from those takes, not the old pose montages.
import { strict as assert } from 'node:assert'
import { copyFile, mkdir, readFile, writeFile } from 'node:fs/promises'
import { createRequire } from 'node:module'
import { join, resolve } from 'node:path'
import { alignDesk, lockDesk, videoFrames } from './blossom_take.mjs'
import { stabilizeTyping } from './blossom_keys_v6.mjs'
import { stabilizeSlam } from './blossom_slam_v6.mjs'

const root=resolve(process.argv[2])
const sharp=createRequire(join(root,'package.json'))('sharp')
const src=join(root,'motion-v5','blossom')
const work=join(root,'motion-v6')
const out=join(work,'blossom')
const meta=JSON.parse(await readFile(join(src,'meta.json'),'utf8'))
const data=await readFile(join(src,'surface.bin'))
const samples=111*111
const counts=Array.from({length:6},(_,i)=>data.readUInt16LE(6+2*i))
const offset=18+counts.slice(0,4).reduce((a,b)=>a+b)*samples
assert.equal(data.toString('ascii',0,4),'GS01')
assert.deepEqual(counts,[87,12,31,26,253,1])
assert.equal(data.length,offset+254*samples)
assert.equal(meta.sequences.offwork.length,253)

await mkdir(out,{recursive:true})
for(const file of ['idle.webp','mouse.webp','poster.webp']) {
  await copyFile(join(src,file),join(out,file))
}
await stabilizeTyping(sharp,join(src,'typing.webp'),join(out,'typing.webp'))
await stabilizeSlam(sharp,src,out)
meta.shake_on_slam=false

const source=i=>sharp(join(src,'offwork.webp'),{
  page:meta.sequences.offwork[i],pages:1
}).ensureAlpha().raw().toBuffer()
const [rest,desk,sleep]=await Promise.all([0,50,252].map(source))
alignDesk(desk,rest)
lockDesk(sleep,rest,desk,0)
await sharp(sleep,{raw:{width:440,height:440,channels:4}})
  .webp({lossless:true,effort:3}).toFile(join(out,'offwork_sleep.webp'))
const cheer=await videoFrames(sharp,join(work,'one-smooth'),160,rest,sleep,desk,false)
const wake=await videoFrames(sharp,join(work,'wake-smooth'),80,sleep,rest,desk,true)
// Both clips share the exact sleeping frame. Return to page zero after
// waking without encoding another copy of it. Keep the old elapsed times.
const pages=cheer.concat(wake.slice(1,-1))
meta.forward_wake=true
meta.wake_start=cheer.length-1
meta.offwork_fps=(cheer.length-1)*18/84
meta.wake_fps=(wake.length-1)*18/43
meta.sequences.offwork=[...pages.keys(),0]
const file=join(out,'offwork.webp')
await sharp(Buffer.concat(pages),{raw:{
  width:440,height:440*pages.length,pageHeight:440,channels:4
}}).webp({lossless:true,effort:2,loop:0,
  delay:pages.map((_,i)=>Math.round(1000/(i<meta.wake_start?meta.offwork_fps:meta.wake_fps)))
}).toFile(file)
assert.equal((await sharp(file).metadata()).pages,pages.length)

// Tracking tapers out during the first 4/18 second. The video already
// includes its own head motion; leave the intervening surfaces neutral.
const seated=data.subarray(offset,offset+samples)
const sleeping=data.subarray(-samples)
const flat=Buffer.alloc(samples,128)
const meshes=meta.sequences.offwork.map(i=>
  i<meta.offwork_fps*4/18 ? seated : i===meta.wake_start ? sleeping : flat)
data.writeUInt16LE(meshes.length,14)
await writeFile(join(out,'surface.bin'),Buffer.concat([data.subarray(0,offset),...meshes,sleeping]))
await writeFile(join(out,'meta.json'),JSON.stringify(meta,null,2)+'\n')
console.log('Baked',pages.length,'video frames, sleep at',meta.wake_start)
