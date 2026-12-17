// Garment UVs and pixel ownership for the 440px blossom 1.8 master.
// Retain the camera, hand animation, connected highlights and exact alpha.
// Each key specifies the neckline and the visible front panel under the arms:
// frame, center, neck y, hip center, half-width at hips, left/right reach,
// y of crossed arms (below that edge the sleeve fabric is in front).
const night=[
 [0,222,259,220,109,0,0,410],
 [14,221,258,219,109,0,0,410],
 [20,220,251,217,111,0,0,410],
 [26,220,243,215,108,0,0,410],
 [33,221,232,216,111,0,0,410],
 [40,221,224,214,114,0,0,410],
 [48,219,225,213,114,0,0,410],
 [58,220,224,215,113,0,0,410],
 [62,219,227,217,111,0,0,410],
 [65,217,234,218,109,0,0,410],
 [69,216,245,218,108,16,8,410],
 [73,216,254,219,110,48,14,410],
 [77,219,259,220,110,65,32,364],
 [81,219,260,220,110,77,55,286],
 [85,219,258,220,108,75,49,270],
 [92,220,258,221,106,74,39,265],
 [100,222,262,225,106,76,41,270],
 [110,230,282,229,106,78,39,289],
 [116,237,292,230,106,77,40,298],
 [125,241,298,226,106,78,41,306],
 [140,236,301,221,106,76,40,311],
 [160,230,307,218,106,74,39,310],
 [178,231,305,218,106,74,39,310],
 [188,230,298,218,105,74,39,305],
 [198,229,292,218,104,74,39,295],
 [204,225,291,218,104,74,39,294],
 [208,221,286,219,105,66,39,303],
 [211,218,281,219,106,35,25,354],
 [214,218,277,219,108,4,10,400],
 [220,219,271,221,109,0,0,410],
 [230,221,263,221,109,0,0,410],
 [239,222,259,220,109,0,0,410]
]
function interpolate(keys,n) {
  const b=keys.findIndex(k=>k[0]>=n)
  if (b<0) return keys.at(-1)
  if (!b) return keys[0]
  const a=keys[b-1], t=(n-a[0])/(keys[b][0]-a[0])
  return a.map((v,i)=>v+(keys[b][i]-v)*t)
}
const clamp=x=>x<0?0:x>1?1:x
function ease(v) { const u=clamp(v);return u*u*(3-2*u) }
const N=440, A=N*N

// Connected components remove the small yellow embroidered flowers and
// printed motifs from the skin classification. Fill enclosed eyes and teeth.
function clean(mask,foreground,limit,y0,y1) {
  const stack=new Int32Array(A),seen=new Uint8Array(A)
  for(let i=N*y0;i<N*y1;i++) {
    if (seen[i] || mask[i]!==foreground) continue
    let count=1
    seen[i]=1
    stack[0]=i
    for (let j=0;j<count;j++) {
      const p=stack[j]
      for(let d=0;d<4;d++){
        const k=p+(d===0?1:d===1?-1:d===2?N:-N)
        if (!seen[k] && mask[k]===foreground) {
          stack[count++]=k
          seen[k]=1
        }
      }
    }
    if (count<limit) for(let j=0;j<count;j++) mask[stack[j]]=foreground?0:1
  }
}

// At the fastest point of the cheering motion the fingers become a
// warm, low-contrast blur. These centers keep the shader off the knuckles.
const fists=[
 [58,95,133,350,142],[60,85,145,355,147],[61,86,157,347,162],
 [62,92,168,340,179],[63,101,181,331,192],[64,113,192,318,204],
 [65,132,200,302,225],[66,151,211,279,239],[67,169,222,261,259],
 [68,188,229,254,277],[69,204,239,243,286],[71,220,252,232,302]
]
const lips=[
 [0,221,184],[24,221,187],[55,223,173],[75,218,164],
 [102,221,180],[110,243,213],[119,258,253],[130,258,278],
 [160,251,289],[178,249,284],[182,247,275],[185,245,268],
 [188,243,258],[192,240,238],[198,232,209],[210,219,196],[239,221,184]
]

function materialMask(data,nightFrame) {
  const mask=new Uint8Array(A)
  // Protect the portrait plus warm skin. The cool white fabric and
  // the blush pink folds are separable from the skin in this master.
  for(let y=0;y<383;y++)for(let x=0;x<N;x++) {
    const k=y*N+x,p=k*4
    if (!data[p+3]) continue
    const r=data[p],g=data[p+1],b=data[p+2]
    const skin=(r-b>48 && r-g>=30 && g-b>10 && g-b<1.35*(r-g)) ||
               (r-g>48 && g-b>3 && r-b>54)
    const hair=r<126 && g<111 && b<117 && (y<300 || (nightFrame>=112 && nightFrame<197 && y<325))
    if (skin || hair || y<102) mask[k]=1
  }
  clean(mask,1,200,95,383)
  clean(mask,0,135,95,383)
  // Keep the whole face intact, including teeth in the open mouth and
  // the gaps between lips. Do not span gaps to the raised hands.
  for(let y=102;y<260;y++){
    const mid=nightFrame>=112 && nightFrame<194?180:219
    const row=y*N
    for(let x=mid-53;x<mid+53;x++){
      const i=row+x
      if(mask[i])continue
      let stop=x
      while(stop<mid+75&&!mask[row+stop])stop++
      if(stop-x<64&&mask[i-1]&&mask[row+stop] && (y<200||stop-x<18))mask.fill(1,i,row+stop)
      x=stop
    }
  }
  // Near the top silhouette the source has bright highlights on the
  // raised knuckles and on the profile. They belong to the skin too.
  const lift=nightFrame>18 && nightFrame<68
  for (let x=0;x<N;x++) {
    let top=-1
    for (let y=0;y<303;y++) {
      const p=x+y*N
      if (!data[4*p+3]) { top=-1;continue }
      if (top<0) top=y
      if (mask[p] && y-top<=(lift?14:6) && (y<190 || (lift && y<211) ||
          (nightFrame>107 && nightFrame<199 && x>80 && x<298 && y<242))) {
        for(let z=top;z<y;z++)mask[x+z*N]=1
        top=-100
      }
    }
  }
  if (nightFrame>=0) {
    const [,mx,my]=interpolate(lips,nightFrame)
    // A yawn can expose a large connected region of teeth and pink lips.
    // Reserve the oral region even when the skin classifier has holes.
    const floor=nightFrame>=123 && nightFrame<187 ? 15:24
    for(let dy=-54;dy<floor;dy++)for(let dx=-40;dx<=40;dx++) {
      // The profile leans towards the sleeve. Include the bright area
      // directly above the lips even when the garment and cheek touch.
      const profile=Math.abs(dx)<=24 && dy<=13
      if(!profile && (dx/40)**2+((dy+15)/(floor+15))**2>1)continue
      const i=Math.round(my+dy)*N+Math.round(mx+dx)
      if(data[4*i+3])mask[i]=1
    }
    if(nightFrame>=58 && nightFrame<=71) {
      const [,lx,ly,rx,ry]=interpolate(fists,nightFrame)
      for(const [hx,hy] of [[lx,ly],[rx,ry]]) {
        for(let dy=-28;dy<=40;dy++)for(let dx=-30;dx<=30;dx++) {
          const i=Math.round(hy+dy)*N+Math.round(hx+dx)
          if(!data[4*i+3]) continue
          const r=data[4*i],g=data[4*i+1],b=data[4*i+2]
          if((dx/23)**2+(dy/22)**2<1 || (r-g>21 && g>=b+6 && g-b<.8*(r-g) && r-b>32 && (dx/29)**2+((dy-4)/35)**2<1))mask[i]=1
        }
      }
    }
  }
  if(nightFrame>116 && nightFrame<196) {
    // Yellow thread and its warm shadow touch the cheek in the sleeping
    // pose. Treat these as fabric even when connected to the skin mask.
    const cheek=Math.max(271,Math.ceil(interpolate(lips,nightFrame)[1])+23)
    for(let y=244;y<=303;y++)for(let x=cheek;x<=312;x++){
      const i=y*N+x,p=i*4,r=data[p],g=data[p+1],b=data[p+2]
      if(g-b>30 && r-g>30 && (g-b)>.59*(r-g)) mask[i]=0
    }
  }
  const coverage=new Float32Array(mask)
  if(nightFrame>=59 && nightFrame<=73){
    const [,lx,ly,rx,ry]=interpolate(fists,nightFrame)
    const focus=ease((nightFrame-58)/6)*ease((74-nightFrame)/5)
    for(const [hx,hy] of [[lx,ly],[rx,ry]]){
      for(let dy=-42;dy<53;dy++)for(let dx=-42;dx<43;dx++){
        const i=Math.round(hy+dy)*N+Math.round(hx+dx)
        if (!data[i*4+3])continue
        let hits=0,total=0
        for(let py=-4;py<=4;py++)for(let px=-4;px<=4;px++) {
          const k=i+py*N+px
          if(data[4*k+3]) {hits+=mask[k]; total++}
        }
        const w=focus*ease((43-Math.abs(dx))/9)*ease((48-Math.abs(dy))/11)
        coverage[i]=mask[i]+(ease((hits/total-.17)/.68)-mask[i])*w
      }
    }
  }
  // Shortest chamfer distance to the wrist or neckline, for narrow cuffs.
  const dist=new Float32Array(A).fill(36)
  for(let y=101;y<383;y++)for(let x=1;x<N-1;x++){
    const i=y*N+x
    dist[i]=mask[i]?0:Math.min(dist[i-1]+1,dist[i-N]+1,dist[i-N-1]+1.42,dist[i-N+1]+1.42)
  }
  for(let y=382;y>=101;y--)for(let x=N-2;x>=1;x--){
    const i=y*N+x
    if(!mask[i])dist[i]=Math.min(dist[i],dist[i+1]+1,dist[i+N]+1,dist[i+N-1]+1.42,dist[i+N+1]+1.42)
  }
  return {coverage,dist}
}

// Compile one frame once for all outfits. u,v follow the shirt through
// the lean, raised shoulders and folded forearms. The arm lighting, hands
// and subpixel silhouettes always come from this exact frame.
export function fit(data,tag,index) {
  const k=tag==='offwork'?index:tag==='offwork_sleep'?160:-1
  const [,cx,neck,hip,width,l,r,fold]=interpolate(night,k<0?0:k)
  const {coverage,dist}=materialMask(data,k)
  const values=new Float32Array(10*125000)
  let len=0
  for(let y=101;y<383;y++){
    const below=y-neck
    const down=clamp(below/(382-neck))
    const center=cx+(hip-cx)*down
    const moving=tag==='mouse'?ease((index-1)/10):0
    const side=94+(width-94)*down
    const under=ease((y-neck+22)/46)
    const left=side-(l+4)*under
    const right=side-(r+4+moving*14)*under
    const raised=k>=20&&k<68?Math.min(ease((k-19)/10),ease((68-k)/7)):0
    for(let x=1;x<N-1;x++) {
      const i=y*N+x,p=i*4
      if(!data[p+3] || coverage[i]===1)continue
      if(y<194&&k<0)continue
      if(y>=376&&(x<74 || (x>=347&&tag!=='mouse')))continue
      if(y>=379 && k>=0)continue
      const R=data[p],G=data[p+1],B=data[p+2]
      const Y=(R+2*G+B)/4
      const dx=x-center
      const u=dx/side
      const v=down+(below<0?below/68:0)
      const outside=Math.max(-dx-left,dx-right)
      const cross=fold-y-0.0017*dx*dx
      const chest=ease((6-outside)/12)*ease((cross+5)/10)
      let opacity=1-coverage[i]
      if(dist[i]<5){
        const warm=ease((R-B-16)/30)*ease((R-G-10)/23)*(1-ease((G-B-28)/14)*ease((G-B-.55*(R-G))/10))
        opacity*=1-(1-ease((dist[i]-1)/4))*warm*ease((G-B+3)/12)
        if(Y<95) opacity*=.15
      }
      if(k>=0 && y>=377)opacity*=1-ease((y-376)/3)
      // Shade the side of the wrist up to the raised hand. Avoid the
      // finger tips in front of the chest and the silhouette of the face.
      const cuff=ease((outside+18)/23)*Math.max(ease((below-9)/33),raised*ease((Math.abs(dx)-87)/40))
      const folded=ease((k-67)/10)*ease((218-k)/13)
      const trim=ease((11-dist[i])/4)*cuff*(1-folded)
      if(k>=0 && x>=115 && x<325 && y>=180 && y<309 && data[p+3]>=50 && data[p+3]<250
          && R-G>20 && G-B>12 && opacity>.6) {
        // Small areas of yellow embroidery in the green-screen source
        // were keyed through. Seal only internal holes on the material.
        let inside=true
        for(let dy=-4;dy<=4&&inside;dy++)for(let dx=-4;dx<=4;dx++){
          if(!data[p+4*(dx+N*dy)+3]) { inside=false; break }
        }
        if(inside) data[p+3]=255
      }
      // Smooth the original quilt print while preserving sleeve folds.
      const value=Math.max(R,G,B)
      const light=clamp((value-95)/128)
      const front=.96+.115*(light-.75)-.10*u*u-.075*down+.04*Math.cos(6*u)
      const sleeve=Math.max(.28, Math.min(1.20,1.03+(Y-226)/139))
      const hand= (x<cx ? l:r)
      const distance=(Math.abs(dx)-side+hand*under)
      const band=y-neck- (x<cx?l:r)*.28
      values[len++]=p
      values[len++]=u
      values[len++]=v
      values[len++]=chest
      values[len++]=front
      values[len++]=sleeve
      values[len++]=opacity
      values[len++]=distance
      values[len++]=band+raised*(Math.abs(dx)-75)*1.4
      values[len++]=trim
    }
  }
  return values.subarray(0,len)
}
// UV control points are measured on 416x416 downsampled cloth references.
// Mapping below the neckline is separate from the collar. This prevents a
// stretched neck when the character looks down and rests on folded arms.
export const wardrobe={
  piggy: {name:'粉色小猪装',center:209,span:86,top:112,neck:174,bottom:302,tint:[250,184,181]},
  bear: {name:'小熊家居服',center:209,span:90,top:76,neck:109,bottom:259,tint:[249,225,189]},
  christmas:{name:'圣诞红绒连帽',center:208,span:93,top:95,neck:168,bottom:375,tint:[150,11,30]},
  christmas_sweater:{name:'圣诞毛衣装',center:210,span:92,top:77,neck:115,bottom:238,tint:[19,76,57]},
  suit:{name:'精英小西装',center:209,span:100,top:45,neck:101,bottom:230,tint:[38,43,67]},
  goga_king:{name:'咕嘎大王 T 恤',center:209,span:99,top:71,neck:110,bottom:238,tint:[250,242,220]}
}
function repeat(t,len) {
  return Math.abs((t+len*12)%(2*len)-len)
}
export async function texture(sharp,id,path) {
  const cloth=await sharp(path).removeAlpha().resize(416,416).raw().toBuffer()
  const spec=wardrobe[id]
  const {center,span,top,neck,bottom,tint}=spec
  const suit=id==='suit',velvet=id==='christmas',knit=id==='christmas_sweater'
  const pig=id==='piggy',bear=id==='bear',tee=id==='goga_king'
  const level=suit?[195,205,224]:velvet?[252,236,216]:knit?[173,22,35]:bear?[213,167,118]:pig?[246,155,161]:[98,114,129]
  return function dress(base,uv){
    const out=Buffer.from(base)
    for(let j=0;j<uv.length;j+=10) {
      const p=uv[j],u=uv[j+1],v=uv[j+2],chest=uv[j+3]
      const a=Math.abs(u), front=uv[j+4], sleeve=uv[j+5], opacity=uv[j+6]
      const d=uv[j+7],h=uv[j+8],trim=uv[j+9]
      let X=center+u*span
      const bend=Math.min(1.0,a)
      const minY=suit?75+20*bend:velvet?128+29*bend:pig?123+35*bend:bear?81+12*bend:knit?81+13*bend:70+20*bend
      const roll=(d)=>d<0?minY+(-d%21):minY+d
      let Y=roll(neck+v*(v<0?neck-top:bottom-neck)-minY-4*bend*bend)
      if (suit && v<0) Y=Math.max(Y,96-32*a)
      if (velvet && v<0) {
        Y=166+v*34
        X=center+u*span*(.95+.29*v)
        if(a>.68)Y=Math.max(Y,144+13*bend)
      }
      if(pig && v<0) {
        Y=171+v*46
        X=center+u*span*(1+.32*v)
      }
      const i=3*(Math.round(Y)*416+Math.max(70,Math.min(340,Math.round(X))))
      const x=Math.floor(p/4)%N,y=Math.floor(p/(N*4))
      // Wrinkles under the original studio light modulate the new textile,
      // including its ribbed edge, velvet highlights or knitted stitches.
      const grain=(((Math.imul(59,x)+Math.imul(151,y)+Math.imul(x,y)*37)&255)/255-.5)
      let swatch=0,fabric=0
      if (bear) {
        const bx=167+repeat(d+24,86)
        const by=157+repeat(h+9,99)
        swatch=3*(Math.floor(by)*416+Math.floor(bx))
        fabric=.92
      } else if(knit) {
        const by=h<32 && h>-40 ? 131+h+38:214+repeat(h,45)
        swatch=3*(Math.floor(by)*416+Math.floor(127+repeat(d+20,64)))
        fabric=.92
      }
      const shade=(velvet?Math.pow(sleeve,2.3):suit?Math.pow(sleeve,1.7):sleeve)
      for(let c=0;c<3;c++) {
        const wool=tint[c]+(cloth[swatch+c]-tint[c])*fabric
        let arm=wool*shade+grain*(suit?4:knit?10:velvet?9:13)
        if(velvet)arm+=Math.max(0,sleeve-.94)*180
        if(suit)arm+=Math.max(0,sleeve-.96)*65
        const color=cloth[i+c]*front*(suit?1.12:tee?1.04:1.02)
        const edge=level[c]*sleeve+(velvet?34:7)*grain
        const body=arm+(color-arm)*chest
        const value=body+(edge-body)*trim
        out[p+c]=Math.max(0,Math.min(255,Math.round(base[p+c]+opacity*(value-base[p+c]))))
      }
    }
    return out
  }
}
