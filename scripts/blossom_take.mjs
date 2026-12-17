// Offline compositing for the two continuous green-screen takes.
// The body, hands, face and clothes all come from the same video sample.
import { strict as assert } from 'node:assert'
import { join } from 'node:path'

const size = 440
const clamp = x => Math.min(1, Math.max(0, x))
const mix = (a,b,t) => Math.round(a + (b-a)*t)
function smooth(x) {
  const t = clamp(x)
  return t*t*(3-2*t)
}

function cutout(rgb) {
  const out = Buffer.alloc(size*size*4)
  for (let i=0, p=0; i<rgb.length; i+=3, p+=4) {
    const r=rgb[i], g=rgb[i+1], b=rgb[i+2]
    // Allow for a little variation in saturation after video decoding.
    const excess = g - (.36*r + .64*b)
    const opacity = clamp(1 - (excess-6)/119)
    const alpha = smooth((opacity-.16)/.82)
    if (alpha<=.003) continue
    const remove = (channel,background) =>
      Math.round(255*clamp((channel-(1-opacity)*background)/(255*opacity)))
    out[p] = remove(r,30)
    out[p+2] = remove(b,108)
    out[p+1] = Math.min(remove(g,201), Math.max(out[p],out[p+2])+2, 255)
    out[p+3] = Math.round(alpha*255)
  }
  return out
}

// The reference with both arms raised has a taller first row. Reuse the
// seated corner and let the first white key meet the exposed row behind it.
export function alignDesk(keys, rest) {
  const original = Buffer.from(keys)
  for (let y=370; y<407; y++) for (let x=0; x<93; x++) {
    const p = 4*(x+y*size)
    const shift = 6*smooth((93-x)/6)*smooth((404-y)/19)
    const row = Math.floor(y-shift)
    const q = 4*(x+row*size)
    const t = y-shift-row
    const seated = y>=383 ? smooth((78-x)/10) : 0
    for (let c=0; c<4; c++) {
      const raised = mix(original[q+c],original[q+c+4*size],t)
      keys[p+c] = mix(raised,rest[p+c],seated)
    }
  }
}

// The mouse, keyboard casing and uncovered keys have one fixed position
// throughout both clips. Preserve the hand occlusion and its contact shadow.
export function lockDesk(frame, rest, keys, contact) {
  // Continue the outside edge of the moving sleeve down to the key.
  // A rectangular patch here would clip the cuff as it lifts.
  function leftEdge(y) {
    let x=0
    while (x<96 && frame[4*(x+y*size)+3]<128) x++
    return x
  }
  const start = leftEdge(369)
  const slope = Math.min(2,Math.max(.4,(start-leftEdge(363))/6))
  for (let y=370; y<size; y++) for (let x=0; x<size; x++) {
    const p=4*(x+y*size)
    if (y>=407 || (x>=348 && y>=386)) {
      frame.writeUInt32LE(rest.readUInt32LE(p),p)
      continue
    }
    if (x>=348) {
      // Leave the cuff intact. Clear the gap immediately above the mouse.
      if(y>=Math.max(375,386-.24*(x-348))) frame.writeUInt32LE(0,p)
      continue
    }
    const edge = start + slope*(y-369) + smooth((y-371)/6)*3
    const corner = smooth((94-x)/14)*smooth((edge-x+1)/3)
    const weight = Math.max(corner, smooth((y-376)/7))
    if (!weight) continue
    const finger = smooth((frame[p]-frame[p+1]-10)/16)*
                   smooth((frame[p]-frame[p+2]-20)/18)*
                   smooth((x-85)/14)*smooth((340-x)/14)
    const rim = smooth((y-399)/8)
    const desk = smooth((y-403)/4)
    const keep = (1-rim)*contact*finger
    const w = weight*(1-keep)
    for (let j=p; j<p+4; j++) frame[j]=mix(frame[j],mix(keys[j],rest[j],desk),w)
  }
}

export async function videoFrames(sharp, directory, length, first, last, desk, waking) {
  const frames = [first]
  // RIFE 4.6 at 2x preserves the original even samples byte for byte.
  // Stop at the final original sample, before its duplicated end padding.
  for(let i=1; i<length; i++) {
    const path=join(directory,String(i+1).padStart(5,'0')+'.png')
    const rgb=await sharp(path).removeAlpha().resize(480,480)
      .extract({left:20,top:24,width:size,height:size}).raw().toBuffer()
    assert.equal(rgb.length,size*size*3)
    const pixels=cutout(rgb)
    const rest=waking?last:first
    const seated=waking?length-i:i
    const contact=smooth((22-seated)/8)
    lockDesk(pixels,rest,desk,contact)
    // The denoiser reconstructs the supplied endpoints. Match the exact
    // uncompressed master as the motion settles into the first/last pose.
    const fade=smooth(1-Math.min(i,length-i)/5)
    if(fade>0) {
      const plate=i<length/2?first:last
      for(let p=0;p<pixels.length;p+=4) {
        const alpha=mix(pixels[p+3],plate[p+3],fade)
        if(alpha===0) { pixels.writeUInt32LE(0,p); continue }
        const w=clamp(fade*plate[p+3]/alpha)
        for(let c=p;c<p+3;c++)pixels[c]=mix(pixels[c],plate[c],w)
        pixels[p+3]=alpha
      }
    }
    frames.push(pixels)
  }
  frames.push(last)
  return frames
}
