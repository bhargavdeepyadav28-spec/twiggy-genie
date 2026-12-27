const {chromium}=require('playwright'), assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch(process.env.CHROME_PATH?{executablePath:process.env.CHROME_PATH}:{channel:'chrome'});
 const base='http://127.0.0.1:18659';
 try{
 for(const width of [820,390,1366]){
 const p=await browser.newPage({viewport:{width,height:844}});
 const errors=[]; p.on('pageerror',e=>errors.push(e.message));
 p.setDefaultTimeout(7000);
 await p.addInitScript(()=>{window.SpeechRecognition=class{start(){window.fake=this} abort(){this.onend?.()}}});
 const {token}=await(await p.request.post(base+'/api/eval/token',{data:{city:'Hyderabad',diet:'veg',budget:1999}})).json();
 assert.ok(token);
 await p.goto(base);
 await p.evaluate(t=>sessionStorage.setItem('twiggy_token',t),token);
 await p.reload();await p.waitForTimeout(800);await p.goto(base+'/#genie');
 const say=msg=>p.evaluate(transcript=>window.fake.onresult({results:[[{transcript}]]}),msg);
 await p.click('#voice-mic-btn');await say('naku');
 await p.evaluate(()=>{window.old=window.fake;window.old.onend()});
 await p.waitForFunction(()=>window.old!==window.fake);
 await say('dosa kavali');
 await p.evaluate(()=>window.old.onresult({results:[[{transcript:'obsolete'}]]}));
 await p.click('[data-v=stop]');await say('late event');
 assert.equal(await p.inputValue('#chat-input'),'naku dosa kavali');
 await p.click('#voice-mic-btn');await say('mistake');await p.click('[data-v=cancel]');
 assert.equal(await p.inputValue('#chat-input'),'naku dosa kavali');
 assert.equal(await p.locator('.chat-card').count(),0);
 await p.click('#voice-mic-btn');await say('wrong');await p.fill('#chat-input','naku dosa kavali');
 await say('late');assert.equal(await p.inputValue('#chat-input'),'naku dosa kavali');
 await p.click('#chat-send-btn');await p.waitForSelector('.chat-card');await p.waitForTimeout(450);
 await p.locator('.chat-card').first().scrollIntoViewIfNeeded();
 assert.equal(await p.locator('.chat-card [data-add]').first().textContent(),'Add to Cart');
 assert.equal(await p.locator('.chat-card [data-now]').first().textContent(),'Order Now');
 assert.deepEqual(await p.locator('.quick-replies button').allTextContents(),['Which is cheapest','Which is fastest','Show me something else']);
 if(process.env.SHOTS)await p.screenshot({path:process.env.SHOTS+'/voice-'+width+'.png'});
 assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 assert.deepEqual(errors,[]);console.log(width,'mock speech Done, late result, Cancel, Send, dosa cards OK');await p.close();
 }
 }finally{await browser.close()}
})()
