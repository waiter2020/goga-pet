/**
 * node scripts/bake_blossom.mjs <private-winter-art-directory>
 *
 * Local-only build from the 440px stills and depth maps in stills/ and
 * geometry/. Uses the art workspace's sharp package and the Windows Vulkan
 * RIFE 4.6 executable in vfi/. No input files are changed. All intermediate
 * images stay in motion-v2/ outside the repository and the installation.
 */
import { execFileSync } from 'node:child_process'
import fs from 'node:fs/promises'
import { createRequire } from 'node:module'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

if (!process.argv[2]) throw Error('Pass the directory containing the private master poses.')
const root = path.resolve(process.argv[2])
const sharp = createRequire(path.join(root, 'package.json'))('sharp')
const standalone = path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)
const output = standalone ? path.join(root, 'motion-v2') : path.join(root, 'motion-v3', 'settle')
const skin = path.join(output, 'blossom')
const engine = path.join(root, 'vfi', 'rife-ncnn-vulkan-20221029-windows')
const num = i => String(i).padStart(5, '0') + '.png'
const S = 440, G = 111, steps = standalone ? 12 : 24
const raw = {width: S, height: S, channels: 4}
const matte = {r: 24, g: 212, b: 97}
const image = data => sharp(data, {raw})
const byte = x => Math.min(255, Math.max(0, Math.round(x)))
const lerp = (a,b,t) => a + (b-a)*t
function smooth(a,b,x) {
  const f = Math.max(0, Math.min(1, (x-a)/(b-a)))
  return f*f*(3-2*f)
}

// Each arm has a palm and an elbow landmark. Register these joints first:
// optical flow alone loses the fingers when a hand moves by a whole palm
// width over similar fabric, or crosses a large area of transparent air.
const arms = {
  d0: [140,369,83,335, 278,373,351,338],
  d3: [134,343,77,327, 278,373,351,338],
  d4: [156,366,87,335, 276,375,351,337],
  d5: [145,369,87,335, 308,319,361,333],
  m0: [140,369,83,335, 298,334,354,330],
  m1: [140,369,83,335, 333,350,359,328],
  m2: [140,369,83,335, 365,345,350,321],
  d7: [140,369,83,335, 371,369,354,320],
  d8: [140,369,83,335, 384,372,363,319],
  n0: [133,327,79,335, 301,326,356,334],
  n1: [128,255,75,305, 298,254,354,305],
  n2: [139,373,81,330, 276,373,347,330],
  m3: [123,253,67,294, 288,253,347,294],
  m4: [126,328,79,322, 298,329,349,327],
  m5: [128,358,82,332, 290,357,347,333],
  m6: [132,264,86,322, 292,264,337,326],
  m7: [113,220,89,309, 312,220,337,309],
  m8: [86,175,72,269, 342,176,351,270],
  n5: [65,75,78,182, 364,119,336,210],
  s0: [140,369,83,335, 301,329,348,335],
  s1: [140,369,83,335, 281,281,330,331],
  s2: [140,369,83,335, 242,235,312,329],
  s3: [168,355,92,333, 245,237,312,329],
  s4: [212,347,106,334, 259,299,346,334],
  s5: [267,333,148,338, 212,360,331,342],
  s6: [270,322,149,334, 207,360,338,339],
  s7: [245,323,143,338, 201,361,334,343],
  s8: [238,321,135,338, 195,365,333,343],
}

// Keep the keyboard and eyes still across every movement of the mouse arm.
function anchorMouse(pixels, base) {
  for (let y=0; y<S; y++) for (let x=0; x<S; x++) {
    const f = smooth(204,226,x)*smooth(240,272,y)
    if (f===1) continue
    const i = (y*S+x)*4
    for (let c=0; c<4; c++) pixels[i+c] = byte(lerp(base[i+c],pixels[i+c],f))
  }
}

function gridFromDepth(values, pixels) {
  // Pad past the silhouette for stable depth tangents around fine hair.
  let v = new Float32Array(G*G).fill(-1)
  for(let y=0;y<G;y++) for(let x=0;x<G;x++) {
    let sum=0,n=0
    for(let j=-3;j<3;j++) for(let i=-3;i<3;i++) {
      const xx=4*x+i, yy=4*y+j, p=xx+yy*S
      if(xx<0||xx>=S||yy<0||yy>=S||pixels[p*4+3]<200) continue
      sum+=values[p]
      n++
    }
    if(n) v[x+y*G]=sum/n
  }
  for(let step=0;step<16;step++) {
    const next=v.slice()
    for(let i=0;i<v.length;i++) {
      if(v[i]>=0) continue
      let sum=0,n=0
      for(const j of [i-1,i+1,i-G,i+G]) if(v[j]>=0) {sum+=v[j]; n++}
      if(n) next[i]=sum/n
    }
    v=next
  }
  const grid=Buffer.alloc(G*G)
  for(let i=0;i<v.length;i++) {
    let sum=0,n=0
    for(const j of [i-1,i+1,i-G,i+G,i,i]) if(v[j]>=0) {sum+=v[j]; n++}
    grid[i]=n?byte(sum/n*255):77
  }
  return grid
}

const masters = new Map()
async function master(name) {
  if(masters.has(name)) return masters.get(name)
  const pixels = await sharp(path.join(root,'stills',name+'.png')).ensureAlpha().raw().toBuffer()
  const file = await fs.readFile(path.join(root,'geometry',name+'.bin'))
  if(pixels.length!==S*S*4 || file.length!==S*S*4) throw Error('Unexpected art dimensions: '+name)
  const grid = gridFromDepth(new Float32Array(file.buffer,file.byteOffset,S*S), pixels)
  if(['d7','d8','m0','m1','m2'].includes(name)) {
    const base=await master('d0')
    anchorMouse(pixels, base.pixels)
    base.grid.copy(grid,0,0,63*G)
  }
  const key={pixels,grid}
  masters.set(name,key)
  return key
}

// Bilinear sampling on RGB chroma plates or RGBA texture. Sample coordinates
// include subpixel movement, especially during slow eyelid and rest cycles.
function sample(src,dst,i,x,y,c) {
  const u=Math.min(S-1.001,Math.max(0,x)), v=Math.min(S-1.001,Math.max(0,y))
  const a=Math.floor(u), b=Math.floor(v), j=(a+b*S)*c, k=j+S*c
  const fx=u-a, fy=v-b
  for(let h=0;h<c;h++)
    dst[i+h]=byte(lerp(lerp(src[j+h],src[j+c+h],fx),lerp(src[k+h],src[k+c+h],fx),fy))
}

function register(src, start, end, from, to) {
  if(from===to || !arms[start] || !arms[end] || start==='s4') return src
  const dst=Buffer.alloc(src.length)
  const left=arms[start], right=arms[end]
  const center=left.map((a,i)=>lerp(a,right[i],to))
  const offset=left.map((a,i)=>(right[i]-a)*(from-to))
  const lift=start==='m8' && end==='n5'
  for(let y=0;y<S;y++) for(let x=0;x<S;x++) {
    const i=(x+y*S)*3
    const hand=x<213?0:4
    const a=x-center[hand], b=y-center[hand+1]
    const c=x-center[hand+2], d=y-center[hand+3]
    const palm=1-smooth(35,128,Math.sqrt(a*a+b*b))
    const elbow=(1-smooth(20,110,Math.sqrt(c*c+d*d)))*(1-palm)
    const face=lift?smooth(76,111,Math.abs(x-213)):1
    const reach=separateKeyboard(start,end)
    const weight=reach && x>213 ?
      smooth(214,238,x)*smooth(440,400,y) :
      face*smooth(414,360,y)*smooth(0,32,Math.abs(x-213))
    const dx=weight*(palm*offset[hand]+elbow*offset[hand+2])
    const dy=weight*(palm*offset[hand+1]+elbow*offset[hand+3])
    if(start==='s3') {
      const wrist=smooth(110,168,x)*smooth(365,293,x)*smooth(134,226,y)*smooth(408,338,y)
      const side=smooth(139,236,x)
      sample(src,dst,i,x+wrist*lerp(offset[0],offset[4],side),y+wrist*lerp(offset[1],offset[5],side),3)
    } else sample(src,dst,i,x+dx,y+dy,3)
  }
  return dst
}

function unmatte(src) {
  const pixels=Buffer.alloc(S*S*4)
  for(let j=0,i=0;j<src.length;j+=3,i+=4) {
    const r=src[j], g=src[j+1], b=src[j+2]
    const m=Math.max(0,(g-.62*r-.38*b-2)/158.26)
    if(m>.955) continue
    const alpha=1-m
    pixels[i]=byte((r-matte.r*m)/alpha)
    pixels[i+2]=byte((b-matte.b*m)/alpha)
    pixels[i+1]=byte(Math.min((g-matte.g*m)/alpha,Math.max(pixels[i],pixels[i+2])+2))
    pixels[i+3]=byte(255*alpha)
  }
  return pixels
}

const pairs=new Map()
const plate=async name=>image((await master(name)).pixels).flatten({background:matte}).removeAlpha().raw().toBuffer()

// Fast lifts need a foreground pass. The keyboard otherwise contributes
// high-contrast stationary flow right across the moving fingertips.
function separateKeyboard(start,end) {
  return start==='d4' || (start==='d0' && end==='m0')
}

function hideKeys(src) {
  for(let y=379;y<S;y++) for(let x=219;x<S;x++) {
    const i=3*(y*S+x)
    const skin=smooth(15,32,src[i]-src[i+1])*smooth(20,37,src[i]-src[i+2])
    const amount=smooth(379,384,y)*(1-skin)
    src[i]=byte(lerp(src[i],matte.r,amount))
    src[i+1]=byte(lerp(src[i+1],matte.g,amount))
    src[i+2]=byte(lerp(src[i+2],matte.b,amount))
  }
}

async function desk(pixels,start) {
  const base=(await master(start==='d4'?'d5':'m0')).pixels
  for(let y=347;y<S;y++) for(let x=204;x<S;x++) {
    const i=4*(y*S+x)
    const f=smooth(210,216,x)
    const skin=smooth(15,32,pixels[i]-pixels[i+1])*smooth(16,36,pixels[i]-pixels[i+2])
    const cloth=smooth(202,209,x)*smooth(313,301,x)*smooth(255,230,pixels[i+3])
    const amount=Math.max(cloth,f*(1-skin)*smooth(372,381,y))
    for(let c=0;c<4;c++) pixels[i+c]=byte(lerp(pixels[i+c],base[i+c],amount))
  }
}

async function lockKeyboard(pixels,base,y0) {
  const plate=(await master(base)).pixels
  for(let y=y0;y<S;y++) for(let x=0;x<S;x++) {
    const i=4*(y*S+x)
    const f=smooth(y0,y0+8,y)
    const a=lerp(pixels[i+3],plate[i+3],f)
    for(let c=0;c<3;c++) pixels[i+c]=a?byte(lerp(pixels[i+c]*pixels[i+3],plate[i+c]*plate[i+3],f)/a):0
    pixels[i+3]=byte(a)
  }
}

// The outstretched arms leave an open gap on both sides of the face.
// Isolate the palms during registration instead of carrying their high
// velocity across the hair silhouette. Both wrists stay attached to cuffs.
function hidePalms(src, lifted) {
  for(let y=0;y<220;y++) for(let x=0;x<S;x++) {
    const right=x>213
    const limit=lifted ? (right?145:111) : 218
    const inner=lifted ? (right?310:118) : (right?297:(y<145?115:137))
    if((right?x<inner:x>inner)||y>limit) continue
    const i=3*(y*S+x)
    if(!lifted && !right && y<200 && x>113+.19*(y-126) && src[i]<95) continue
    src[i]=matte.r
    src[i+1]=matte.g
    src[i+2]=matte.b
  }
}

async function hands(src,t) {
  const palm=await plate('n5')
  const sampleRGB=Buffer.alloc(3)
  for(let right=0;right<2;right++) {
    const x0=right?347:69, y0=right?145:106
    const x1=lerp(right?343:83,x0,t), y1=lerp(right?212:213,y0,t)
    const angle=(right?-.41:.27)*(1-t)
    const c=Math.cos(angle), s=Math.sin(angle)
    for(let y=0;y<245;y++) for(let x=0;x<S;x++) {
      const u=x0+(x-x1)*c+(y-y1)*s
      const v=y0-(x-x1)*s+(y-y1)*c
      if(v<0 || v>y0+20 || u<=0 || u>=S-1 || (right?u<=310:u>=118)) continue
      sample(palm,sampleRGB,0,u,v,3)
      const i=(x+y*S)*3
      const f=smooth(y0+20,y0+12,v)*smooth(152,69,sampleRGB[1]-.62*sampleRGB[0]-.38*sampleRGB[2])
      for(let j=0;j<3;j++) src[i+j]=byte(lerp(src[i+j],sampleRGB[j],f))
    }
  }
}

async function interpolate() {
  const input=path.join(output,'registered'), results=path.join(output,'flow')
  await fs.mkdir(input,{recursive:true})
  await fs.mkdir(results,{recursive:true})
  // Use one 2-image sequence per pair in a new scratch directory. Vulkan
  // runs once for the whole set; skip the gaps between unrelated pairs.
  const dir=await fs.mkdtemp(path.join(input,'job-'))
  for(const [key,id] of pairs) {
    const [start,end]=key.split('-')
    for(const n of [0,1]) {
      const source=await plate(n?end:start)
      if(separateKeyboard(start,end)) hideKeys(source)
      if(start==='m8') hidePalms(source,n===1)
      const pixels=register(source,start,end,n,.5)
      await sharp(pixels,{raw:{...raw,channels:3}}).png().toFile(path.join(dir,num(id*2+n)))
    }
  }
  execFileSync(path.join(engine,'rife-ncnn-vulkan.exe'),[
    '-i',dir,'-o',results,'-m','rife-v4.6','-n',String(pairs.size*2*steps),
    '-g','0','-j','2:1:2','-f','%05d.png'
  ],{cwd:engine,windowsHide:true,stdio:['ignore','ignore','pipe']})
  console.log('RIFE',pairs.size,'pairs complete')
}

// A motion starts in a master pose, then follows [end pose, duration in
// samples] segments. Reversals share the same textures and depth samples.
function motion(start,...segments) {
  const list=[start]
  for(const [end,count] of segments) {
    let key=start+'-'+end, backward=pairs.has(end+'-'+start)
    if(backward) key=end+'-'+start
    if(!pairs.has(key)) pairs.set(key,pairs.size)
    for(let j=1;j<count;j++) {
      const t=Math.round(j*steps/count)
      list.push(key+':'+(backward?steps-t:t))
    }
    list.push(end)
    start=end
  }
  return list
}

const blink=motion('d0',['d1',3],['d2',3])
const idle=[...Array(81).fill('d0'),...blink.slice(1)]
const typing=motion('d0',['d3',8],['d4',8],['d5',8])
const mouse=motion('d0',['m0',5],['m1',4],['m2',4],['d7',5],['d8',12])
const up=motion('d0',['n0',6],['n1',5],['m3',4],['m4',4],['m5',2],['n2',2])
const slam=[...up,'n2','n2',...motion('n2',['m5',3],['n0',6],['d0',6]).slice(1)]
const cheer=motion('d0',['n0',7],['m6',7],['m7',7],['m8',6],['n5',9])
const yawn=motion('d0',['s0',7],['s1',7],['s2',8],['s3',7],['s4',8],['s5',9],['s6',6],['s7',7],['s8',10])
const offwork=[...cheer,...Array(8).fill('n5'),...cheer.slice(0,-1).reverse(),'d0', ...yawn]
const sleep=Array.from({length:18},(_,i)=>i?'sleep:'+i:'s8')
const clips={idle,typing,mouse,slam,offwork,offwork_sleep:sleep}
const meta={
  id:'blossom',name:'花展冬装 · 写实 3D',
  idle_fps:40,blink_start:idle.indexOf(blink[1]),
  fps:36,typing_loop_start:typing.indexOf('d3'),
  mouse_fps:40,mouse_loop_start:mouse.indexOf('d7'),
  slam_fps:42,slam_impact_frame:slam.indexOf('n2'),
  slam_start_idle:0,slam_start_retract:0,slam_end_pose:'out',
  offwork_fps:30,wake_start:offwork.length-yawn.length,
  sleep_fps:6,sequences:{}
}

// Reuse the original registered masters for the longer 60 Hz descent to
// sleep. Sample the wrist trajectory continuously as the hand clears the jaw.
export async function makeSettle() {
  pairs.clear()
  const sequence = motion('d0', ['s0',14], ['s1',14], ['s2',16], ['s3',14],
    ['s4',24], ['s5',24], ['s6',12], ['s7',14], ['s8',20])
  if (!process.argv.includes('--reuse-settle')) await interpolate()
  const frames = [], grids = []
  for (const code of sequence) {
    const pose = await frame(code, 'settle')
    frames.push(pose.pixels)
    grids.push(pose.grid)
  }
  return {frames, grids, fps:60}
}

// Sleep remains settled on the forearms. The cheek compresses at the end of
// each breath, the wrist follows a little later. The desk stays motionless.
async function sleeping(index) {
  const pose=await master('s8')
  const pixels=Buffer.alloc(pose.pixels.length)
  const phase=2*Math.PI*index/sleep.length
  const lean=(1-Math.cos(phase))*.5, shift=Math.sin(phase)
  for(let y=0;y<S;y++) for(let x=0;x<S;x++) {
    const cheek=1-smooth(229,341,y)
    const wrist=smooth(270,330,y)*smooth(378,351,y)*smooth(193,236,x)
    const u=x+cheek*(1.25*lean+.4*shift)+wrist*.58*shift
    const v=y-cheek*1.55*lean-wrist*.51*(lean-.3*shift)
    sample(pose.pixels,pixels,4*(x+y*S),u,v,4)
  }
  return {pixels,grid:pose.grid}
}

async function frame(code,tag) {
  if(!code.includes(':')) return master(code)
  const [name,n]=code.split(':')
  if(name==='sleep') return sleeping(+n)
  const [start,end]=name.split('-')
  const a=await master(start), b=await master(end), t=+n/steps
  // Fingers change occlusion at liftoff. Retain their endpoint topology
  // for longer than the continuous palm trajectory in this brief interval.
  const index=separateKeyboard(start,end)||start==='m0'||start==='m3'||(start==='s3' && tag!=='settle')?
    Math.round((t<.5 ? .65*t : 1-.65*(1-t))*steps):+n
  const png=path.join(output,'flow',num(2*pairs.get(name)*steps+index+1))
  const rawPlate=await sharp(png).removeAlpha().raw().toBuffer()
  const aligned=register(rawPlate,start,end,.5,t)
  if(start==='m8') await hands(aligned,t)
  const pixels=unmatte(aligned)
  if(separateKeyboard(start,end)) await desk(pixels,start)
  // The raised-arm master exposes both keyboard edges and leaves room
  // for the hands to descend without moving the rear row of keys.
  if(start==='m3') await lockKeyboard(pixels,'m8',349)
  if(start==='n0' || start==='n1') await lockKeyboard(pixels,'m4',366)
  if(start==='s3') await lockKeyboard(pixels,'s4',382)
  const grid=Buffer.alloc(a.grid.length)
  for(let i=0;i<grid.length;i++) grid[i]=byte(lerp(a.grid[i],b.grid[i],t))
  if(tag==='mouse') {
    const base=await master('d0')
    anchorMouse(pixels,base.pixels)
    base.grid.copy(grid,0,0,63*G)
  }
  if(tag==='idle') {
    const base=await master('d0')
    for(let y=0;y<S;y++) for(let x=0;x<S;x++) {
      const i=(y*S+x)*4
      if(y<107 || y>=162 || x<157 || x>=293)
        pixels.writeUInt32LE(base.pixels.readUInt32LE(i),i)
    }
    base.grid.copy(grid)
  }
  if(tag==='typing' && start!=='d0') {
    const base=await master('d4')
    base.pixels.copy(pixels,0,0,215*S*4)
    base.grid.copy(grid,0,0,54*G)
  }
  return {pixels,grid}
}

async function contact(tag,frames) {
  const count=frames.length, cols=Math.min(9,count), side=154
  const tiles=await Promise.all(frames.map(async (f,i)=>({
    input:await image(f.pixels).resize(side).png().toBuffer(),
    left:i%cols*side, top:Math.floor(i/cols)*side,
  })))
  const create={width:side*cols,height:side*Math.ceil(count/cols),channels:3,background:'#393642'}
  await sharp({create}).composite(tiles).png().toFile(path.join(output,tag+'.png'))
}

if (standalone) await bakeOriginal()

async function bakeOriginal() {
  await fs.mkdir(skin,{recursive:true})
  if(!process.argv.includes('--reuse-flow')) await interpolate()
  const header=Buffer.alloc(18)
  header.write('GS01')
  header.writeUInt16LE(G,4)
  const grids=[header]
  for(const [id,tag] of Object.keys(clips).entries()) {
    const sequence=clips[tag], unique=[...new Set(sequence)], frames=[]
    header.writeUInt16LE(sequence.length,6+id*2)
    for(const code of unique) frames.push(await frame(code,tag))
    const indices=sequence.map(code=>unique.indexOf(code))
    if(frames.length<sequence.length) meta.sequences[tag]=indices
    for(const i of indices) grids.push(frames[i].grid)
    if(process.argv.includes('--contact')) await contact(tag,frames)

    const bitmap=Buffer.concat(frames.map(f=>f.pixels))
    const webp=sharp(bitmap,{raw:{...raw,height:S*frames.length,pageHeight:S}})
    const fps=tag==='offwork_sleep'?meta.sleep_fps:meta[tag+'_fps']||meta.fps
    const file=path.join(skin,tag+'.webp')
    await webp.webp({loop:0,quality:94,alphaQuality:100,smartSubsample:true,effort:3,
      delay:frames.map(()=>Math.round(1000/fps))}).toFile(file)
    const count=(await sharp(file).metadata()).pages||1
    console.log(tag,'stored',count,'expected',frames.length,'logical',sequence.length)
    if(count!==frames.length) throw Error('Coalesced frames in '+tag)
  }
  await image((await master('d0')).pixels).webp({quality:97,smartSubsample:true}).toFile(path.join(skin,'poster.webp'))
  await fs.writeFile(path.join(skin,'meta.json'),JSON.stringify(meta,null,2)+'\n')
  await fs.writeFile(path.join(skin,'surface.bin'),Buffer.concat(grids))
}
