// Offline posed surface renderer for the winter costume. Key poses are taken
// directly from the archived celebration. Screen coordinates are texel centres.
const side = 440, grid = 111, focal = 740
const mix = (a,b,t) => a + (b-a)*t
const smooth = t => (t = Math.min(1, Math.max(0, t)), t*t*(3-2*t))
const cross = (a,b,c) => (b.x-a.x)*(c.y-a.y) - (b.y-a.y)*(c.x-a.x)

// Delaunay connectivity in the half-pose. Each triangle carries two sets
// of UV coordinates and the measured depth at each end of the movement.
function topology(vertices) {
  const hull = [{x:-1400,y:-1200}, {x:1800,y:-1200}, {x:220,y:2300}]
  let faces = [hull]
  for (const p of vertices) {
    const edges = []
    faces = faces.filter(([a,b,c]) => {
      const r2 = q => (q.x-p.x)**2 + (q.y-p.y)**2
      if (r2(a)*cross(p,b,c) + r2(b)*cross(p,c,a) + r2(c)*cross(p,a,b) <= 0) return true
      for (const [v,w] of [[a,b],[b,c],[c,a]]) {
        const n = edges.findIndex(([x,y]) => x===w && y===v)
        if (n<0) edges.push([v,w])
        else edges.splice(n,1)
      }
      return false
    })
    for (const [a,b] of edges) if (cross(a,b,p)>0) faces.push([a,b,p])
  }
  return faces.filter(tri => tri.every(v => !hull.includes(v)))
}

// Hairline, facial features, neck, embroidered collar and the front panel.
// The three middle open-palm poses all share one expression.
const smile = [
  208,21, 146,48, 274,48, 117,114, 298,114, 144,171, 278,171,
  180,118, 244,118, 190,135, 247,135, 219,160, 196,182, 241,182,
  218,180, 218,194, 219,218, 164,204, 265,204, 131,218, 297,218,
  172,263, 217,264, 266,263, 217,288, 217,323, 217,363
]
const heads = [
  smile, smile, smile,
  [226,24, 165,41, 285,63, 134,97, 301,133, 152,145, 270,183,
   196,96, 254,109, 198,116, 250,127, 221,145, 192,161, 237,173,
   214,163, 212,181, 205,209, 165,192, 252,197, 130,194, 276,198,
   157,248, 207,246, 241,248, 207,274, 205,313, 202,355]
]
// Two cuff edges and a wrist joint on each arm.
const wrists = [
  [92,294,132,323,115,301, 320,296,285,324,302,302],
  [84,257,124,278,107,256, 332,257,293,278,313,257],
  [48,209,102,226,83,211, 369,218,316,226,343,211],
  [45,121,98,120,70,103, 371,164,320,147,347,143]
]

// Keep the silhouette of the sleeve separate from the negative space
// between the raised arm and the ear.
const contour = [
  [38,311,62,346,101,365,86,270, 381,309,355,349,321,363,341,266],
  [41,305,60,336,106,356,81,265, 384,303,360,335,318,350,342,259],
  [28,272,50,310,103,327,48,213, 400,272,382,310,326,330,374,219],
  [41,181,58,240,101,311,42,122, 359,205,337,250,295,310,372,160]
]
function pose(k, depth, section) {
  const points = []
  function add(x,y,arm=0) {
    const idx = Math.round(y/4)*grid + Math.round(x/4)
    const z = arm*28 + .18*(depth[idx]-128)
    points.push({u:x, v:y, x:(x-220)*(1-z/focal), y:(y-220)*(1-z/focal), z, arm})
  }
  for (let x=0; x<=440; x+=40) {
    add(x,0)
    add(x, 380)
  }
  for (const side of [0,440]) for (let y=40;y<380;y+=40) add(side,y)
  const face = heads[k]
  for (let j=0;j<face.length;j+=2) add(face[j],face[j+1])
  for (let j=0;j<contour[k].length;j+=2) add(contour[k][j],contour[k][j+1],.3)
  for (let j=0;j<wrists[k].length;j+=2) add(wrists[k][j],wrists[k][j+1],1)

  const extra=[
    [82,270, 130,290, 134,325, 341,265,292,286,289,324, 104,347,320,346],
    [78,253, 128,261, 134,304, 345,248,285,255,293,302, 105,339,318,334],
    [43,220, 111,217,121,268, 383,221,312,221,309,267,103,315,324,312],
    [35,129, 105,121,129,196, 373,160,310,148,275,195,89,277,307,292]
  ][k]
  for(let i=0;i<extra.length;i+=2) add(extra[i],extra[i+1],.72)
  if(k===3) { add(155,61);add(280,71);add(164,188);add(280,180) }
  else { add(133,63);add(284,63);add(149,184);add(278,174) }
  if(section===2) {
    const rim = k===2 ? [
      44,230,39,240,32,258,29,284,35,295,68,320,94,326,104,340,104,360,
      385,230,395,250,399,283,393,298,364,320,331,328,320,340,321,360,
      115,224,132,214,306,219,317,221,117,125,297,125,155,182,265,190
    ] : [
      37,142,39,153,39,166,45,196,49,212,73,260,92,290,101,333,98,360,
      372,171,366,185,351,228,344,241,317,280,300,304,295,337,300,360,
      115,161,131,194,276,195,300,168,134,125,300,136,164,188,272,190
    ]
    for(let n=0;n<rim.length;n+=2){
      const x=rim[n],y=rim[n+1]
      add(x,y,.35)
      if(n<34) add(x+(x<200?-15:15),y,.35)
    }
  }
  return points
}

function sample(src,x,y,out) {
  x = Math.max(0,Math.min(438.999,x))
  y = Math.max(0,Math.min(438.999,y))
  const u=x|0, v=y|0, x1=x-u, y1=y-v
  const p=(u+side*v)*4, q=p+side*4
  const a=(1-x1)*(1-y1)*src[p+3], b=x1*(1-y1)*src[p+7]
  const c=(1-x1)*y1*src[q+3], d=x1*y1*src[q+7]
  out[3]=a+b+c+d
  for(let k=0;k<3;k++) out[k]=a*src[p+k]+b*src[p+k+4]+c*src[q+k]+d*src[q+k+4]
}

// Use an independent textured palm for the lifted hands. The thumb passes
// in front of the ear, which cannot share a triangle with the hand.
const grip = [
  [[114,303,.39,.91],[300,305,-.48,.91]],
  [[107,259,.10,.98],[315,257,-.16,.98]],
  [[83,211,0,1],[343,211,0,1]],
  [[70,103,-.30,.94],[347,143,.42,.94]]
]
function isolate(src, k, clean) {
  const pixels=Buffer.from(src.pixels)
  for(let y=0;y<345;y++) for(let x=0;x<side;x++){
    const right=x>215?1:0
    const [wx,wy,angle]=grip[k][right]
    const height=(x-wx)*Math.sin(angle)-(y-wy)*Math.cos(angle)
    const p=(x+y*side)*4
    if(k>=2) {
      if(height>4 && (k===3 ? (right?x>305:x<124) :
          (right?x>=302||(x>=297&&y>151):x<116||(x<139&&y>158&&pixels[p]>100)))) pixels[p+3]=0
    } else if(y>150 && y<326) {
      // One unbroken embroidered collar is visible behind both palms.
      // Fade into the matching bib below the thumbs, keeping the wrist
      // below each cuff and the silhouette of the original shoulder.
      const inner=right?428-x:x
      const shoulder= (k===0?222:216)+Math.max(0,118-inner)*1.10
      const edge=inner<118 && y<shoulder
      if(inner<118 && height<7) continue
      if(edge && y < shoulder-5) {
        pixels[p+3]=0
        continue
      }
      const center=smooth((inner-132)/23)*smooth((325-y)/30)
      const cover=Math.max(center,smooth((height-6)/12))
      if(cover<=0)continue
      let u=x
      if(inner<118 && y>197) u=right?310:118
      const q=(u+y*side)*4
      const alpha=inner<118?255*smooth((y-shoulder+2)/4):clean[q+3]
      for(let c=0;c<3;c++) pixels[p+c]=Math.round(mix(pixels[p+c],clean[q+c],cover))
      pixels[p+3]=Math.round(mix(pixels[p+3],alpha,cover))
    }
  }
  return {...src,pixels}
}
function palms(src){
  const pixels=Buffer.from(src.pixels)
  for(let y=0;y<440;y++)for(let x=0;x<440;x++){
    const p=(x+y*440)*4
    const inside=y>108 && y<218 && (x<115 || (x<139&&pixels[p]>130&&y>158&&x<139-.65*Math.max(y-164,0)) || x>=302 || (x>=297&&y>151))
    pixels[p+3]=inside?Math.round(pixels[p+3]*smooth((pixels[p]-pixels[p+1]-4)/14)
      *smooth((pixels[p]-pixels[p+2]-10)/16)*smooth((218-y)/7)):0
  }
  return pixels
}
function turn(pixels,texture,k,t) {
  const values=new Float32Array(4)
  for(let i=0;i<2;i++){
    const a=grip[k][i], b=grip[k+1][i]
    const arc=Math.hypot(a[0]-b[0],a[1]-b[1])*t*(1-t)
    const [wx,wy,angle,size]=a.map((v,j)=>mix(v,b[j],t))
    const scale=(1-.52*arc/focal)/size, c=Math.cos(angle)*scale,s=Math.sin(angle)*scale
    const x0=grip[2][i][0]
    for(let y=0;y<wy+32;y++) for(let x=i?220:0;x<(i?440:220);x++){
      const u=x0+(x-wx)*c+(y-wy)*s,v=211-(x-wx)*s+(y-wy)*c
      if(v<106 || v>=218 || Math.abs(u-x0)>62)continue
      sample(texture,u,v,values)
      const p=(x+y*440)*4, bg=pixels[p+3]*(1-values[3]/255), alpha=values[3]+bg
      if(!values[3])continue
      for(let j=0;j<3;j++) pixels[p+j]=Math.round((values[j]+bg*pixels[p+j])/alpha)
      pixels[p+3]=Math.round(alpha)
    }
  }
}
// Follow the outside seam independently from the elbow triangles. In
// profile the far rim of the sleeve becomes hidden behind the forearm.
const sleeves = [
  [[44,230,37,142],[39,240,39,153],[32,258,39,166],[28,272,41,181],
   [29,284,45,196],[35,295,49,212],[50,310,58,240],[68,320,73,260],
   [94,326,92,290],[103,327,101,311],[104,340,101,333],[104,360,98,360]],
  [[385,230,372,171],[395,250,366,185],[400,272,359,205],[399,283,351,228],
   [393,298,344,241],[382,310,337,250],[364,320,317,280],[331,328,300,304],
   [326,330,295,310],[320,340,295,337],[321,360,300,360]]
]
function finishSleeves(pixels,t) {
  for(const [i,edge] of sleeves.entries()) {
    const line=edge.map(([x,y,u,v])=>[mix(x,u,t),mix(y,v,t)])
    const dir=i?-1:1
    for (let j=1;j<line.length;j++){
      const [x0,y0]=line[j-1], [x1,y1]=line[j]
      for(let y=Math.ceil(y0);y<y1;y++){
        const rim=mix(x0,x1,(y-y0)/(y1-y0))
        const weight=smooth(6*Math.min(t,1-t))*smooth(Math.min(y-line[0][1],360-y)/10)
        for(let x=Math.round(rim)+dir*9;dir*(x-rim)>-19;x-=dir){
          const p=(x+y*side)*4, q=p+dir*4
          const coverage=smooth((dir*(x-rim)+1.3)/2.4)
          const a=pixels[p+3]
          if(a<230 && coverage && pixels[q+3]>a) {
            for (let c=0;c<3;c++) pixels[p+c]=Math.round(mix(pixels[q+c],pixels[p+c],a/255))
          }
          pixels[p+3]=Math.round(mix(a,coverage*Math.max(a,pixels[q+3]),weight))
        }
      }
    }
  }
}

function removeSpecks(pixels) {
  const n=side*374, seen=new Uint8Array(n),queue=new Int32Array(n)
  for(let start=0;start<n;start++) {
    if(!pixels[4*start+3]) {
      pixels.writeUInt32LE(0,start*4)
      continue
    }
    if(seen[start]) continue
    let count=1
    queue[0]=start
    seen[start]=1
    for(let j=0;j<count;j++) {
      const p=queue[j]
      for(const d of [-side,-1,1,side]) {
        const i=p+d
        if(i<0||i>=n||seen[i]||!pixels[i*4+3]) continue
        seen[i]=1
        queue[count++]=i
      }
    }
    if(count<90) for(let j=0;j<count;j++) pixels.writeUInt32LE(0,queue[j]*4)
  }
}

export function liftSegment(k, first, last, open) {
  const texture=palms(open)
  const clean=isolate(open,2).pixels
  first=isolate(first,k,clean)
  last=isolate(last,k+1,clean)
  const pa=pose(k,first.depth,k), pb=pose(k+1,last.depth,k)
  return project(first,last,pa,pb,k,texture)
}

function project(first,last,pa,pb,k,texture,overlay) {
  const points=pa.map((a,i)=>({a,b:pb[i]}))
  function place(t) {
    for (const p of points) {
      const {a,b}=p
      // The wrists swing towards the viewer as the forearms rotate past
      // horizontal. Project the same joint from both textured poses.
      const reach = Math.hypot(a.x-b.x, a.y-b.y)
      const arc = t*(1-t)*a.arm*reach
      p.z = mix(a.z,b.z,t)+.52*arc
      const s = focal/(focal-p.z)
      p.x = 220+s*(mix(a.x,b.x,t)+(a.x<0?-1:1)*.14*arc)
      p.y = 220+s*mix(a.y,b.y,t)
    }
  }
  place(.5)
  const triangles=topology(points)
  const foreground=new Float32Array(side*side)
  const left=new Float32Array(4),right=new Float32Array(4)
  function render(t) {
    if(t===0 || t===1) {
      const source=t===0?first:last
      const pixels=Buffer.from(source.pixels)
      if(texture)turn(pixels,texture,k,t)
      return {...source,pixels}
    }
    place(t)
    const pixels=Buffer.alloc(side*side*4)
    const depth=Buffer.alloc(grid*grid)
    foreground.fill(-Infinity)
    const color=smooth(t)
    for(const [a,b,c] of triangles) {
      const area=cross(a,b,c)
      if(area<.001) continue
      const xmin=Math.max(0,Math.ceil(Math.min(a.x,b.x,c.x))), xmax=Math.min(439,Math.max(a.x,b.x,c.x))
      const ymin=Math.max(0,Math.ceil(Math.min(a.y,b.y,c.y))), ymax=Math.min(439,Math.max(a.y,b.y,c.y))
      for(let y=ymin;y<=ymax;y++)for(let x=xmin;x<=xmax;x++){
        const v=((x-a.x)*(c.y-a.y)-(y-a.y)*(c.x-a.x))/area
        const w=((b.x-a.x)*(y-a.y)-(b.y-a.y)*(x-a.x))/area
        const u=1-v-w
        if(Math.min(u,v,w)<-1e-6)continue
        const idx=x+y*side,p=idx*4,z=a.z*u+b.z*v+c.z*w
        if(z<foreground[idx])continue
        foreground[idx]=z
        sample(first.pixels,a.a.u*u+b.a.u*v+c.a.u*w,a.a.v*u+b.a.v*v+c.a.v*w,left)
        sample(last.pixels,a.b.u*u+b.b.u*v+c.b.u*w,a.b.v*u+b.b.v*v+c.b.v*w,right)
        if (overlay && (y>217 || (y>182 && (x<146 || x>284)))) {
          const la=overlay.matte(a.a.u*u+b.a.u*v+c.a.u*w,a.a.v*u+b.a.v*v+c.a.v*w,overlay.a)
          const ra=overlay.matte(a.b.u*u+b.b.u*v+c.b.u*w,a.b.v*u+b.b.v*v+c.b.v*w,overlay.b)
          const l=la*left[3], r=ra*right[3]
          if(l+r>0) {
            const f=(1-color)*l, g=color*r
            const coverage=255*smooth((mix(l,r,color)-38)/180)
            for(let j=0;j<3;j++) pixels[p+j]=Math.round((left[j]*la*(1-color)+right[j]*ra*color)/(f+g))
            pixels[p+3]=Math.round(coverage)
          }
          continue
        }
        const alpha=mix(left[3],right[3],color)
        if(alpha<.5)continue
        for(let j=0;j<3;j++) pixels[p+j]=Math.round(mix(left[j],right[j],color)/alpha)
        pixels[p+3]=Math.round(255*smooth((alpha-35)/185))
      }
    }
    for(let g=0;g<depth.length;g++){
      const z=foreground[Math.min(439,g%grid*4)+side*Math.min(439,(g/grid|0)*4)]
      depth[g]=Number.isFinite(z)?Math.max(0,Math.min(255,Math.round(z/.18+128))):first.depth[g]
    }
    // Never project the fixed props with a moving elbow or a wrist.
    const desk=texture?380:410
    if (overlay) overlay.restore(pixels,t)
    first.pixels.copy(pixels,side*desk*4,side*desk*4)
    if(texture)turn(pixels,texture,k,t)
    return {pixels,depth}
  }
  return t => {
    const pose = render(t)
    if (texture && k === 2 && t > 0 && t < 1) finishSleeves(pose.pixels,t)
    removeSpecks(pose.pixels)
    return pose
  }
}
// Landmarks around the near forearm, ordered from the little finger side
// of the cuff to the thumb, knuckles, outside of the sleeve and elbow.
// The fourth key is the open palm at chest height.
const lower = [
  [
    [98,361,112,379,132,397,150,399,167,397,182,394,180,382,169,369,153,356,140,352,125,347,112,345,104,351,99,357, 137,371,
     88,357,106,385,142,349,52,339,68,370,84,380,125,326,73,286],
    [324,360,305,380,284,393,264,395,248,394,234,392,236,381,246,367,262,358,279,355,296,345,310,346,318,350,323,355, 275,372,
     334,356,305,386,287,344,384,330,368,369,341,384,295,324,360,286]
  ],[
    [93,336,100,352,111,361,126,352,144,345,161,337,180,325,174,315,158,303,143,301,128,306,115,311,102,315,96,322, 133,327,
     82,333,106,371,124,296,43,335,60,362,90,375,133,287,71,278],
    [347,337,340,352,328,359,313,353,294,344,276,336,259,325,267,315,279,307,293,304,307,308,321,312,336,315,342,322, 306,328,
     356,333,330,369,317,298,392,330,374,362,348,374,306,286,364,274]
  ],[
    [97,273,103,282,114,287,128,285,135,266,140,246,145,224,140,210,126,201,114,205,104,214,101,225,102,239,102,254, 122,237,
     85,272,110,297,144,271,59,322,81,355,111,374,148,244,91,274],
    [337,282,327,289,314,294,302,288,295,269,289,249,286,230,292,217,307,208,319,212,329,222,332,233,331,246,333,261, 309,239,
     347,279,318,302,292,276,383,311,363,350,329,369,281,247,345,269]
  ],[
    [94,302,99,315,112,322,127,315,143,299,159,288,176,281,164,247,146,223,128,219,110,224,96,238,99,260,102,282, 126,269,
     84,299,110,331,136,302,38,313,63,347,107,365,147,265,85,257],
    [317,305,311,319,300,324,283,314,268,301,254,291,241,282,250,245,271,224,288,221,307,228,324,243,319,263,315,283, 286,271,
     329,305,302,335,277,304,381,311,358,349,320,364,273,266,341,256]
  ]
]

function forearm(k,depth) {
  const controls=[]
  function add(u,v,arm=0){
    const z=arm*24+.18*(depth[Math.round(v/4)*grid+Math.round(u/4)]-128)
    controls.push({u,v,x:(u-220)*(1-z/focal),y:(v-220)*(1-z/focal),z,arm})
  }
  for(let x=0;x<=440;x+=40) {
    add(x,0)
    add(x,410)
  }
  for(const x of [0,440])for(let y=40;y<=400;y+=40) add(x,y)
  const face=[
    [216,17,128,114,305,114,200,132,251,132,225,161,204,184,245,184,225,185,222,212,172,205,266,205],
    [211,17,124,111,302,111,197,132,246,132,221,161,199,183,241,183,221,188,220,217,170,205,265,205],
    [211,18,124,111,300,111,197,131,246,131,220,158,198,181,241,181,220,191,220,215,170,205,265,205],
    [208,21,117,114,298,114,190,135,247,135,219,160,196,182,241,182,218,194,219,218,164,204,265,204]
  ][k]
  for(let i=0;i<face.length;i+=2)add(face[i],face[i+1])
  for(let y=235;y<=400;y+=32) for(const x of [188,220,235])add(x,y)
  for(const arm of lower[k]) for(let j=0;j<arm.length;j+=2)add(arm[j],arm[j+1],j<36?1:.25)
  return controls
}

// Only let the foreground arm carry the cloth from its own sleeve.
// A separate stationary plate supplies the collar, chest and exposed keys.
function matte(u,v,k) {
  const x=u>214?428-u:u
  const y=v-(u>214?[0,1,7,2][k]:0)
  const [inside,edge,limit]=[[117,324,384],[120,301,375],[142,264,372],[129,286,366]][k]
  const near=smooth((y-edge+Math.max(0,112-x)*.50+32)/13)
  return near*smooth((inside-x+7)/10)*smooth((limit-y)/6)
}

function underlay(relaxed,open,desk) {
  const out=Buffer.from(relaxed.pixels)
  for(let y=158;y<440;y++)for(let x=0;x<440;x++){
    const p=4*(x+440*y)
    const inner=x>214?428-x:x
    const chest=smooth((inner-117)/22)*smooth((y-237)/16)
    const keys=smooth((y-360)/12)
    const cloth=smooth((y-303)/15)*smooth((130-inner)/15)
    const from=4*(x+Math.min(304,y)*440)
    for(let c=0;c<4;c++){
      const bg=mix(out[p+c],out[from+c],cloth)
      const torso=mix(bg,open.pixels[p+c],chest)
      out[p+c]=Math.round(mix(torso,desk.pixels[p+c],keys))
    }
    if(inner<100 && y>308 && y<371) {
      const edge=55+.1*Math.max(0,y-321)**1.55
      out[p+3]=Math.round(out[p+3]*smooth((inner-edge)/3))
    }
    if(inner<102 && y>=371 && y<378)out.writeUInt32LE(desk.pixels.readUInt32LE(p),p)
  }
  return out
}

export function earlySegment(a,b,first,last,relaxed,open,desk) {
  const plate=underlay(relaxed,open,desk)
  const tables=[handTexture(first,a,open),handTexture(last,b,open)]
  const rims=[first,last].map(({pixels})=>Array.from({length:375},(_,y)=>{
    let left=0, right=439
    while(left<210 && pixels[(y*440+left)*4+3]<127)left++
    while(right>220 && pixels[(y*440+right)*4+3]<127)right--
    return [left,right]
  }))
  function restore(pixels,t){
    for(let y=183;y<410;y++) for(let x=0;x<440;x++) {
      const p=4*(x+y*440)
      if (y<202 && x>=146 && x<=284) continue
      if(y<218 && x>=146 && x<=284){
        const fade=smooth((y-201)/17)
        pixels[p+3]=Math.round(pixels[p+3]*(1-fade))
      }
      const inside=x>214?428-x:x
      const protect=Math.max(smooth((y-362)/12)*smooth((108-inside)/10),1-smooth((y-243)/13))
      const rest=a===0?1-t:b===0?t:0
      const resting=a===0?first.pixels:last.pixels
      const weight=rest*smooth((y-192)/24)*Math.max(smooth((323-y)/31),smooth((inside-181)/25))*smooth((375-y)/12)
      const alpha=pixels[p+3]*(1-(y<218 && x>=146 && x<=284 ? 0 : protect))/255, bg=(1-alpha)*mix(plate[p+3],resting[p+3],weight)
      if(bg>0) {
        for(let c=0;c<3;c++)pixels[p+c]=Math.round((alpha*255*pixels[p+c]+bg*mix(plate[p+c],resting[p+c],weight))/(alpha*255+bg))
        pixels[p+3]=Math.round(alpha*255+bg)
      } else if(protect) pixels[p+3]=Math.round(alpha*255)
      if(y>=196 && y<252) {
        const limit=mix(plate[p+3],resting[p+3],weight)
        pixels[p+3]=Math.round(Math.min(pixels[p+3],limit))
      }
    }
    // Each elbow slides along its own boundary, including the occluded
    // strip revealed between the sleeve and the top row of keycaps.
    for(let y=234;y<375;y++)for(const i of [0,1]){
      const dir=i?-1:1
      const rim=mix(rims[0][y][i],rims[1][y][i],t)
      const fade=smooth((y-234)/18)
      for(let x=Math.round(rim)+24*dir;x>=0 && x<440;x-=dir) {
        const p=4*(x+y*440), q=p+dir*4
        const mask=smooth(((x-rim)*dir+1.45)/2)
        const alpha=pixels[p+3]
        if(mask && alpha<235 && pixels[q+3]>alpha) {
          for(let c=0;c<3;c++)pixels[p+c]=Math.round(mix(pixels[q+c],pixels[p+c],alpha/255))
        }
        pixels[p+3]=Math.round(mix(alpha,mask*Math.max(alpha,pixels[q+3]),fade))
      }
    }
    drawHands(a,b,t,tables,pixels)
  }
  return project(first,last,forearm(a,first.depth),forearm(b,last.depth),-1,null,{matte,a,b,restore})
}
// Wrist, palm centre, angle of flexion in the desk camera.
const axes=[
  [[121,359,144,373,1.98],[303,359,277,374,-1.98]],
  [[111,340,138,327,1.00],[329,340,300,327,-1.00]],
  [[115,277,123,231,.18],[317,280,310,237,-.18]],
  [[113,310,129,267,.38],[299,312,287,269,-.47]]
]
function handTexture(frame,k,open){
  const out=Buffer.alloc(frame.pixels.length)
  if (k===3) {
    turn(out,palms(open),0,0)
    return out
  }
  for(let y=195;y<406;y++)for(let x=65;x<364;x++) {
    const p=(x+y*side)*4
    const i=x>214?1:0
    const [wx,wy,px,py]=axes[k][i],inner=i?428-x:x
    const u=x-px,v=y-py
    const near=(u/([49,49,25,56][k]))**2+(v/([30,31,32,56][k]))**2
    const arm=((x-wx)/24)**2+((y-wy)/26)**2
    const mid=((x-(px+wx)/2)/22)**2+((y-(py+wy)/2)/32)**2
    if(Math.min(near,arm,mid)>1.10 || inner>204 || y>[400,361,295][k])continue
    if(k===1 && y<300)continue
    if(k===1 && (y-py)+(x-px)*(i?-1:1)*.56>28)continue
    const r=frame.pixels[p],g=frame.pixels[p+1],bl=frame.pixels[p+2]
    const warm=smooth((r-g-12)/15)*smooth((r-bl-20)/16)
    if(warm>0) {
      out.writeUInt32LE(frame.pixels.readUInt32LE(p),p)
      out[p+3]=Math.round(warm*out[p+3])
    }
  }
  return out
}
function drawHands(a,b,t,textures,pixels){
  const l=new Float32Array(4),r=new Float32Array(4)
  for(let i=0;i<2;i++){
    const source=axes[a][i],dest=axes[b][i]
    const [,,px,py,angle]=source.map((n,j)=>mix(n,dest[j],t))
    const arc=(i?1:-1)*12*t*(1-t)
    const mat=[source,dest].map(h=>{
      const c=Math.cos(h[4]-angle),s=Math.sin(h[4]-angle)
      const scale=1/(1+.16*t*(1-t))
      return [c*scale,s*scale,h[2],h[3]]
    })
    const color=smooth((t-(a===3?.25:.36))/.30)
    for(let y=Math.round(py)-72;y<py+75 && y<406;y++)for(let x=Math.round(px)-76;x<px+76;x++){
      const dx=x-px-arc,dy=y-py
      // Foreshortening as the fingers uncurl around the knuckles.
      const bend=1+1.80*(a===3?t:1-t)
      const lift=dy<0?dy*bend:dy
      const [c,s,u,v]=mat[0],[d,q,m,n]=mat[1]
      sample(textures[0],u+dx*c-(a===3?lift:dy)*s,v+dx*s+(a===3?lift:dy)*c,l)
      sample(textures[1],m+dx*d-(b===3?lift:dy)*q,n+dx*q+(b===3?lift:dy)*d,r)
      const alpha=mix(l[3],r[3],color)
      if(alpha<=30)continue
      const p=4*(x+y*440)
      const w=smooth((alpha-32)/160)
      const total=mix(pixels[p+3],255,w)
      if(total===0)continue
      for(let j=0;j<3;j++)pixels[p+j]=Math.round(mix(pixels[p+j],mix(l[j],r[j],color)/alpha,255*w/total))
      pixels[p+3]=Math.round(total)
    }
  }
}
