// Offline release test only. Run on a disposable machine with Edge/Chromium
// sandboxing enabled. Never grant a model output file or network access.
'use strict';
const {chromium} = require('playwright');
const fs = require('node:fs'), path = require('node:path'), crypto = require('node:crypto');
const dir = path.resolve(process.argv[2]);
const hash = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
const policy = "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; connect-src 'none'; base-uri 'none'; form-action 'none'";
const times = Array.from({length:8}, (_,i)=>i/2);
const wrapper = (html, freeze) => '<!doctype html><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="'+policy+'">'+(freeze?'<script>window.requestAnimationFrame=()=>0;<\/script>':'')+html;
async function render(browser, name) {
  if (!/^[A-Za-z0-9_-]+$/.test(name)) throw new Error('Use opaque IDs');
  const base=path.join(dir,name), file=path.join(base,'raw.html');
  const result={browser:browser.version(),times,errors:[],frames:[],viewport:[960,540]};
  const ctx=await browser.newContext({viewport:{width:960,height:540},deviceScaleFactor:1,offline:true,serviceWorkers:'block',acceptDownloads:false});
  await ctx.route('**/*',route=>route.abort());
  ctx.setDefaultTimeout(6000);
  try {
    const raw=fs.readFileSync(file);
    if (raw.length>512000) throw Error('oversized');
    result.sha256=hash(raw);
    const html=raw.toString('utf8');
    const page=await ctx.newPage();
    page.on('pageerror', e=>result.errors.push(e.message.slice(0,160)));
    page.on('console', msg=>{
      if (msg.type()==='error' && result.errors.length<10) result.errors.push(msg.text().slice(0,160));
    });
    page.on('dialog', d=>d.dismiss());
    // Keep the result in a sandboxed, opaque-origin subframe.
    const load=async fixed=>{
      const doc=wrapper(html,fixed);
      const safe=doc.replaceAll('&','&amp;').replaceAll('"','&quot;').replaceAll('<','&lt;');
      await page.goto("data:text/html;charset=utf-8,"+encodeURIComponent('<body style="margin:0"><iframe style="border:0;display:block;width:100vw;height:100vh" sandbox="allow-scripts" srcdoc="'+safe+'"></iframe></body>'),{waitUntil:'load'});
      return page.frames()[1];
    };
    let frame=await load(false);
    await page.waitForTimeout(120);
    const start=hash(await page.screenshot());
    await page.waitForTimeout(240);
    result.autoplay=start!==hash(await page.screenshot());
    frame=await load(true);
    result.api=await frame.evaluate(()=>typeof window.drawFrame==='function' && !!document.querySelector('svg'));
    result.invalidGeometry=0;
    if(!result.api) throw Error('drawFrame or SVG missing');
    const draw=async t=>{
      result.invalidGeometry+=await frame.evaluate(t=>{
        window.drawFrame(t);
        const nodes=[...document.querySelectorAll('svg,svg [transform]')];
        return nodes.filter(n=>{
          const m=n.getScreenCTM?.();
          return m && ![m.a,m.b,m.c,m.d,m.e,m.f].every(Number.isFinite);
        }).length;
      },t);
    };
    let first,last;
    for (const [i,t] of [...times,4].entries()){
      await draw(t);
      // Allow the compositor of the sandboxed frame to present the new pose.
      await page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>requestAnimationFrame(()=>done())))));
      const b=await page.screenshot({type:'png'});
      if(!i)first=b;
      if(t===4){last=b;result.seam_equal=b.equals(first);}
      else{
        fs.writeFileSync(path.join(base,'frame-'+i+'.png'),b);
        result.frames.push(hash(b));
      }
    }
    result.unique=new Set(result.frames).size;
    const images=times.map((_,i)=>fs.readFileSync(path.join(base,'frame-'+i+'.png')).toString('base64'));
    const sheet=await ctx.newPage();
    await sheet.setViewportSize({width:1600,height:900});
    await sheet.goto("data:text/html;charset=utf-8,<body style='margin:0;background:white;display:grid;grid-template-columns:800px 800px'>");
    for (let k=0;k<2;k++){
      await sheet.evaluate(async frames=>{
        document.body.replaceChildren();
        await Promise.all(frames.map(s=>{const img=document.createElement("img");img.width=800;img.height=450;img.src="data:image/png;base64,"+s;document.body.append(img);return img.decode()}));
      },images.slice(4*k,4*k+4));
      await sheet.screenshot({path:path.join(base,'sheet-'+k+'.png')});
    }
    // Equal visual states may differ in rasterization. Keep exact equality
    // and a continuous pixel metric, neither is an independent motion score.
    result.seam_mae=await sheet.evaluate(async pair=>{
      const c=document.createElement("canvas");c.width=960;c.height=540;
      const context=c.getContext("2d",{willReadFrequently:true});
      const arrays=[];
      for (const src of pair){
        const img=new Image();img.src="data:image/png;base64,"+src;
        await img.decode();context.drawImage(img,0,0);arrays.push(context.getImageData(0,0,960,540).data);
      }
      let sum=0;
      for(let i=0;i<arrays[0].length;i++) if(i%4!==3) sum+=Math.abs(arrays[0][i]-arrays[1][i]);
      return sum/(960*540*3);
    },[first.toString("base64"),last.toString("base64")]);
    await sheet.close();
    // Synchronous draw timing excludes GPU/paint, do not label it FPS.
    result.draw_ms=await frame.evaluate(()=>{
      const t=performance.now();
      for(let i=0;i<240;i++)window.drawFrame(i/60);
      return (performance.now()-t)/240;
    });
  } catch(e) {result.errors.push(e.message.slice(0,180));}
  finally {await ctx.close();}
  result.ok=!!(result.api && !result.invalidGeometry && result.autoplay && result.frames.length===8 && result.unique>1 && result.errors.length===0);
  fs.writeFileSync(path.join(base,'render.json'),JSON.stringify(result,null,2));
  console.log(name,result.ok,result.unique,result.seam_equal,result.errors.length);
}
(async()=>{
  const browser=await chromium.launch({executablePath:process.env.EDGE||undefined,headless:true,chromiumSandbox:true,args:['--disable-gpu','--no-first-run','--disable-extensions']});
  try {for(const id of process.argv.slice(3)) await render(browser,id);}
  finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
