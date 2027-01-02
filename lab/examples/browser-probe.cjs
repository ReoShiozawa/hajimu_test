// Optional dev-only adapter; uses a fresh headless profile, blocks every
// non-fixture URL. No access to the user's browser login or personal tabs.
const {readFileSync}=require('node:fs');
const {createHash}=require('node:crypto');
const {execFileSync}=require('node:child_process');
async function main(){
  const {chromium}=require(process.env.PLAYWRIGHT_CORE || 'playwright-core');
  const {seed}=JSON.parse(readFileSync(0,'utf8'));
  const html=readFileSync(process.argv[2],'utf8'), mod=readFileSync(process.argv[3],'utf8');
  const browser=await chromium.launch({headless:true,...(process.env.CHROME_BIN?{executablePath:process.env.CHROME_BIN}:{})});
  try{
    const context=await browser.newContext({viewport:{width:1024,height:700},serviceWorkers:'block'});
    const page=await context.newPage(), errors=[];
    page.on('pageerror',e=>errors.push(e.message));
    await page.route('**/*',route=>{
      const url=new URL(route.request().url());
      if(url.origin!=='https://fixture.example.test')return route.abort();
      if(url.pathname==='/')return route.fulfill({contentType:'text/html',body:html});
      if(url.pathname==='/kernels.mjs')return route.fulfill({contentType:'text/javascript',body:mod});
      return route.fulfill({status:404,body:'Not found'});
    });
    await page.goto('https://fixture.example.test/?seed='+seed);
    await page.waitForFunction(()=>window.ready===true);
    const session=await browser.newBrowserCDPSession();
    function sumCpu(ps){return ps.reduce((a,p)=>a+p.cpuTime,0)}
    const before=(await session.send('SystemInfo.getProcessInfo')).processInfo;
    for(let i=0;i<9;i++){
      await page.getByRole('button').click();
      await page.waitForFunction(n=>window.samples.length===n,i+1);
    }
    const rows=await page.evaluate(()=>window.samples);
    if(errors.length||rows.some(r=>!r.trusted||r.count<=0||r.rect[1]<=0)) throw Error('incomplete browser actions');
    const after=(await session.send('SystemInfo.getProcessInfo')).processInfo;
    const same=new Set(before.map(p=>p.id));const end=new Set(after.map(p=>p.id));
    const cpuNs=(sumCpu(after.filter(p=>same.has(p.id)))-sumCpu(before.filter(p=>end.has(p.id))))*1e9;
    // Snapshot RSS sum is not process-tree peak or unique physical memory.
    const ids=after.map(p=>p.id).filter(Number.isSafeInteger);
    const rssKiB=execFileSync('ps',['-o','rss=','-p',ids.join(',')],{encoding:'utf8'})
           .trim().split(/\s+/).map(Number).reduce((a,b)=>a+b,0);
    const check=createHash('sha256').update(JSON.stringify(rows.map(r=>[r.count,r.rect]))).digest('hex');
    const first=rows[0], warm=rows.slice(1);
    console.log(JSON.stringify({check,metrics:{
      'cold.inputToLayoutNs':[first.layoutNs],'cold.inputToNextRafNs':[first.nextRafNs],
      'warm.inputToLayoutNs':warm.map(r=>r.layoutNs),'warm.inputToNextRafNs':warm.map(r=>r.nextRafNs),
      'browser.cdpMatchedCpuNs':[cpuNs],'browser.sampleRssBytes':[rssKiB*1024]
    }}));
  }finally{await browser.close()}
}
main().catch(e=>{console.error(e.message);process.exitCode=1});
