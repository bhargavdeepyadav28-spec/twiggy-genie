const {chromium}=require('playwright'),assert=require('node:assert/strict');
(async()=>{
const b=await chromium.launch(process.env.CHROME_PATH?{executablePath:process.env.CHROME_PATH}:{channel:'chrome'});
try{
const base='http://127.0.0.1:18659',p=await b.newPage();
const {token}=await(await p.request.post(base+'/api/eval/token',{data:{city:'Hyderabad'}})).json();
await p.addInitScript(t=>{sessionStorage.setItem('twiggy_token',t);navigator.geolocation.getCurrentPosition=cb=>window.fix=cb},token);
await p.route('**/api/location/reverse-geocode',r=>r.fulfill({json:{supported:true,area:'GPS street',city:'Hyderabad',lat:17.4,lng:78.4}}));
await p.goto(base+'/#addresses');
await p.waitForTimeout(1500);
for(const width of [360,768,1366]){
 await p.setViewportSize({width,height:844});
 for(const edited of [false,true]){
 await p.click('#addr-use-gps-btn');
 if(edited)await p.fill('#addr-street','Manual lane');
 await p.evaluate(()=>window.fix({coords:{latitude:17.4,longitude:78.4,accuracy:20}}));
 await p.waitForTimeout(600);
 assert.equal(await p.inputValue('#addr-street'),edited?'Manual lane':'GPS street');
 }
 console.log(width,'GPS fill and late reply after manual edit passed');
}
}finally{await b.close()}
})()
