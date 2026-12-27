const fs=require("node:fs"),assert=require("node:assert/strict");
const src=["core","navigation","auth","home","search","restaurants","cart-checkout","genie","orders","profile","groups","location"].map(n=>fs.readFileSync(`frontend/assets/js/${n}.js`,"utf8")).join("");
let click,view,mode;
const section=src.slice(src.indexOf("  function missingOrder"),src.indexOf("  function renderPreviewCardHtml"));
const render=new Function("document","switchView","setExploreMode","resetFilterState","$","renderSimpleMarkdown",section+";return renderGenieAnswer")({addEventListener:(name,fn)=>click=fn},v=>view=v,m=>mode=m,()=>{},()=>({}),t=>t);
for(const order_id of [null,"ORD-123"]){
 const events=[{tool:"track_order",args:{order_id},result:{ok:false,error_code:"ORDER_NOT_FOUND"}}];
 const html=render("raw message",events,null);
 assert.ok(html.includes(order_id?"Order not found":"No orders yet"));
 assert.doesNotMatch(html,/track_order|ORDER_NOT_FOUND|raw message|order_id/);
 click({target:{closest:()=>({dataset:{orderGuide:html.match(/data-order-guide="(\w+)"/)[1]}})}});
 assert.equal(view,order_id?"orders":"explore");
 if(!order_id)assert.equal(mode,"dishes");
}
const trace=render("Review",[{"tool":"preview_order",args:{token:"private"},result:{confirmation_id:"private"}}],{});
assert.match(trace,/Checkout review/);assert.doesNotMatch(trace,/private/);
assert.match(src,/data-add>Add to Cart/);
console.log("Empty state, missing ID, both actions, privacy and English controls passed");
