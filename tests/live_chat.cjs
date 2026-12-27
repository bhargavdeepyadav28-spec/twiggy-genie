// Run with node tests/live_chat.cjs. No network or microphone access.
const fs=require("fs"),vm=require("vm"),assert=require("node:assert/strict");
let cards=[],starts=0,closes=0,update;
const state={view:"genie",token:"mock"};
const context={state, MutationObserver:class {observe(){}},
  document:{querySelector(){},querySelectorAll:()=>cards},
  watchOrder(id,cb){starts++;update=cb;return {close(){closes++}}}};
vm.runInNewContext(fs.readFileSync("frontend/assets/js/live-chat.js","utf8"),context);
const sync=context.syncGenieTracking;
const card=id=>({dataset:{orderId:id,stage:"PLACED"}});
cards=[card("A"),card("A"),card("B")];sync();sync();assert.equal(starts,2);
cards[2].dataset.stage="DELIVERED";sync();assert.equal(closes,1);
state.token=null;sync();assert.equal(closes,2);
update({id:"B"});
state.token="another";cards=[card("C")];sync();assert.equal(starts,3);
state.view="home";sync();assert.equal(closes,3);
console.log("PASS duplicate cards, completion, logout, stale update, navigation");
