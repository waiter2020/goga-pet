// node scripts/bake_wardrobe.mjs <private art root> [skin IDs]
// The public assets and the 1.8 master stay untouched. Only finished skins
// go in skins/; ComfyUI jobs and references stay outside the build tree.
import {strict as assert} from 'node:assert'
import {mkdir,readFile,writeFile,copyFile} from 'node:fs/promises'
import {createRequire} from 'node:module'
import {join,resolve} from 'node:path'
import {fit,texture,wardrobe} from './wardrobe_rig.mjs'

const root=resolve(process.argv[2])
const sharp=createRequire(join(root,'package.json'))('sharp')
const master=join(root,'motion-v6','blossom')
const project=join(root,'wardrobe-v1')
const meta=JSON.parse(await readFile(join(master,'meta.json'),'utf8'))
assert.equal(meta.id,'blossom')
assert.equal(meta.wake_start,160)
assert(meta.forward_wake && meta.classic_keys && meta.mouse_tracking)
const ids=process.argv.length>3 ? [...new Set(process.argv.slice(3))] : Object.keys(wardrobe)
const output=id=>join(project,'skins',id)
const draw={}
for(const id of ids){
  assert(Object.hasOwn(wardrobe,id))
  draw[id]=await texture(sharp,id,join(project,'cloth',id+'.png'))
  await mkdir(output(id),{recursive:true})
}
const dim=440,bytes=dim*dim*4
const counts={idle:7,poster:1,typing:12,mouse:31,slam:23,offwork_sleep:1,offwork:240}
function frame(raw,k){return raw.subarray(k*bytes,(k+1)*bytes)}
// The cuff finish depends on the proximity of skin. Keep its fixed outer
// portion and the entire keyboard registration from the resting hand.
function lockContacts(first,pose){
  for(let y=345;y<383;y++){
    const n=y>=375?108:y>=360?95:80
    const row=4*dim*y
    first.copy(pose,row,row,row+4*n)
  }
}
const selected=process.env.GOGAPET_REBAKE_CLIP
if(selected)assert(Object.hasOwn(counts,selected))
for(const [tag,count] of Object.entries(counts)){
  if(selected && tag!==selected) continue
  const file=tag+'.webp'
  const input=sharp(join(master,file),{animated:true})
  const m=await input.metadata()
  assert.deepEqual([m.width,m.pageHeight??m.height,m.pages??1],[dim,dim,count])
  const data=await input.ensureAlpha().raw().toBuffer()
  assert.equal(data.length,count*bytes)
  const results=Object.fromEntries(ids.map(id=>[id,Buffer.allocUnsafe(data.length)]))
  for(let k=0;k<count;k++){
    const source=frame(data,k)
    const uv=fit(source,tag==='offwork'&&k===0?'idle':tag,k)
    for(const id of ids){
      const dest=frame(results[id],k)
      draw[id](source,uv).copy(dest)
      if(tag==='typing'&&k){
        lockContacts(frame(results[id],0),dest)
        if(k===7){
          const p=4*(dim*378+116)
          frame(results[id],6).copy(dest,p,p,p+3)
        }
      }
    }
  }
  const raw={width:dim,height:dim*count,channels:4,pageHeight:dim}
  const opts={lossless:true,effort:2}
  if(count>1)Object.assign(opts,{loop:m.loop??0,delay:m.delay})
  // Bound WebP working memory, especially for the two 440x105600 strips.
  for(let i=0;i<ids.length;i+=2)await Promise.all(ids.slice(i,i+2).map(async id=>{
    const save=join(output(id),file)
    await sharp(results[id],{raw}).webp(opts).toFile(save)
    assert.equal((await sharp(save).metadata()).pages??1,count,id+' '+tag)
    delete results[id]
  }))
  console.log(new Date().toISOString(),tag,count,ids.length)
}
if(!selected) for (const id of ids) {
  await copyFile(join(master,'surface.bin'),join(output(id),'surface.bin'))
  const info={...meta,id,name:wardrobe[id].name+' · 写实 3D',portrait_rig:'blossom-v6'}
  await writeFile(join(output(id),'meta.json'),JSON.stringify(info,null,2)+'\n')
}
