const {chromium}=require("playwright");
(async()=>{
  const browser=await chromium.launch({...(process.env.CHROME_PATH?{executablePath:process.env.CHROME_PATH}:{channel:"chrome"}),headless:true});
  try {
    for(const width of [1366,390]){
      const p=await browser.newPage({viewport:{width,height:844},isMobile:width<600,hasTouch:width<600});
      const errors=[];
      p.on("pageerror",ex=>errors.push(ex.message));
      const base="http://127.0.0.1:18654/";
      await p.goto(base);
      await p.waitForSelector("article.rest-card");
      await p.locator("article.rest-card").first().click();
      await p.click("#close-menu-btn");
      await p.click("#open-cart-btn");
      await p.click("#close-auth-btn");
      for(const view of ["explore","orders","genie","help","developer","profile","addresses","preferences"]){
        await p.goto(base+"#"+view);
        await p.waitForSelector("#view-"+view+".active");
        await p.click("#page-back");
        await p.waitForSelector("#view-home.active");
        console.log(width,view,"Back to home");
      }
      if(errors.length) throw Error(errors.join(" "));
      await p.close();
    }
  } finally {await browser.close()}
})().catch(e=>{console.error(e.message);process.exitCode=1});
