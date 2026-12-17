// Generate only standalone flat garment references on the local ComfyUI server.
// Usage: node scripts/wardrobe_cloth.mjs <output directory> [id ...]
import {mkdir,writeFile} from 'node:fs/promises'
import {join,resolve} from 'node:path'
import {setTimeout as wait} from 'node:timers/promises'
const designs={
 piggy: 'a strawberry milk pink fluffy sherpa hoodie with hood folded down. The entire front features a large embossed pink piglet face applique, two dimensional round ears, two small dark chocolate embroidered oval eyes, and a protruding round darker pink pig snout with two nostrils. Sweet luxurious baby fashion. No strings or pockets',
 bear: 'a warm oatmeal ivory plush soft fabric crewneck pajama top, ribbed light caramel neck band. Printed repeat of evenly spaced little honey brown smiling teddy bear heads with round ears, little chocolate embroidered eyes and off-white muzzles covering the entire front and sleeves. Cozy and adorable',
 christmas: 'a cranberry red velvet hooded Christmas coat. A low, folded down hood, very fluffy ivory white faux fur trim around the neckline and sleeve cuffs, white fur piping vertically down the center, a large smiling gingerbread man cookie applique on the viewer RIGHT breast with two tiny red buttons. Only one applique, gingerbread man cookie is light brown felt with white piping and a cheerful smile',
 christmas_sweater: 'a dark forest green chunky cable knit crew neck Christmas sweater. Classic Fair Isle jacquard design. Ribbed green neckline. Horizontal rows of red and white snowflakes and Nordic geometric patterns, a central embroidered Christmas tree with gold star and red baubles. Heritage holiday knitwear with visible wool stitches',
 suit: 'an elegant classic single-breasted midnight navy wool suit blazer with notched lapels OVER a buttoned white pointed collar shirt and a perfectly knotted dark blue formal necktie with tiny diagonal satin stripes. Single small brass button at waist, a tiny ivory pocket square. Symmetrical, smartly pressed. Quality tailored suit',
 goga_king: 'a cream ivory heavy cotton oversized short sleeve t-shirt with a thick ribbed crew neck. Simple minimalist design. A tiny gold embroidered royal crown emblem above four large legible black Chinese characters "咕嘎大王" printed horizontally across chest, plain cotton everywhere else. Exact simple black print, no other writing'
}
const base='http://127.0.0.1:8188'
const get=async(path,options)=>{const r=await fetch(base+path,options);if(!r.ok)throw Error(await r.text());return r}
const json=async(path,opts)=>(await get(path,opts)).json()
const node=(class_type,inputs)=>({class_type,inputs})
const out=resolve(process.argv[2])
await mkdir(out,{recursive:true})
const ids=process.argv.slice(3)
let validated=false
for(const id of ids.length?ids:Object.keys(designs)){
 if (!Object.hasOwn(designs,id)) throw Error(id)
 const prompt='Ultra-detailed professional e-commerce product photograph of ONE garment only, the entire front of '+designs[id]+'. For a toddler. Strict straight-on front view of the shirt lying perfectly flat on a plain cool medium gray seamless background, camera directly overhead. Centered square composition. Both sleeves stretched out diagonally left and right, symmetric shoulders. Front clearly visible from neckline to hem, upper body only. The neckline is at the top center. Clothing fills the entire square, beautiful realistic material, diffuse studio light. No person, no hanger, no props, no mannequin, no labels, no watermarks.'
 const graph={
  '1':node('UNETLoader',{unet_name:'z_image_turbo_bf16.safetensors',weight_dtype:'default'}),
  '2':node('CLIPLoader',{clip_name:'qwen_3_4b.safetensors',type:'lumina2',device:'default'}),
  '3':node('VAELoader',{vae_name:'ae.safetensors'}),
  '4':node('CLIPTextEncode',{text:prompt,clip:['2',0]}),
  '5':node('ConditioningZeroOut',{conditioning:['4',0]}),
  '6':node('EmptySD3LatentImage',{width:832,height:832,batch_size:1}),
  '7':node('ModelSamplingAuraFlow',{model:['1',0],shift:3}),
  '8':node('KSampler',{seed:Number(process.env.CLOTH_SEED||1789321)+Object.keys(designs).indexOf(id),steps:9,cfg:1,sampler_name:'res_multistep',scheduler:'simple',denoise:1,model:['7',0],positive:['4',0],negative:['5',0],latent_image:['6',0]}),
  '9':node('VAEDecode',{samples:['8',0],vae:['3',0]}),
  '10':node('SaveImage',{filename_prefix:'gogapet_costumes/'+id,images:['9',0]})
 }
 if (!validated) {
   for(const {class_type:type,inputs}of Object.values(graph)){
    const n=(await json('/object_info/'+type))[type]
    if(!n)throw Error(type)
    for(const key of ['unet_name','clip_name','vae_name','sampler_name'])if(inputs[key]&&!n.input.required[key][0].includes(inputs[key]))throw Error(inputs[key])
   }
   validated=true
 }
 await writeFile(join(out,id+'.json'),JSON.stringify(graph,null,2))
 const {prompt_id:key}=await json('/prompt',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({prompt:graph,client_id:'gogapet-wardrobe'})})
 console.log('pending',id,key)
 let result
 for(let t=0;t<120;t++){
   await wait(5000)
   const job=(await json('/history/'+key))[key]
   if(!job)continue
   if (!job.status.completed)throw Error(JSON.stringify(job.status).slice(-600))
   result=job.outputs['10'].images[0];break
 }
 if(!result)throw Error('Check queue status '+key)
 const file=await get('/view?'+new URLSearchParams(result))
 await writeFile(join(out,id+'.png'),Buffer.from(await file.arrayBuffer()))
 console.log('ready',id)
}
