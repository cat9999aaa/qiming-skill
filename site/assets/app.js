document.addEventListener("click", async (event) => {
  const button = event.target.closest("[data-copy]");
  if (!button) return;
  const text = button.getAttribute("data-copy");
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    const field = document.createElement("textarea");
    field.value = text;
    field.style.position = "fixed";
    field.style.opacity = "0";
    document.body.append(field);
    field.select();
    const copied = document.execCommand("copy");
    field.remove();
    if (!copied) return;
  }
  const label = button.querySelector("span:last-child");
  label.textContent = button.getAttribute("data-copied-label");
  button.setAttribute("aria-label", button.getAttribute("data-copied-label"));
  window.setTimeout(() => {
    label.textContent = button.getAttribute("data-default-label");
    button.setAttribute("aria-label", button.getAttribute("data-default-label"));
  }, 2200);
});

const articleToc = document.querySelector(".guide-toc");
if (articleToc && window.matchMedia("(max-width: 900px)").matches) {
  articleToc.open = false;
}

/* Product exhibits. They are deterministic, public examples, not live model calls. */
for (const list of document.querySelectorAll('.install__tabs[role="tablist"]')) {
  const tabs = Array.from(list.querySelectorAll('[role="tab"]'));
  function select(active) {
    for (const tab of tabs) {
      tab.tabIndex = tab === active ? 0 : -1;
      tab.setAttribute('aria-selected', String(tab === active));
      document.getElementById(tab.getAttribute('aria-controls')).hidden = tab !== active;
    }
  }
  tabs.forEach((tab, index) => {
    tab.addEventListener('click', () => select(tab));
    tab.addEventListener('keydown', event => {
      const target = {
        ArrowLeft: (index + tabs.length - 1) % tabs.length,
        ArrowRight: (index + 1) % tabs.length,
        Home: 0,
        End: tabs.length - 1
      }[event.key];
      if (!Number.isInteger(target)) return;
      event.preventDefault();
      select(tabs[target]);
      tabs[target].focus();
    });
  });
}
for(const area of document.querySelectorAll('[data-demo]')){
 const d=JSON.parse(area.dataset.labels), input=area.querySelector('[data-input]'), output=area.querySelector('[data-output]'), status=area.querySelector('[data-status]');
 const sample=['README.md: project scope','AGENTS.md: run unit tests','README.md: project scope','AGENTS.md: run unit tests','TASKS.md: next action'];
 const distinct=[...new Set(sample)], bytes=lines=>new TextEncoder().encode(lines.join('\n')).length;
 const failures=[
 { task:'parse',model:'model-a',fingerprint:'parse-missing-field',kind:'reasoning_error',progress:false },
 { task:'parse',model:'model-a',fingerprint:'parse-missing-field',kind:'reasoning_error',progress:false }
 ];
 function nextModel(events,available){if(events.length<2)return null;const a=events.at(-2),b=events.at(-1);return ['task','model','fingerprint','kind','progress'].every(key=>a[key]===b[key])&&b.kind==='reasoning_error'&&b.progress===false? available.find(m=>m!==b.model)||null:null}
 let step=1,timer=null;const end=area.dataset.demo==='qiming'?sample.length:4;
 function render(){
  if(area.dataset.demo==='qiming'){
   const lines=sample.slice(0,step),unique=[...new Set(lines)];
   input.textContent=sample.map((x,i)=>(i<step?'✓ ':'· ')+x).join('\n');
   output.textContent=unique.join('\n')||'…';
   status.textContent=step?d.dedup+' '+bytes(lines)+' → '+bytes(unique)+' '+d.bytes:'';
  }else{
   input.textContent=failures.slice(0,Math.min(step,2)).map((event,i)=>'#'+(i+1)+' '+event.model+' / '+event.fingerprint+' / progress=false').join('\n')||'…';
   const recommendation=nextModel(failures.slice(0,Math.min(step,2)),['model-a','model-b']);
   output.textContent=step===0?'…':step===1?d.retry:step>=2&&recommendation?d.recommend+(step===4?'\n\n'+d.verify:''):'…';
   status.textContent=step===end?d.done:'';
  }
  const track=area.querySelector('[data-track]');
  track.replaceChildren();
  for(let i=0;i<end;i++){
   const node=document.createElement('i');node.className='rd-node';node.classList.toggle('active',i<step);
   if(area.dataset.demo==='qiming'&&i<step&&sample.indexOf(sample[i])!==i)node.classList.add('duplicate');
   if(area.dataset.demo==='reforge'&&i<step&&i<2)node.classList.add('failed');
   if(area.dataset.demo==='reforge'&&i<step&&i>=2)node.classList.add('alternative');
   node.textContent=String(i+1).padStart(2,'0');track.append(node);
  }
  area.dataset.step=step;area.querySelector('[data-action="play"]').setAttribute('aria-pressed',String(!!timer));area.querySelector('[data-action="pause"]').setAttribute('aria-pressed',String(!timer));
 }
 function pause(){if(timer){clearInterval(timer);timer=null;}render();}
 function next(){if(step<end)step++;if(step===end)pause();else render();}
 function play(){pause();if(step>=end)step=0;if(window.matchMedia('(prefers-reduced-motion: reduce)').matches){step=end;render();return;}timer=setInterval(next,620);render();}
 area.addEventListener('click',event=>{const action=event.target.closest('[data-action]')?.dataset.action;if(action==='play')play();if(action==='pause')pause();if(action==='next'){pause();next()}if(action==='replay'){pause();step=0;play()}});
 render();
}
