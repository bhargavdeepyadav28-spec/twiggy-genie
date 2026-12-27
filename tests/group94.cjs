const {chromium}=require('playwright'),assert=require('node:assert/strict');
(async()=>{
 const base='http://127.0.0.1:18659';
 const b=await chromium.launch(process.env.CHROME_PATH?{executablePath:process.env.CHROME_PATH}:{channel:'chrome'});
 const errors=[];
 try{
 const pages=await Promise.all([1440,820,390].map(async(width,i)=>{
 const p=await b.newPage({viewport:{width,height:900}});
 p.setDefaultTimeout(18000);p.on('pageerror',e=>errors.push(e.message));
 const {token}=await(await p.request.post(base+'/api/eval/token',{data:{name:['Host','Two','Three'][i],city:'Hyderabad',diet:'veg',budget:1999}})).json();
 assert.ok(token);
 await p.addInitScript(t=>sessionStorage.setItem('twiggy_token',t),token);
 await p.goto(base);await p.waitForSelector('.quick-grid');await p.waitForTimeout(1500);
 return p;
 }));
 const [p,...guests]=pages;
 for(const [i,q] of pages.entries()){
 await q.click('.quick-grid [data-go] >> nth='+i);await q.waitForSelector('#view-genie.active');
 await q.waitForTimeout(2000);await q.goto(base+'/#home');await q.waitForSelector('.quick-grid');
 await q.click('.quick-grid [data-friends]');await q.waitForSelector('#join-group-code');
 }
 console.log('all four tiles clicked, empty cart join visible');
 await p.click('#friends-start');await p.waitForSelector('#view-explore.active');
 await p.goto(base+'/#home');await p.click('[data-cat-idx="0"]');
 await p.locator('#explore-results [data-add-dish]').first().click();
 await p.waitForFunction(()=>document.getElementById('cart-badge').textContent==='1');
 await p.goto(base+'/#home');await p.click('.quick-grid [data-friends]');
 await p.click('#friends-start');await p.waitForSelector('#group-add-item-btn');
 const code=(await p.innerText('#group-modal-sub')).match(/Code (\w{8})/)[1];
 for(const q of guests){
 await q.fill('#join-group-code',code);await q.click('#join-group-btn');await q.click('#group-modal-body button');
 await q.waitForSelector('#group-add-item-btn');
 const added=q.waitForResponse(r=>r.request().method()==='POST'&&r.url().endsWith('/items'));
 await q.click('#group-add-item-btn');assert.ok((await added).ok());
 }
 console.log('two guests joined and added');
 await p.waitForFunction(()=>document.querySelectorAll('#group-split [data-item]').length>=4);
 await p.click('#group-import-btn');await p.waitForFunction(()=>document.getElementById('cart-badge').textContent==='3');
 await p.click('#cart-preview-btn');await p.click('#cart-place-order-btn');
 await p.waitForSelector('[data-track-order-id]');
 console.log('host ordered');
 for(const q of guests){await q.waitForSelector('.shared-status progress');assert.ok(await q.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))}
 assert.deepEqual(errors,[]);console.log('shared tracking visible to both guests');
 }finally{await b.close()}
})()
