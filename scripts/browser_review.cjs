const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');
const root = path.resolve(__dirname, '..');
const localAxe = path.join(root, 'build', 'axe.min.js');
const axePath = fs.existsSync(localAxe) ? localAxe : require.resolve('axe-core/axe.min.js');
(async () => {
 const browser = await chromium.launch({headless:true, ...(process.env.BROWSER_CHANNEL ? {channel:process.env.BROWSER_CHANNEL} : {})});
 const page = await browser.newPage({viewport:{width:1440,height:1100},bypassCSP:true});
 const errors=[]; page.on('pageerror', e=>errors.push(e.message));
 await page.goto('http://127.0.0.1:8188');
 await page.getByText('Doprecyzowanie włączone').waitFor();
 await page.locator('#message').fill('Zarezerwuj B202'); await page.locator('#send').click();
 await page.getByText('Informacja: Na jaki dzień?',{exact:false}).waitFor();
 await page.locator('#message').fill('2028-07-17 o 10:00 na 60 minut'); await page.locator('#send').click();
 await page.getByText('Potwierdź „tak”',{exact:false}).waitFor();
 await page.locator('#message').fill('Tak'); await page.locator('#send').click();
 await page.getByText('Utworzono rezerwację',{exact:false}).waitFor();
 await page.screenshot({path:path.join(root,'reports','ui-chat.png'),fullPage:true});
 const audit=[];
 for(const name of ['chat','experiment','guide']) {
   await page.locator(`[data-page="${name}"]`).click();
   if(name==='experiment') await page.locator('#cases .case').first().waitFor();
   await page.screenshot({path:path.join(root,'reports',`ui-${name}.png`),fullPage:name!=='experiment'});
   {
     await page.addScriptTag({path:axePath});
     const result=await page.evaluate(async()=>await axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21aa','wcag22aa']}}));
     audit.push({page:name,violations:result.violations,incomplete:result.incomplete.map(x=>({id:x.id,description:x.description})),passes:result.passes.length});
   }
 }
 await page.locator('[data-page="chat"]').click();
 await page.setViewportSize({width:390,height:844});
 await page.screenshot({path:path.join(root,'reports','ui-mobile.png'),fullPage:true});
 const overflow=await page.evaluate(()=>document.documentElement.scrollWidth>window.innerWidth);
 await page.locator('[data-page="guide"]').click(); await page.locator('#delete-session').click();
 await page.getByText('Usunięto sesję i jej rezerwacje.',{exact:false}).waitFor();
 fs.writeFileSync(path.join(root,'reports','browser.json'),JSON.stringify({errors,mobileOverflow:overflow,audit,e2e:'passed'},null,2));
 await browser.close();
 if(errors.length||overflow||audit.some(x=>x.violations.length)) process.exitCode=1;
 console.log(JSON.stringify({errors,mobileOverflow:overflow,audit:audit.map(x=>({page:x.page,violations:x.violations.length,passes:x.passes})),e2e:'passed'}));
})().catch(e=>{console.error(e);process.exit(1)});
