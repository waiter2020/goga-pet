// Private offline animation pass. Only the final RGBA and depth samples are packaged.
import { execFileSync } from 'node:child_process'
import { createRequire } from 'node:module'
import fs from 'node:fs/promises'
import path from 'node:path'

const S=440, G=111, steps=48
const raw={width:S,height:S,channels:4}
const byte=x=>Math.min(255, Math.max(0, Math.round(x)))
const lerp=(a,b,t)=>a+(b-a)*t
function smooth(a,b,x){
  const t=Math.min(1,Math.max(0,(x-a)/(b-a)))
  return t*t*(3-2*t)
}
const keys=['d0','n0','m6','m7','m8','n5']
// Image-space wrist, forearm and angle in each key pose (left / right on screen).
const arms=[
  [[115,356,85,340,.54],[301,362,350,342,-.48]],
  [[108,338,79,331,-.22],[326,338,354,331,.22]],
  [[121,296,84,327,.39],[299,296,342,327,-.43]],
  [[109,256,83,315,.11],[312,249,339,311,-.17]],
  [[83,207,73,272,0],[342,211,352,273,0]],
  [[70,103,77,185,-.26],[348,143,335,212,.41]],
]
function mix(src,dst,i,t){
  if(t<=0) return
  const a=src[i+3]*t,b=dst[i+3]*(1-t)
  for(let c=0;c<3;c++) dst[i+c]=a+b?byte((src[i+c]*a+dst[i+c]*b)/(a+b)):0
  dst[i+3]=byte(a+b)
}

// Retain one keyboard and mouse throughout, letting fingers occlude the keys.
function deskPlate(base,clean){
  const desk=Buffer.from(base)
  for(let y=377;y<410;y++)for(let x=55;x<=331;x++) {
    const t=smooth(55,93,x)*smooth(331,299,x)*smooth(409,401,y)
    mix(clean,desk,(x+y*S)*4,t)
  }
  for(let y=374;y<391;y++)for(let x=53;x<S;x++) {
    const i=(x+y*S)*4
    if(y<379||x>345&&y<383) desk[i+3]=0
    else if(x<351) mix(clean,desk,i,smooth(391,384,y))
  }
  return desk
}

function matte(src){
  const rgb=Buffer.alloc(S*S*3)
  for(let i=0,j=0;i<src.length;i+=4,j+=3) {
    const a=src[i+3]/255
    rgb[j]=byte(lerp(24,src[i],a))
    rgb[j+1]=byte(lerp(212,src[i+1],a))
    rgb[j+2]=byte(lerp(97,src[i+2],a))
  }
  return rgb
}

function unmatte(src,skin=false){
  const dst=Buffer.alloc(S*S*4)
  for(let i=0,j=0;i<src.length;i+=3,j+=4){
    const r=src[i],g=src[i+1],b=src[i+2]
    const m=Math.max(0,skin ? (g-.25*r-.75*b)/133.25 : (g-.62*r-.38*b-2)/158.26)
    if(m>.96) continue
    dst[j]=byte((r-24*m)/(1-m))
    dst[j+2]=byte((b-97*m)/(1-m))
    dst[j+1]=byte(Math.min((g-212*m)/(1-m),skin ? .45*dst[j]+.55*dst[j+2] : Math.max(r,b)+2))
    dst[j+3]=byte((1-m)*255)
  }
  return dst
}

function sample(src,dst,i,x,y){
  const u=Math.min(S-1.001, Math.max(0,x)),v=Math.min(S-1.001, Math.max(0,y))
  const x0=Math.floor(u),y0=Math.floor(v),dx=u-x0,dy=v-y0
  const j=3*(x0+y0*S),k=j+3*S
  for(let c=0;c<3;c++) dst[i+c]=byte(lerp(
    lerp(src[j+c],src[j+c+3],dx),lerp(src[k+c],src[k+c+3],dx),dy))
}

// Keep hand motion local to the arm. Move both cuffs into a shared coordinate
// system before estimating flow, then take them out together as one trajectory.
function register(src,id,from,to){
  if(from===to) return src
  const dst=Buffer.from(src)
  for(let side=0;side<2;side++){
    const a=arms[id][side],b=arms[id+1][side]
    const [wx,wy,ex,ey]=a.map((v,i)=>lerp(v,b[i],to))
    const [dx,dy,fx,fy]=a.map((v,i)=>(b[i]-v)*(from-to))
    for(let y=0;y<S;y++) for(let x=side?214:0;x<(side?S:214);x++){
      const dist=Math.abs(x-214)
      const face=id===4?smooth(74,111,dist):id>=2?smooth(38,89,dist):smooth(8,46,dist)
      const weight=face*smooth(470,390,y)*(id>=2 ? lerp(smooth(80,108,dist),1,smooth(187,226,y)) : 1)
      if(weight===0) continue
      const wrist=smooth(103,38,Math.hypot(x-wx,y-wy))
      const elbow=smooth(117,30,Math.hypot(x-ex,y-ey))*(1-wrist)
      if(!wrist&&!elbow) continue
      sample(src,dst,3*(x+S*y),x+weight*(dx*wrist+fx*elbow),y+weight*(dy*wrist+fy*elbow))
    }
  }
  return dst
}

// During a lift the fingertips cross several different backgrounds, so
// remove the splayed hands from the flow pass and articulate them separately.
function cleanPose(poses,k){
  const dst=Buffer.from(poses[k]),torso=poses[4]
  for(let y=0;y<S;y++)for(let x=0;x<S;x++){
    const side=x>214?1:0,i=(x+S*y)*4
    if(k<2){
      const hand=handMask(dst,k,x,y)
      if(hand && x>109 && x<315) {
        if(y<380) mix(torso,dst,i,smooth(.02,.6,hand)*smooth(109,129,x)*smooth(315,295,x))
        else dst[i+3]=byte(dst[i+3]*(1-smooth(.02,.6,hand)))
      }
    }
    if(y>=372){
      const boundary=k===0 ? 382 : x<100||x>320 ? 374 : 375
      if(y>=boundary) dst[i+3]=0
      continue
    }
    if(k<2) continue
    const [wx,wy,,,angle]=arms[k][side]
    const u=(x-wx)*Math.cos(angle)+(y-wy)*Math.sin(angle)
    const v=-(x-wx)*Math.sin(angle)+(y-wy)*Math.cos(angle)
    if(k<4){
      // Fill the shoulder behind the outer fingers with a clear view of
      // the same seam. Cutting the fingers out alone leaves a sawtooth edge.
      if(k===2 && y>198 && y<274 && x>81 && x<347) {
        const cover=smooth(81,94,x)*smooth(347,330,x)*smooth(274,251,y)
        mix(poses[1],dst,i,cover)
        if(cover===1) continue
      }
      if(y<=198){
        if(x<115||x>296||(x<143&&torso[i]>109&&y>112)) dst[i+3]=0
        else mix(torso,dst,i,1)
      } else if(y<265 && x>=112 && x<=306 && v< -5) {
        mix(torso,dst,i,smooth(265,243,y))
      }
      if(v>=-6||v< -116||Math.abs(u)>62||y<=198) continue
      const inHand=side?x>231:x<185
      if(inHand && dst[i]-dst[i+1]>11 && dst[i]-dst[i+2]>19){
        if(x>112&&x<306) mix(torso,dst,i,1)
        else if(y>(k===2?238:231)) {
          const j=i+4*((side?23:-23)+17*S)
          dst.writeUInt32LE(poses[k].readUInt32LE(j),i)
        } else dst[i+3]=0
      }
    } else {
      const beyond=k===5?(side?x>310:x<117):(side?x>296:x<141)
      if(v< -7&&beyond&&(k===5||side||x<115||(y>112&&dst[i]>102))) dst[i+3]=0
    }
  }
  return dst
}

function palmPlate(pose,k=4){
  const src=Buffer.from(pose)
  for(let y=0;y<S;y++)for(let x=0;x<S;x++){
    const i=(x+y*S)*4,side=x>214?1:0,wy=arms[4][side][1]
    const skin=smooth(98,147,src[i])*smooth(5,19,src[i]-src[i+1])*smooth(10,27,src[i]-src[i+2])
    // In m8 the left thumb touches the ear. Exclude the adjacent hair
    // and ear before rotating the hand away from the face.
    const near=side ? x>=296 : x<=114 || (y>=159 && x<=137-.65*Math.max(0,y-164))
    src[i+3]=k<2 ? byte(255*handMask(src,k,x,y)) : near&&y>=108?byte(src[i+3]*skin*smooth(wy+9,wy+2,y)):0
  }
  for(let i=0;i<src.length;i+=4){
    const a=src[i+3]/255
    src[i]=byte(lerp(24,src[i],a))
    src[i+1]=byte(lerp(212,src[i+1],a))
    src[i+2]=byte(lerp(97,src[i+2],a))
    src[i+3]=byte(255*(1-a))
  }
  return src
}

function handMask(src,k,x,y){
  const i=(x+y*S)*4
  const s=x>214?1:0
  const [wx,wy]=arms[k][s]
  const u=(x-wx)*(s?-1:1)
  const v=y-wy
  if(u<-22||u>78||v< -42||v>48) return 0
  const r=src[i],g=src[i+1],b=src[i+2]
  const skin=smooth(15,30,r-g)*smooth(25,42,r-b)*smooth(-3,8,g-b)
  const end=k===0 ? smooth(402,399,y)*smooth(334,340,y):smooth(296,302,y)*smooth(363,356,y)
  return skin*end*smooth(79,68,u)*smooth(-14,3,u)
}

// Normalize the downturned, curled and open palms on a common pair of axes
// for the two roll transitions. The last three spans retain the same open
// palm texture, rotating about the cuff instead of re-estimating each finger.
const NORMALIZED=3,OPEN=4
function hands(rgb,palm,id,t,mode=OPEN,wave=0){
  const canonical=mode!==OPEN
  const place=mode===NORMALIZED

  const pixel=Buffer.alloc(4)
  for(let side=0;side<2;side++){
    const [x0,y0]=place?[side?322:112,327]:arms[mode===2?4:mode][side]
    const [wx,wy,,,theta]=(!place && canonical)?[side?322:112,327,0,0,0]:arms[id][side].map((v,i)=>lerp(v,arms[id+1][side][i],t))
    const direction=side?-1:1
    const a=mode===2 ? -direction*Math.PI/2 : mode===3 ? 0 : arms[mode][side][4]
    const b=place&&id===1 ? t*direction*Math.PI/2 : 0
    const angle=theta-a-b+wave*direction
    const c=Math.cos(angle),s=Math.sin(angle)
    for(let y=Math.max(0,Math.floor(wy)-122);y<Math.min(S,wy+100);y++) for(let x=0;x<S;x++){
      const u=x0+(x-wx)*c+(y-wy)*s,v=y0-(x-wx)*s+(y-wy)*c
      if(v<0 || v>=S-1 || u<0 || u>=S-1 || Math.abs(u-x0)>110 || Math.abs(v-y0)>110) continue
      const ix=Math.floor(u),iy=Math.floor(v),dx=u-ix,dy=v-iy
      const j=4*(ix+iy*S),k=j+4*S
      for(let c=0;c<4;c++) pixel[c]=byte(lerp(
        lerp(palm[j+c],palm[j+c+4],dx),lerp(palm[k+c],palm[k+c+4],dx),dy))
      const m=pixel[3]/255
      if(m>.96) continue
      const i=(x+S*y)*3
      rgb[i]=byte(pixel[0]+(rgb[i]-24)*m)
      rgb[i+1]=byte(pixel[1]+(rgb[i+1]-212)*m)
      rgb[i+2]=byte(pixel[2]+(rgb[i+2]-97)*m)
    }
  }
}

// Chroma flow occasionally detaches a few pixels of a moving cuff. Inspect
// only the figure above the desk so the independent mouse is never removed.
function removeSpecks(pixels) {
  const n=S*374, seen=new Uint8Array(n),queue=new Int32Array(n)
  for(let start=0;start<n;start++) {
    if(seen[start] || !pixels[4*start+3]) continue
    let count=1
    queue[0]=start
    seen[start]=1
    for(let j=0;j<count;j++) {
      const p=queue[j]
      for(const d of [-S,-1,1,S]) {
        const i=p+d
        if(i<0||i>=n||seen[i]||!pixels[i*4+3]) continue
        seen[i]=1
        queue[count++]=i
      }
    }
    if(count<90) for(let j=0;j<count;j++) pixels.writeUInt32LE(0,queue[j]*4)
  }
}

function restoreDesk(pixels,desk,torso){
  for(let y=350;y<S;y++)for(let x=0;x<S;x++){
    const i=(x+y*S)*4
    if(y<382 && x>95 && x<326 && pixels[i+3]<255) {
      const amount=smooth(350,374,y)*smooth(95,104,x)*smooth(326,318,x)
      mix(torso,pixels,i,amount*smooth(255,65,pixels[i+3]))
    }
    if(y<374) continue
    const finger=smooth(15,33,pixels[i]-pixels[i+1])*smooth(20,38,pixels[i]-pixels[i+2])
    const amount=(x<62||x>364)?smooth(373,377,y):smooth(378,382,y)
    const fg=finger*pixels[i+3]/255
    const bg=desk[i+3]*(1-fg)
    const a=bg+255*fg
    for(let c=0;c<3;c++){
      const v=a?byte((desk[i+c]*bg+pixels[i+c]*255*fg)/a):0
      pixels[i+c]=byte(lerp(pixels[i+c],v,amount))
    }
    pixels[i+3]=byte(lerp(pixels[i+3],a,amount))
    if(y>=382 && x>80 && x<322 && y<410) pixels[i+3]=255
  }
}

export async function makeCheer(root){
  const sharp=createRequire(path.join(root,'package.json'))('sharp')
  const scratch=path.join(root,'motion-v3','cheer')
  const engine=path.join(root,'vfi','rife-ncnn-vulkan-20221029-windows')
  const input=path.join(scratch,'input'),output=path.join(scratch,'flow')
  const filename=i=>String(i).padStart(5,'0')+'.png'
  await fs.mkdir(input,{recursive:true})
  await fs.mkdir(output,{recursive:true})
  const poses=await Promise.all(keys.map(n=>sharp(path.join(root,'stills',n+'.png')).ensureAlpha().raw().toBuffer()))
  if(poses.some(p=>p.length!==S*S*4)) throw Error('Unexpected cheer still dimensions')
  const desk=deskPlate(poses[0],poses[4]),palm=palmPlate(poses[4])
  const plates=poses.map((_,k)=>matte(cleanPose(poses,k)))
  for(let k=0;k<3;k++){
    const isolated=matte(Buffer.alloc(4*S*S))
    hands(isolated,k===2?palm:palmPlate(poses[k],k),k===2?1:0,k?1:0,k)
    await sharp(isolated,{raw:{...raw,channels:3}}).png().toFile(path.join(input,filename(10+k)))
  }
  for(let id=0;id<keys.length-1;id++) for(const n of [0,1]){
    const pixels=register(plates[id+n],id,n,.5)
    await sharp(pixels,{raw:{...raw,channels:3}}).png().toFile(path.join(input,filename(2*id+n)))
  }
  execFileSync(path.join(engine,'rife-ncnn-vulkan.exe'),[
    '-i',input,'-o',output,'-m','rife-v4.6','-n',String(13*steps),
    '-g','0','-j','2:1:2','-f','%05d.png'
  ],{cwd:engine,windowsHide:true,stdio:['ignore','ignore','pipe']})
  // In v2 offwork, these six samples are the original master depth grids.
  const depths=await fs.readFile(path.join(root,'motion-v2','blossom','surface.bin'))
  if(depths.toString('ascii',0,4)!=='GS01'||depths.readUInt16LE(4)!==G)
    throw Error('Unexpected cheer depth format')
  let offset=18
  for(let i=0;i<4;i++) offset+=depths.readUInt16LE(6+i*2)*G*G
  const gridKeys=[0,7,14,21,27,36].map(n=>depths.subarray(offset+n*G*G,offset+(n+1)*G*G))
  const frames=[poses[0]],grids=[gridKeys[0]]
  // The high extension covers twice as much ground as the previous span.
  // Allocate denser real flow samples there, without duplicating frames.
  const strides=[3,3,3,2,1]
  function append(rgb,grid) {
    const pixels=unmatte(rgb)
    restoreDesk(pixels,desk,poses[4])
    removeSpecks(pixels)
    frames.push(pixels)
    grids.push(grid)
  }
  for(let id=0;id<keys.length-1;id++){
    for(let j=strides[id];j<=steps;j+=strides[id]){
      const t=j/steps
      const plate=await sharp(path.join(output,filename(2*id*steps+j+1))).removeAlpha().raw().toBuffer()
      const rgb=register(plate,id,.5,t)
      const apex=id===4 && j===steps ? Buffer.from(rgb) : null
      if(id>=2) hands(rgb,palm,id,t)
      else {
        const layer=await sharp(path.join(output,filename((10+id)*steps+j+1))).removeAlpha().raw().toBuffer()
        const rgba=unmatte(layer,true)
        for(let p=0;p<rgba.length;p+=4){
          const alpha=rgba[p+3]/255
          rgba[p]=byte(lerp(24,rgba[p],alpha))
          rgba[p+1]=byte(lerp(212,rgba[p+1],alpha))
          rgba[p+2]=byte(lerp(97,rgba[p+2],alpha))
          rgba[p+3]=255-rgba[p+3]
        }
        hands(rgb,rgba,id,t,NORMALIZED)
      }
      const grid=gridKeys[id].map((v,i)=>byte(lerp(v,gridKeys[id+1][i],t)))
      append(rgb,grid)
      // At full extension the elbows settle and the palms turn slightly in.
      if(apex) for(let n=1;n<=9;n++) {
        const tip=Buffer.from(apex)
        hands(tip,palm,id,1,OPEN,.14*Math.sin(Math.PI*n/18))
        append(tip,grid)
      }
    }
  }
  for(let i=frames.length-2;i>=0;i--){
    frames.push(frames[i])
    grids.push(grids[i])
  }
  return {frames,grids,fps:60}
}
