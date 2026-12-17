// Anchor the left sleeve, exposed white keys and mouse in Blossom's 12 typing poses.
import { strict as assert } from 'node:assert'

const side = 440, bytes = side * side * 4
const offset = (x, y) => (x + side * y) * 4
const smooth = x => (x = Math.min(1, Math.max(0, x)), x*x*(3 - 2*x))
const mix = (a, b, t) => a + (b-a)*t

// Each pair encloses the parts of a finger that cover a key. Source rows
// start at 375, then every 4 pixels. A missing row is clear of the hand.
const fingers = [
  [], // Pose 0 is the idle reference, never overwritten.
  [112,181, 115,184, 116,185, 118,186, 121,184, 122,179, 139,170],
  [113,180, 115,179, 117,174, 120,170, 124,165, 135,158],
  [117,160, 120,159, 124,155, 135,149],
  [119,132],
  [],
  [],
  [128,201, 130,203, 134,203, 136,203, 145,200, 162,196, 174,195, 177,190],
  [128,204, 132,204, 137,205, 139,205, 143,205, 153,203, 175,197, 178,197, 183,193],
  [126,202, 127,204, 132,204, 135,204, 139,204, 149,201, 172,197, 177,196, 180,193],
  [111,187, 116,190, 120,193, 123,194, 124,194, 127,193, 148,187, 168,186, 170,185],
  [110,186, 115,189, 117,191, 118,191, 120,191, 122,190, 151,185, 165,183, 167,182]
]

function contactBounds(pose, y) {
  const mask = fingers[pose]
  const row = Math.max(0, y - 375) / 4
  if (!mask.length || row >= mask.length/2) return [0,0,0]
  const a = 2 * Math.floor(row), b = Math.min(a+2, mask.length-2)
  const t = row - a/2
  return [mix(mask[a],mask[b],t), mix(mask[a+1],mask[b+1],t), smooth(mask.length/2-row)]
}

function blend(frame, plate, p, t) {
  if (t<=0) return
  if (t>=1) {
    frame.writeUInt32LE(plate.readUInt32LE(p), p)
    return
  }
  const alpha = mix(frame[p+3],plate[p+3],t)
  if (alpha>0) for (let c=0;c<3;c++) {
    frame[p+c] = Math.round(mix(frame[p+c],plate[p+c],t*plate[p+3]/alpha))
  }
  frame[p+3] = Math.round(alpha)
}

function clearEdge(y) {
  // Covered by the cuff or the exposed desk at every point in the stroke.
  if (y <= 375) return 107 + (y-375)*.80
  if (y <= 383) return y-268
  if (y <= 395) return 115 + .3*(y-383)
  return Math.min(164,118 + (y-395)*1.62)
}

function desk(frames) {
  // Use the original rest pose for the front row, pose 5 for uncovered keys
  // and poses 7 and 8 for the cuff seam where pose 5 has a transparent crack.
  const plate = Buffer.from(frames[0])
  for (let y=335; y<407; y++) for (let x=95; x<198; x++) {
    const newColumn=smooth((x-clearEdge(y))/6)
    const p = offset(x,y)
    // As the wrist moves right the underside of the cuff is exposed.
    // Fill it with fabric from pose 8 rather than the skin in the idle pose.
    const lining = smooth((x-95)/3)*smooth((117-x)/6)*smooth((y-335)/13)*smooth((375-y)/4)
    blend(plate, frames[8], p, lining)
    blend(plate, frames[5], p, newColumn*smooth((x-113)/12)*smooth((196-x)/11)*smooth((407-y)/6))
    const seam = newColumn*smooth((x-106)/8)*smooth((130-x)/9)*smooth((395-y)/7)*smooth((y-367)/8)
    blend(plate, frames[7], p, seam)
    blend(plate, frames[8], p, seam*smooth((y-377)/5))
  }
  return plate
}

// At these heights a row contains no other object to the left of the
// forearm. Use integrated alpha to locate its anti-aliased contour.
function cuff(frame,y) {
  let result=84
  for(let x=18;x<84;x++)result-=frame[offset(x,y)+3]/255
  return result
}

function register(frame, plate, pose) {
  for (let y=305; y<412; y++) {
    const anchor=smooth((y-305)/38)
    const contour=y<343?mix(cuff(frame,y),cuff(plate,y),anchor):0
    // The inside edge of the sleeve moves away from the keys during entry.
    const lift = smooth((y-362)/12) * smooth((383-y)/9)
    const stationary = clearEdge(y) + lift*(4+5*smooth(pose/4))
    const [left,right,extent] = contactBounds(pose,y)
    for (let x=0; x<221; x++) {
      const p=offset(x,y)
      const protect=extent*smooth((x-left+4)/4)*smooth((right+4-x)/4)
      const outer=anchor*smooth((Math.min(119,stationary+13)-x)/13)
      const keys=smooth((y-378)/6)*smooth((221-x)/10)
      const seam=smooth((y-366)/9)*smooth((135-x)/11)
      const amount=Math.max(outer,seam,keys)*(1-protect*smooth((x-stationary)/2))
      blend(frame,plate,p,amount)
      if (x<79 && y<343) frame[p+3]=Math.round(255*smooth((x-contour+1.6)/2.2))
      // The bib is behind the sleeve. No desktop can show through at this joint.
      if (x>=102 && x<130 && y>=367) frame[p+3]=Math.max(frame[p+3],253)
    }
  }
}

// The transparent gutter runs diagonally under the sleeve, then vertically
// along the keyboard. Cutting on this line keeps both antialiased outlines.
function anchorMouse(frame, rest) {
  for (let y=380; y<side; y++) {
    const x = Math.max(348, 364 - 2*(y-380))
    const p = offset(x,y)
    assert(!frame[p-1] || !rest[p+3], 'Mouse overlaps the sleeve or keyboard')
    rest.copy(frame, p, p, offset(0,y+1))
  }
}

export async function stabilizeTyping(sharp, source, dest) {
  const input = sharp(source, {animated:true})
  const {width,pageHeight,pages,delay,loop} = await input.metadata()
  assert.deepEqual([width,pageHeight,pages], [side,side,12])
  const data = await input.ensureAlpha().raw().toBuffer()
  const frames = Array.from({length:pages}, (_, i) => data.subarray(i*bytes, (i+1)*bytes))
  const plate = desk(frames)
  for (let i=1;i<pages;i++) {
    register(frames[i],plate,i)
    anchorMouse(frames[i],frames[0])
  }
  const raw={width,height:pageHeight*pages,channels:4,pageHeight}
  await sharp(data,{raw}).webp({lossless:true,effort:3,delay,loop}).toFile(dest)
  assert.equal((await sharp(dest).metadata()).pages,pages)
}
