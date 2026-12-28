/* Run only local Studio previews, in an offline browser context. No network, no saved profile. */
const fs = require("node:fs");
const { resolve, join } = require("node:path");
const { pathToFileURL } = require("node:url");
const { createRequire } = require("node:module");
const assert = require("node:assert/strict");
const { chromium } = createRequire(resolve("package.json"))("playwright");
const job = JSON.parse(fs.readFileSync(0, "utf8"));

async function settle(frame) {
  await frame.evaluate(async () => {
    await document.fonts.ready;
    await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
  });
}

async function readFrame(frame) {
  return frame.evaluate(() => {
    const issues = [];
    for (const el of document.querySelectorAll("svg text")) {
      if (!el.checkVisibility({opacityProperty:true, visibilityProperty:true})) continue;
      const b = el.getBoundingClientRect(), a = el.ownerSVGElement.getBoundingClientRect();
      if (b.width && b.height && (b.left < a.left-3 || b.right > a.right+3 ||
          b.top < a.top-3 || b.bottom > a.bottom+3)) issues.push(el.textContent.trim().slice(0,80));
    }
    return { width:innerWidth, overflow:document.documentElement.scrollWidth > innerWidth+2,
      clipped:[...new Set(issues)].slice(0,10), text:document.body.innerText.trim().slice(0,700) };
  });
}

async function sweep(frame, checkpoints = []) {
  const results = [];
  for (const slider of await frame.locator('input[type="range"]').all()) {
    if (!await slider.isVisible() || !await slider.isEnabled()) continue;
    const {min,max,step,initial,label} = await slider.evaluate(el => ({
      min:+el.min, max:+(el.max||100), step:+el.step||1, initial:el.valueAsNumber,
      label:el.getAttribute("aria-label")||el.name
    }));
    const count = Math.round((max-min)/step);
    const simple = await frame.locator('.reading output').count() > 0;
    const ticks = count <= (simple ? 256 : 32) ?
      Array.from({length:count+1}, (_,i) => min+i*step) :
      [min,min+Math.round(count/4)*step,min+Math.round(count/2)*step,min+Math.round(3*count/4)*step,max];
    if (min<=0 && 0<=max) ticks.push(0);
    ticks.push(initial,...checkpoints.map(pair=>pair[0]));
    const values = [...new Set(ticks.map(x => +x.toPrecision(12)))].sort((a,b)=>a-b);
    const rows = await slider.evaluate(async (el, {values,simple}) => {
      const result = [], setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,"value").set;
      for (const x of values) {
        setter.call(el,String(x));
        el.dispatchEvent(new Event("input",{bubbles:true}));
        el.dispatchEvent(new Event("change",{bubbles:true}));
        if (!simple) await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
        const out = [...document.querySelectorAll("output")].map(v=>v.innerText.trim());
        const resultText = out.length ? out : [document.body.innerText.slice(0,540)];
        result.push([el.valueAsNumber,resultText]);
      }
      return result;
    },{values,simple});
    assert(rows.every(([,fields])=>fields.every(v=>!/(?:^|\s)(NaN|undefined|[+-]?Infinity)(?:$|\s)/.test(v))),
      "Invalid readout: "+label);
    if (simple) assert(new Set(rows.map(([,out])=>JSON.stringify(out))).size>1,
      "参数拖动没有可见输出变化 "+label);
    const reset = frame.getByRole("button",{name:/^(?:复位|重置|Reset|Réinitialiser)(?:\s*[\/／]\s*(?:复位|重置|Reset|Réinitialiser)){0,2}$/i});
    let tested=false;
    if (await reset.count()===1 && await reset.isVisible()) {
      await slider.press(initial===min?"End":"Home");
      await settle(frame);
      const changed=+(await slider.inputValue());
      await reset.click();
      await settle(frame);
      assert.equal(+(await slider.inputValue()),initial,"reset "+label);
      tested=changed!==initial;
      if (simple) assert(tested,"slider could not leave initial value");
    } else {
      await slider.evaluate((el,v)=>{
        Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,"value").set.call(el,String(v));
        el.dispatchEvent(new Event("input",{bubbles:true}));
        el.dispatchEvent(new Event("change",{bubbles:true}));
      },initial);
    }
    for (const [input, expected] of checkpoints) {
      const match=rows.find(([x])=>Math.abs(x-input)<1e-8);
      assert(match,"Missing test input "+input);
      const values=match[1].map(v=>v==="—"?null:Number(v));
      assert.deepEqual(values, expected, label+" "+input+" got "+JSON.stringify(values)+" expected "+JSON.stringify(expected));
    }
    results.push({label,initial,reset:tested,samples:rows,verified:checkpoints.length,
      exhaustive:count<=(simple?256:32) && new Set(rows.map(v=>v[0])).size===count+1});
  }
  if(checkpoints.length)assert.equal(results.length,1,"Missing parameter for check");
  return results;
}

async function verify(page) {
  const failures=[];
  page.on("pageerror",e=>failures.push(e.message.slice(0,250)));
  page.setDefaultTimeout(8000);
  const url=pathToFileURL(job.path).href;
  await page.route("**/*",route=>route.request().url()===url?route.continue():route.abort());
  await page.goto(url);
  await settle(page);
  await page.waitForTimeout(350);
  const report = await page.evaluate(() => {
    const exchanges=[...document.querySelectorAll('aside section.exchange')];
    return {
      formulas:document.querySelectorAll('.katex').length,
      errors:document.querySelectorAll('.katex-error').length,
      images:[...document.querySelectorAll('article img')].map(i=>i.complete && i.naturalWidth>0),
      turns:exchanges.map(row=>{
        const [u,a]=row.children;
        const btn=a.querySelector('button.locate');
        const copy=u.cloneNode(true);
        copy.querySelector("span:first-child")?.remove();
        return [row.dataset.teaching,u.dataset.role,a.dataset.role,
          copy.innerText.trim()||copy.textContent.trim(),btn?Number(btn.dataset.to):null,
          a.textContent.trim().length];
      })
    };
  });
  assert.equal(report.errors,0,"KaTeX failed");
  assert(report.images.every(Boolean),"Image not rendered");
  if (job.turns) {
    assert.equal(report.turns.length,job.turns.length,"Missing classroom exchanges");
    for (const [i,[kind,user,teacher,request,target,len]] of report.turns.entries()) {
      const expected=job.turns[i];
      assert.deepEqual([kind,user,teacher,target],[expected.kind,"user","assistant",expected.target],
        "Role or board location "+(i+1));
      if(kind!=="followup") assert.equal(request,expected.ask,"Navigation "+(i+1));
      assert(request && len>0,"Empty turn "+(i+1));
    }
    assert.equal(report.formulas,job.formulas,"Rendered formula count");
    const buttons=page.locator('aside button.locate');
    assert.equal(await buttons.count(),job.turns.length-1);
    for (const b of await buttons.all()) {
      await b.click();
      assert(await b.evaluate(el=>{
        const doc=document.querySelector('article'),i=Number(el.dataset.to);
        const h=i<0?doc.firstElementChild:doc.querySelectorAll(':scope > :is(h1,h2,h3,h4,h5,h6)')[i];
        if(!h?.hasAttribute("data-reading"))return false;
        const bounds=h.getBoundingClientRect();
        return bounds.top<innerHeight && bounds.bottom>0;
      }),"Unreachable board heading");
    }
    report.locations=await buttons.count();
  }
  report.turns=report.turns.length;
  report.views=[];
  for (const width of job.narrow ? [1440,390] : [1440]) {
    await page.setViewportSize({width,height:980});
    await settle(page);
    const view={width,frames:[]};
    const frames=page.locator("article iframe");
    if (Number.isInteger(job.frameCount)) assert.equal(await frames.count(),job.frameCount,"Missing interactive block");
    for (const [i,el] of (await frames.all()).entries()) {
      await el.scrollIntoViewIfNeeded();
      let f=await (await el.elementHandle()).contentFrame();
      while(f.childFrames().length===1) f=f.childFrames()[0];
      await settle(f);
      await page.waitForTimeout(300);
      const frame=await readFrame(f);
      if(job.shots) await el.screenshot({path:join(job.shots,"figure-"+(i+1)+"-"+width+".png")});
      if(width===1440) frame.sliders=await sweep(f,job.checkpoints?.[i]);
      view.frames.push(frame);
    }
    view.overflow=await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+2);
    report.views.push(view);
  }
  if (job.shots) {
    await page.setViewportSize({width:1440,height:980});
    await page.evaluate(()=>{scrollTo(0,0); for(const el of document.querySelectorAll("aside,article"))el.scrollTop=0;});
    await settle(page);
    await page.screenshot({path:join(job.shots,"start.png")});
  }
  assert.equal(failures.length,0,failures.join(" | "));
  return report;
}

(async()=>{
  const browser=await chromium.launch(process.env.OPENCLASS_TEST_CHROME_CHANNEL==="chrome" ? {channel:"chrome"}:{});
  try {
    const context=await browser.newContext({offline:true,viewport:{width:1440,height:980}});
    const page=await context.newPage();
    const data=job.probe?{browser:browser.version(),offline:true}:await verify(page);
    await context.close();
    process.stdout.write(JSON.stringify(data));
  } finally {await browser.close();}
})().catch(e=>{process.stderr.write(String(e.stack||e));process.exitCode=1;});
