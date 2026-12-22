// Offline JS logic/markup checks. DOM shim is NOT a browser or a visual test.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path');
const root=path.join(__dirname,'../frontend');const data=new Map(), nodes=new Map(), listeners={};
function node(){return {innerHTML:'',textContent:'',outerHTML:'',classList:{add(){},remove(){},toggle(){}},setAttribute(){},focus(){},addEventListener(){},querySelector(){return null},querySelectorAll(){return []},getBoundingClientRect(){return {top:0}},get offsetWidth(){return 100},open:false,showModal(){this.open=true},close(){this.open=false}}}
const ids=['#header','#footer','#main','#toast','#assistantDialog','#compareDock','#results','#resultCount','#maxPrice','#filters','#categoryTabs','#query','#heroWrap','#menuBtn'];
for(const id of ids)nodes.set(id,node());
const ctx=vm.createContext({console,URLSearchParams,Intl,Date,Math,localStorage:{getItem:k=>data.get(k)||null,setItem:(k,v)=>data.set(k,v)},location:{hash:'#/'},document:{querySelector:q=>nodes.get(q)||null,querySelectorAll:()=>[],documentElement:{},addEventListener:(k,v)=>(listeners[k]??=[]).push(v)},window:{addEventListener(){},scrollTo(){}},matchMedia:()=>({matches:true}),setTimeout:()=>1,clearTimeout(){},innerHeight:800});
const seed=JSON.parse(fs.readFileSync(path.join(root,'../data/catalog.json'),'utf8'));
const manifest=JSON.parse(fs.readFileSync(path.join(root,'media-manifest.json'),'utf8'));
const local=e=>e?'/static/'+e.path:null; const roles=['catalog','front','back','detail'];
for(const p of seed.products){const m=manifest.products[p.id]||{};p.media=Object.fromEntries(roles.map(r=>[r,local(m[r])]));p.media.variants=Object.fromEntries(p.colors.map((c,i)=>[i,Object.fromEntries(roles.map(r=>[r,local(m.variants?.[c.en]?.[r])]))]));p.media.features=Object.fromEntries(Object.entries(m.features||{}).map(([k,v])=>[k,local(v)]));}
const homeMedia=Object.fromEntries(Object.entries(manifest.home).map(([s,entries])=>[s,Object.fromEntries(Object.entries(entries).map(([k,v])=>[k,local(v)]))]));
homeMedia.category_pages=Object.fromEntries(Object.entries(manifest.category_pages||{}).map(([k,v])=>[k,local(v)]));
const injected='const HOME_MEDIA='+JSON.stringify(homeMedia)+',CATALOG='+JSON.stringify(seed.products)+',CATEGORIES='+JSON.stringify(seed.categories)+',CAMPAIGNS='+JSON.stringify(seed.campaigns)+',KNOWLEDGE='+JSON.stringify(seed.knowledge)+',ARTICLES='+JSON.stringify(seed.articles)+',FEATURED='+JSON.stringify(seed.featured)+',EDITORIAL='+JSON.stringify(seed.editorial)+',BOOT_SEARCH_ALIASES='+JSON.stringify(seed.search_aliases)+',BOOT_SESSION={verified:false,orders:[],mobile:null,agent_enabled:false};';
vm.runInContext(fs.readFileSync(path.join(root,'brand-icons.js'),'utf8')+'\n'+injected+'\n'+fs.readFileSync(path.join(root,'app.js'),'utf8'),ctx);
const run=x=>vm.runInContext(x,ctx);
const checks=[];function test(name,fn){fn();checks.push(name)}
test('Bag link from an AI app keeps only valid in-stock lines',()=>{const ok=JSON.parse(run('JSON.stringify(sharedBag("iphone-18-pro.0.1.1,pixel-11-pro.0.0.2,iphone-18-pro.0.1.1,nope.0.0.1,iphone-18-pro.9.0.1,pixel-11-pro.0.0.10,pixel-11-pro.x.0.1"))'));assert.deepEqual(ok,[{id:'iphone-18-pro',color:0,option:1,qty:1},{id:'pixel-11-pro',color:0,option:0,qty:2}]);const gone=run('CATALOG.find(p=>!p.available).id');assert.equal(run('sharedBag("'+gone+'.0.0.1").length'),0)});
test('Catalog has 15 unique products',()=>{assert.equal(run('CATALOG.length'),15);assert.equal(run('new Set(CATALOG.map(p=>p.id)).size'),15)});
test('All required categories and 10 brands present',()=>{assert.equal(run('new Set(CATALOG.map(p=>p.category)).size'),5);assert.equal(run('new Set(CATALOG.map(p=>p.brand)).size'),10)});
test('Commercial values valid and model references present',()=>assert.equal(run('CATALOG.every(p=>p.price>0&&p.options.length&&p.colors.length&&p.specs.length&&p.source.startsWith("https://"))'),true));
test('All 30 finish catalog photos are local',()=>{assert.equal(run('CATALOG.flatMap(p=>p.colors).length'),30);assert.equal(run('CATALOG.every(p=>p.colors.every((c,i)=>assetFor(p,"catalog",i)?.startsWith("/static/assets/photos/")))'),true)});
test('Home route generates featured and category content',()=>{assert.match(nodes.get('#main').innerHTML,/Shop by category/);assert.match(nodes.get('#main').innerHTML,/Featured selection/)});
test('Hero switches dynamically',()=>{run('heroIndex=1');assert.match(run('hero()'),/Laptops/)});
test('Search by brand',()=>{run('resetFilters();filters.query="Samsung"');assert.equal(run('filtered().length'),2)});
test('Search by Arabic category',()=>{run('resetFilters();filters.query="الهواتف الذكية"');assert.equal(run('filtered().length'),3)});
test('Category filter',()=>{run('resetFilters("smartphones")');assert.equal(run('filtered().length'),3)});
test('Brand filter',()=>{run('resetFilters();filters.brands=["Apple"]');assert.equal(run('filtered().length'),5)});
test('Maximum price filter',()=>{run('resetFilters();filters.max=500');assert.equal(run('filtered().length'),2)});
test('Stock filter',()=>{run('resetFilters();filters.stock=true');assert.equal(run('filtered().length'),13)});
test('Sort ascending',()=>{run('resetFilters();filters.sort="low"');assert.equal(run('filtered()[0].id'),'mx-master-4')});
test('Sort descending',()=>{run('resetFilters();filters.sort="high"');assert.equal(run('filtered()[0].id'),'thinkpad-x1-carbon-gen14')});
test('Empty match',()=>{run('resetFilters();filters.query="zznonexistent"');assert.equal(run('filtered().length'),0)});
test('Compare accepts same-category devices',()=>{run('comparison=[];compareToggle("iphone-18-pro");compareToggle("galaxy-s26-ultra")');assert.equal(run('comparison.length'),2)});
test('Compare rejects other category',()=>{run('compareToggle("macbook-air-m5")');assert.equal(run('comparison.length'),2)});
test('Compare includes source-derived display value',()=>assert.match(run('comparePage()'),/6.3″ OLED/));
test('Product detail hides manufacturer link and displays gallery',()=>{const html=run('productPage(get("iphone-18-pro"))');assert.doesNotMatch(html,/support.apple.com/);assert.match(html,/data-angle="detail"/)});
test('Configuration selection changes product price',()=>{run('selected={color:1,option:1,angle:"back"}');const html=run('productPage(get("iphone-18-pro"))');assert.match(html,/Black/);assert.match(html,/5,049/)});
test('Unavailable items cannot be added',()=>{run('cart=[];addCart("dell-xps-14-da14260")');assert.equal(run('cart.length'),0)});
test('Variant retained in cart',()=>{run('addCart("iphone-18-pro")');assert.equal(run('cart[0].color'),1);assert.equal(run('cart[0].option'),1);assert.equal(run('total(cart)'),5049)});
test('Repeat add increments quantity',()=>{run('addCart("iphone-18-pro")');assert.equal(run('cart[0].qty'),2);assert.equal(run('total(cart)'),10098)});
test('Quantity capped',()=>{run('for(let i=0;i<20;i++)addCart("iphone-18-pro")');assert.equal(run('cart[0].qty'),9)});
test('Checkout is labeled nonpayment',()=>assert.match(run('checkoutPage()'),/no real charges/i));
test('Order markup uses server snapshot price',()=>{run('orders=[{id:"VX-SNAPSHOT",created:new Date().toISOString(),delivery:"delivery",status:"received",lines:[{id:"iphone-18-pro",color:0,option:0,qty:2,unitPrice:5049}]}];verified=true;cart=[]');assert.equal(run('total(orders[0].lines)'),10098)});
test('Orders available only under demo-session flag',()=>{assert.match(run('ordersPage()'),/VX-/);run('verified=false');assert.doesNotMatch(run('ordersPage()'),/VX-/);run('verified=true')});
test('Order detail truthfully says no shipment',()=>assert.match(run('orderPage(orders[0].id,false)'),/no real charges/i));
test('Assistant is disconnected, composer disabled',()=>{assert.match(run('assistantSurface()'),/Assistant disabled/);assert.match(run('assistantSurface()'),/textarea[^>]+disabled/)});
test('Arabic labels generated',()=>{run('lang="ar";render(false)');assert.equal(ctx.document.documentElement.dir,'rtl');assert.match(run('home()'),/تسوق حسب الفئة/);run('lang="en"')});
test('All primary routes render markup',()=>{for(const page of ['store','search','category/tablets','product/ipad-air-m4','compare','cart','checkout','orders','order/'+run('orders[0].id'),'support','article/returns','assistant','invalid']){ctx.location.hash='#/'+page;run('render(false)');assert.ok(nodes.get('#main').innerHTML.length>150,page)}});
test('All products have data-driven highlights and no public source link',()=>{for(const id of run('CATALOG.map(p=>p.id)')){run('selected={color:0,option:0,angle:"front"}');const html=run(`productPage(get(${JSON.stringify(id)}))`);assert.match(html,/highlight-grid/);assert.doesNotMatch(html,/Manufacturer source/);assert.equal((html.match(/class="highlight /g)||[]).length,run(`get(${JSON.stringify(id)}).specs.length`))}});
test('Sort disclosure renders all four options',()=>assert.equal((run('sortControl()').match(/data-action="sort-option"/g)||[]).length,4));
test('Comparison has separate destructive action',()=>{assert.match(run('comparePage()'),/compare-toolbar/);assert.match(run('comparePage()'),/danger icon-btn/)});
test('Each catalog model has independent bilingual feature cards',()=>{assert.equal(run('CATALOG.every(p=>p.features.length>=2&&p.features.every(f=>f.title.length===2&&f.body.length===2&&I[f.icon]))'),true);assert.equal(run('new Set(CATALOG.map(p=>p.features.length)).size'),2);assert.notEqual(run('experience(get("iphone-18-pro"))'),run('experience(get("sony-wh-1000xm6"))'));assert.doesNotMatch(run('experience(get("iphone-18-pro"))'),/Made for your life/)});
test('All featured devices use the same feature renderer and no public source links',()=>{for(const id of run('CATALOG.map(p=>p.id)')){run('selected={color:0,option:0,angle:"front"}');const html=run(`productPage(get(${JSON.stringify(id)}))`);assert.equal((html.match(/class="feature-card /g)||[]).length,run(`get(${JSON.stringify(id)}).features.length`));assert.equal((html.match(/Technical specifications/g)||[]).length,1)}});
test('Support landing and articles share topic identity and navigation',()=>{assert.match(run('supportPage()'),/data-tone="amber"/);const h=run('articlePage("returns")');assert.match(h,/service-detail" data-tone="amber"/);assert.match(h,/aria-current="page"/);assert.match(h,/service-assistant/);assert.doesNotMatch(run('articlePage("warranty")'),/manufacturer link/)});
test('Verified demo user can sign out even with no orders',()=>{run('orders=[];verified=true');assert.match(run('ordersPage()'),/demo-logout/);assert.match(run('ordersPage()'),/No orders yet/);run('verified=false;accountMode="register"');assert.match(run('ordersPage()'),/data-registration-form/);run('accountMode="signin"')});
test('Visual feature leads use an attributed local product photo',()=>{for(const id of run('CATALOG.map(p=>p.id)')){const p=run('get('+JSON.stringify(id)+')');assert.ok(Object.values(p.media.features).some(Boolean));const h=run('experience(get('+JSON.stringify(id)+'))');assert.match(h,/feature-portrait/);assert.match(h,/src="\/static\/assets\/photos\//);assert.doesNotMatch(h,/media-caption/);assert.equal((h.match(/feature-symbol/g)||[]).length,p.features.length)}});

test('Cart line has separate compact accessible remove action and price',()=>{const html=run('lineHTML({id:"galaxy-s26-ultra",color:0,option:0,qty:1},0,true)');assert.match(html,/class="line-price"/);assert.match(html,/class="line-remove"/);assert.match(html,/data-action="remove-cart"/);assert.doesNotMatch(html,/link small danger/)});
test('Order card separates identity, progress and total without changing demo order data',()=>{run('verified=true;orders=[{id:"VX-TEST",created:new Date().toISOString(),lines:[{id:"galaxy-s26-ultra",color:0,option:0,qty:1,unitPrice:4999}],delivery:"delivery"}]');const h=run('ordersPage()');for(const c of ['order-record-header','record-status','order-record-footer'])assert.match(h,new RegExp(c));assert.match(h,/4,999/);assert.match(h,/Order received/);assert.match(h,/#\/order\/VX-TEST/)});
test('Every brand uses a locally embedded sourced logo and retains brand filtering',()=>{assert.equal(run('new Set(CATALOG.map(p=>p.brand)).size'),10);assert.equal(run('Object.keys(BRAND_MARKS).length'),10);for(const b of run('[...new Set(CATALOG.map(p=>p.brand))]')){const h=run(`brandTile(${JSON.stringify(b)})`);assert.match(h,/data:image\/svg\+xml;base64,/);assert.match(h,/brand=/);assert.match(h,/aria-label/)}});
test('Each model has exactly one compact editorial lead distinct from specifications',()=>{for(const id of run('CATALOG.map(p=>p.id)')){const h=run(`experience(get(${JSON.stringify(id)}))`);assert.equal((h.match(/feature-lead/g)||[]).length,1);assert.match(h,/feature-copy/);assert.doesNotMatch(h,/media-caption/) }});
test('Order card includes real catalog item and grouped total, status and tracking',()=>{const h=run('ordersPage()');assert.match(h,/Galaxy S26 Ultra/);assert.match(h,/order-record-item/);assert.match(h,/order-meta/);assert.match(h,/1 item/);assert.match(h,/View order/)});
test('Compare dock retains functional controls and selected count',()=>{ctx.location.hash='#/';run('comparison=["iphone-18-pro"];updateDock()');const h=nodes.get('#compareDock').innerHTML;assert.match(h,/btn secondary/);assert.match(h,/clear-compare/);assert.match(h,/#\/compare/);assert.match(h,/1<\/strong> \/ 3/)});
test('Relevance supports reordered terms, partial words, typos and Arabic aliases',()=>{run('resetFilters();filters.query="pro 18 iphone"');assert.equal(run('filtered()[0].id'),'iphone-18-pro');run('filters.query="samsng"');assert.equal(run('filtered().length'),2);run('filters.query="ايفون"');assert.equal(run('filtered()[0].id'),'iphone-18-pro');run('filters.query="asus laptop"');assert.equal(run('filtered()[0].id'),'zenbook-a14-ux3407na')});
test('Search suggestions depend on query and current filters, not static product names',()=>{ctx.location.hash='#/search';run('resetFilters();filters.query="Garmin"');const h=run('searchSuggestions()');assert.match(h,/Venu 4/);assert.doesNotMatch(h,/Samsung/);run('filters.query="xyznotfound"');assert.equal(run('searchSuggestions()'),'')});
test('Search query, category and brand constraints combine without leaking unrelated products',()=>{run('resetFilters("laptops");filters.brands=["Apple"];filters.query="macbook"');assert.deepEqual(Array.from(run('filtered().map(p=>p.id)')),['macbook-air-m5']);run('filters.brands=["ASUS"]');assert.equal(run('filtered().length'),0);assert.match(run('activeFilters()'),/ASUS/)});
test('Catalog price range covers every base-price product',()=>{assert.equal(run('CATALOG.every(p=>p.price<=catalogMax&&p.price>=catalogMin)'),true);run('resetFilters()');assert.equal(run('filtered().length'),15)});
test('Support assistant appears below topics, and custom tooltip replaces native title',()=>{const h=run('supportPage()');assert.ok(h.indexOf('support-grid')<h.indexOf('service-assistant'));const b=run('brandTile("Logitech")');assert.match(b,/data-tip="Logitech"/);assert.doesNotMatch(b,/ title=/)});
test('Shared purchase item rows retain selected variants and quantity',()=>{run('cart=[{id:"macbook-air-m5",color:0,option:0,qty:2}]');const bag=run('cartPage()'),checkout=run('checkoutPage()');for(const h of [bag,checkout]){assert.match(h,/purchase-steps/);assert.match(h,/purchase-lines/);assert.match(h,/MacBook Air/);assert.match(h,/8,598/)}assert.match(bag,/bag-line/);assert.match(checkout,/review-line/);assert.doesNotMatch(checkout,/form-block/)});
test('Delivery choice remains in review markup',()=>{run('deliveryChoice="pickup";cart=[{id:"macbook-air-m5",color:0,option:0,qty:1}]');assert.match(run('checkoutPage()'),/value="pickup" checked/)});
test('Compare dock does not interrupt purchase or order screens',()=>{run('comparison=["iphone-18-pro"]');for(const path of ['cart','checkout','orders','order/VX-TEST','compare']){ctx.location.hash='#/'+path;run('updateDock()');assert.equal(nodes.get('#compareDock').innerHTML,'')}});
test('Category navigation highlights the current category, never Store',()=>{for(const c of ['laptops','wearables','tablets']){ctx.location.hash='#/category/'+c;run('header()');const h=nodes.get('#header').innerHTML;assert.match(h,new RegExp('href="#/category/'+c+'" aria-current="page"'));assert.doesNotMatch(h,/href="#\/store" aria-current/)}}); 
test('Catalog has no duplicate tabs and category filter is available only for general discovery',()=>{ctx.location.hash='#/category/laptops';run('resetFilters("laptops")');const h=run('storePage("category","laptops")');assert.doesNotMatch(h,/categoryTabs|categoryFilter/);ctx.location.hash='#/search';run('resetFilters()');assert.match(run('storePage("search")'),/id="categoryFilter"/)});
test('Article assistant is directly below the topic navigation in the sidebar',()=>{const h=run('articlePage("returns")');assert.match(h,/<\/nav><aside class="service-assistant">/);assert.match(h,/<\/aside><\/div><div class="service-main">/);assert.equal((h.match(/class="service-assistant"/g)||[]).length,1)});
test('Order history gives every product equal treatment and leads with order status',()=>{run('verified=true;orders=[{id:"VX-MULTI",created:new Date().toISOString(),lines:[{id:"iphone-18-pro",color:0,option:0,qty:1,unitPrice:4999},{id:"macbook-air-m5",color:0,option:0,qty:2,unitPrice:4299}],delivery:"delivery"}]');const h=run('ordersPage()');assert.match(h,/VX-MULTI/);assert.match(h,/iPhone 18 Pro/);assert.match(h,/MacBook Air/);assert.match(h,/13,597/);assert.equal((h.match(/class="order-record-item"/g)||[]).length,2);assert.ok(h.indexOf('record-status')<h.indexOf('order-record-items'));assert.doesNotMatch(h,/other selections/)});
test('Bag row has separate quantity, total, unit price and compact remove action',()=>{run('cart=[{id:"macbook-air-m5",color:0,option:0,qty:2}]');const h=run('cartPage()');assert.match(h,/bag-line-v9/);assert.match(h,/bag-qty/);assert.match(h,/unit-price/);assert.match(h,/4,299/);assert.match(h,/8,598/);assert.match(h,/remove-cart/);assert.match(h,/data-delta="-1"/)});
test('Purchase progress fills one, two, and three stages and keeps the back link',()=>{for(let i=0;i<3;i++){const h=run('purchaseSteps('+i+')');assert.match(h,new RegExp('aria-valuenow="'+(i+1)+'"'));assert.equal((h.match(/class="filled"/g)||[]).length,i+1);assert.equal((h.match(/aria-current="step"/g)||[]).length,1)}assert.match(run('purchaseSteps(1)'),/#\/cart/);assert.doesNotMatch(run('purchaseSteps(2)'),/#\/cart/)});
test('Bag cards are individual and the secondary shopping button is inside summary',()=>{run('cart=[{id:"macbook-air-m5",color:0,option:0,qty:2},{id:"iphone-18-pro",color:0,option:0,qty:1}]');const h=run('cartPage()');assert.match(h,/bag-items-panel/);assert.equal((h.match(/bag-line-v10/g)||[]).length,2);assert.ok(h.indexOf('Continue shopping')>h.indexOf('purchase-summary'));assert.equal((h.match(/Continue shopping/g)||[]).length,1);assert.match(h,/<div class="line-price"><strong>.*?<\/strong><button data-action="remove-cart"/)});
test('Order history uses actual demo progress of one of four stages',()=>{const h=run('ordersPage()');assert.match(h,/record-progress-track/);assert.match(h,/aria-valuemax="4" aria-valuenow="1"/);assert.match(h,/Order received/)});
test('Purchase progress spans the full content width and bag amount/removal share a grid area',()=>{const css=fs.readFileSync(path.join(root,'styles.css'),'utf8');assert.match(css,/\.purchase-head \.purchase-progress\{[^}]*width:100%;max-width:none/);assert.match(css,/grid-template-areas:"photo details amount" "photo quantity amount"/);assert.match(css,/\.bag-items-panel \.purchase-lines \.bag-line-v10 \.line-price\{[^}]*justify-content:center;align-items:flex-end;gap:3px/)}); 
test('Continue shopping uses the forward arrow',()=>{const h=run('cartPage()');assert.match(h,/<a class="btn outline bag-continue"[^>]*>Continue shopping/);assert.ok(run('summary(cart)').includes(run('link(t("Continue shopping","متابعة التسوق"),url("store"),"btn outline bag-continue","arrow")')))});
test('New product, brand, category and specification render without component edits',()=>{run('CATEGORIES.push({id:"new-category",en:"New category",ar:"فئة جديدة",line:["New","جديد"]});CATALOG.push({...get("iphone-18-pro"),id:"new-product",name:"New Model",brand:"New Brand",category:"new-category",media:{variants:{}},specs:[{en:"New metric",ar:"مقياس",value:"123"}]});selected={color:0,option:0,angle:"front"}');assert.match(run('productPage(get("new-product"))'),/New metric/);assert.match(run('home()'),/New Brand/);run('resetFilters("new-category")');assert.equal(run('filtered().length'),1)});
test('Assistant duplicate proposal stays a single actionable form',()=>{assert.equal(run('appendAssistantResponse([{role:"assistant",text:"old",blocks:[{type:"form",data:{proposal_id:"p"}}]}],{text:"new",blocks:[{type:"form",data:{proposal_id:"p"}}]}).flatMap(m=>m.blocks||[]).length'),1)});
test('Generated comparison localizes labels and displays authoritative SAR prices',()=>{run('lang="en"');const en=run('uiRenderers.comparison({products:CATALOG.slice(0,2)})');assert.match(en,/Base price/);assert.match(en,/SAR/);assert.match(en,/4,699/);run('lang="ar"');const ar=run('uiRenderers.comparison({products:CATALOG.slice(0,2)})');assert.match(ar,/السعر الأساسي/);assert.match(ar,/الشاشة/);run('lang="en"')});
test('Guest chat opens trusted verification form only when requested',()=>{
 run('verified=false;agentEnabled=true;assistantMessages=[];recoveryChallenge=null');
 assert.doesNotMatch(run('connectedAssistant(false)'),/data-chat-recovery/);
 run('assistantMessages=[{role:"assistant",text:"Please verify",verification_required:true}]');
 for(const dialog of ['false','true']){
  const html=run('connectedAssistant('+dialog+')');assert.match(html,/data-chat-recovery/);assert.match(html,/name="mobile"/);assert.doesNotMatch(html,/verify your demo account in My Orders/);
 }
 run('recoveryChallenge="synthetic-challenge"');
 assert.match(run('connectedAssistant(true)'),/name="code"/);
 assert.match(run('connectedAssistant(true)'),/Verify & continue/);
 run('verified=true');
 assert.doesNotMatch(run('connectedAssistant(true)'),/data-chat-recovery/);
});
test('Assistant formatting safely renders bold and lists without executing HTML',()=>{
 const markup=run('richText("**Title** • First • Second\\n<script>alert(1)</script>")');
 assert.match(markup,/<strong>Title<\/strong>/);assert.match(markup,/<li>First<\/li>/);
 assert.match(markup,/&lt;script&gt;/);assert.doesNotMatch(markup,/<script>/);
});
test('Claim record shows authoritative reference and distinguishes approval',()=>{
 const markup=run('claimCard({id:"CL-123",order_id:"VX-TEST",item_id:"item",kind:"return",status:"submitted"})');
 assert.match(markup,/CL-123/);assert.match(markup,/Submitted for review/);assert.match(markup,/Awaiting a review decision/);
});
test('Assistant history paging and accessible send composer appear',()=>{
 run('historyBefore=24');
 const markup=run('connectedAssistant(true)');
 assert.match(markup,/Earlier messages/);assert.match(markup,/aria-label="Send"/);assert.match(markup,/New conversation/);
 run('historyBefore=0');
});
test('Expanded support policy is rendered with lists',()=>assert.match(run('articlePage("returns")'),/<ol[ >]/));
test('Claim card adapts to order page and shows escaped recorded details',()=>{
 const markup=run('claimCard({id:"CL-123",order_id:"VX-TEST",item_id:"item",kind:"warranty",status:"submitted",details:{issue:"Not charging",description:"<script>bad</script>"}}, "order")');
 assert.match(markup,/Not charging/);assert.match(markup,/&lt;script&gt;/);assert.doesNotMatch(markup,/View order/);assert.match(markup,/Awaiting review/);
 const chat=run('claimCard({id:"CL-123",order_id:"VX-TEST",item_id:"item",kind:"warranty",status:"submitted"})');
 assert.match(chat,/View order/);assert.match(chat,/No detailed description was recorded/);
});
test('Warranty proposal provides editable details and explicit confirmation',()=>{
 const markup=run('claimForm({proposal_id:"draft-1",order_id:"VX-TEST",item_id:"item",kind:"warranty",reason_code:"device_fault",details:{issue:"Not charging",description:"Cause unknown"}})');
 assert.match(markup,/name="issue" value="Not charging" required/);
 assert.match(markup,/name="description".*required>Cause unknown/);assert.match(markup,/Reported device fault/);
 assert.doesNotMatch(markup,/device_fault/);assert.match(markup,/type="submit"/);
});
test('Assistant reports trusted session status and styled reset',()=>{
 run('verified=false;chatResetOpen=true');
 let markup=run('connectedAssistant(true)');assert.match(markup,/Guest/);assert.match(markup,/role="alertdialog"/);assert.match(markup,/You stay signed in/);
 run('verified=true;chatResetOpen=false');markup=run('connectedAssistant(true)');
 assert.match(markup,/Signed in/);assert.doesNotMatch(markup,/role="alertdialog"/);
});
test('Selected variant resolves its own photo; missing finish never borrows another',()=>{assert.notEqual(run('assetFor(get("iphone-18-pro"),"catalog",0)'),run('assetFor(get("iphone-18-pro"),"catalog",1)'));assert.equal(run('assetFor(get("iphone-18-pro"),"catalog",99)'),null);assert.equal(run('assetFor(get("new-product"),"catalog",0)'),null)});
test('Welcome shortcuts and contextual suggestions are draft-only buttons',()=>{
 run('verified=false;assistantMessages=[];agentEnabled=true;assistantBusy=false');
 const welcome=run('connectedAssistant(false)');
 assert.match(welcome,/Find a device/);assert.match(welcome,/Track my orders/);
 assert.match(welcome,/type="button" class="chat-choice" data-action="chat-draft"/);
 run('assistantMessages=[{role:"assistant",text:"What will you use it for?",suggestions:[{label:"Work",draft:"I need it for work."},{label:"Study",draft:"I need it for study."}]}]');
 const options=run('connectedAssistant(false)');assert.match(options,/data-draft="I need it for work."/);assert.match(options,/chat-other/);assert.doesNotMatch(options,/onclick=/);
});
test('Recovery form stays inside latest assistant entry and permits explicit account creation',()=>{
 run('verified=false;assistantMessages=[{role:"assistant",text:"Verify",verification_required:true}];recoveryChallenge=null');
 const html=run('connectedAssistant(false)');assert.match(html,/data-chat-recovery/);assert.match(html,/data-chat-registration/);
 assert.ok(html.indexOf('data-chat-recovery')<html.indexOf('</article>'));
 const css=fs.readFileSync(path.join(root,'integration.css'),'utf8');
 assert.match(css,/\.connected-chat \.assistant-body>\*\{flex:0 0 auto/);
 assert.match(css,/\[data-chat-recovery\]\{flex:none;[^}]*height:auto/);
});
test('Claim and delivery timelines provide labeled connected steps and cancellation is terminal',()=>{
 const claim=run('claimCard({id:"CL-TEST",order_id:"VX-X",kind:"warranty",status:"submitted"},"order")');
 assert.match(claim,/chat-timeline claim-timeline/);assert.match(claim,/Awaiting review/);assert.match(claim,/aria-current="step"/);
 const order=run('orderTimeline({status:"dispatched",delivery:"delivery"})');assert.match(order,/Order received/);assert.match(order,/Dispatched/);assert.match(order,/Completed/);
 assert.match(run('orderTimeline({status:"cancelled",delivery:"delivery"})'),/cancelled/i);
});
test('Commerce draft and confirmed receipts show actual selection and explicit no-payment state',()=>{
 const expression='({proposal_id:"draft",kind:"checkout",order:{id:"VX-ORDER",delivery:"delivery",status:"received",lines:[{id:CATALOG[0].id,product:CATALOG[0],color:0,option:0,qty:1,unitPrice:CATALOG[0].price}]}})';
 const draft=run('commerceCard('+expression+')');assert.match(draft,/data-commerce-form/);assert.match(draft,/Place order/);assert.match(draft,/No real charge/);assert.doesNotMatch(draft,/VX-ORDER/);
 const confirmed=run('commerceCard('+expression+',true)');assert.match(confirmed,/VX-ORDER/);assert.match(confirmed,/View order/);assert.doesNotMatch(confirmed,/data-commerce-form/);
});
test('Progress labels accurately distinguish catalog, order and validation events',()=>{
 assert.equal(run('chatProgressLabel({stage:"tool",tool:"search_products"})'),'Checking the catalog');
 assert.equal(run('chatProgressLabel({stage:"tool",tool:"get_order"})'),'Checking order details');
 assert.equal(run('chatProgressLabel({stage:"validating"})'),'Checking the response');
 assert.equal(run('chatProgressLabel({stage:"tool",tool:"future_tool"})'),'Using a Voltix tool');
});
test('Configuration UI reflects actual variants, fulfillment and price',()=>{
 const h=run('configurationCard(get("macbook-air-m5"))');assert.match(h,/Sky Blue/);assert.match(h,/1 TB/);assert.match(h,/data-product-config/);assert.match(h,/name="fulfillment"/);assert.doesNotMatch(h,/data-commerce-form/);
});
test('Adaptive form supports composing choice, range and text controls',()=>{
 const h=run('interactionForm({title:"Priorities",fields:[{label:"Use",kind:"multiple",options:[{label:"Work",value:"Work"},{label:"Travel",value:"Travel"}]},{label:"Budget",kind:"range",minimum:1000,maximum:5000,step:100,unit:"SAR"},{label:"Other",kind:"text"}]})');
 assert.match(h,/type="checkbox"/);assert.match(h,/type="range"/);assert.match(h,/<textarea/);assert.match(h,/Use selections/);
});
test('Withdrawal card is distinct from submitted claim and offers trusted confirmation',()=>{
 const h=run('withdrawalForm({proposal_id:"draft",claim:{id:"CL-1",product_name:"Laptop"}})');assert.match(h,/data-withdrawal-form/);assert.match(h,/Confirm withdrawal/);assert.match(h,/Discard draft/);
 const closed=run('claimCard({id:"CL-2",order_id:"VX-TEST",kind:"warranty",status:"withdrawn"})');assert.match(closed,/Withdrawn/);assert.doesNotMatch(closed,/Awaiting review/);
});
test('Payment options follow fulfillment and show simulated settlement',()=>{
 assert.match(run('paymentOptions("pickup")'),/on_pickup/);assert.doesNotMatch(run('paymentOptions("pickup")'),/on_delivery/);assert.match(run('paymentOptions("delivery")'),/on_delivery/);
 assert.match(run('paymentLabel({payment:{method:"online",status:"refunded"}})'),/Refunded/);
});
test('Account tabs render exactly one matching form, with required profile details',()=>{
 run('verified=false;accountMode="signin"');let h=run('ordersPage()');assert.match(h,/data-recovery-form/);assert.doesNotMatch(h,/data-registration-form/);
 run('accountMode="register"');h=run('ordersPage()');assert.match(h,/data-registration-form/);assert.doesNotMatch(h,/data-recovery-form/);for(const name of ['name','mobile','city'])assert.match(h,new RegExp('name="'+name+'"[^>]*required'));run('accountMode="signin"');
});
test('Support exposes only customer articles, not the internal knowledge index',()=>{
 assert.doesNotMatch(run('supportPage()'),/Device guides & support|article\/airpods-compatibility/);assert.doesNotMatch(run('articlePage("airpods-compatibility")'),/Bluetooth/);assert.match(run('articlePage("device")'),/Voltix Assistant/);
});
test('Each of 15 product pages uses exactly one selected-finish portrait and all text features',()=>{
 for(const id of Object.keys(manifest.products)){const p=run('get('+JSON.stringify(id)+')');for(let i=0;i<p.colors.length;i++){run('selected.color='+i);const h=run('experience(get('+JSON.stringify(id)+'))');assert.equal((h.match(/class="feature-portrait"/g)||[]).length,1);const path=run('["detail","back","front","catalog"].map(k=>assetFor(get('+JSON.stringify(id)+'),k,selected.color)).find(Boolean)');assert.ok(h.includes(path));}}
 run('selected.color=0');
});
test('Checkout safely escapes user-entered city and preserves exact startup command',()=>{
 run('accountCity="<img src=x onerror=alert(1)>";verified=true;cart=[{id:"iphone-18-pro",color:0,option:0,qty:1}]');
 const html=run('checkoutPage()');assert.doesNotMatch(html,/<img src=x onerror/);assert.match(html,/&lt;img src=x/);
 run('accountCity="";cart=[];verified=false;agentEnabled=false');
 assert.ok(run('assistantSurface()').includes(' -File .'+String.fromCharCode(92)+'Start-Voltix.ps1 -Agent'));
});
test('All five category headers render one independent editorial image, without product links',()=>{
 assert.equal(Object.keys(manifest.category_pages).length,5);
 for(const category of Object.keys(manifest.home.categories)){
  for(const language of ['en','ar']){run('lang='+JSON.stringify(language));const h=run('categoryCampaign(cat('+JSON.stringify(category)+'))');assert.match(h,/category-showcase/);assert.equal((h.match(/<img /g)||[]).length,1);assert.doesNotMatch(h,/href=|#\/product\//);assert.ok(h.includes(local(manifest.category_pages[category])));}
 }
 run('lang="en"');
});
test('Category banners use their own campaign assets instead of placeholders',()=>{run('resetFilters("laptops")');assert.match(run('storePage("category","laptops")'),/category-campaign category-showcase/);assert.notEqual(homeMedia.category_pages.laptops,homeMedia.categories.laptops);assert.equal(run('categoryCampaign({id:"future-category"})'),'')});
test('Legacy product image results render compact cards with links and prices',()=>{const h=run('renderBlock({type:"image",data:{products:CATALOG.slice(0,3)}})');assert.match(h,/chat-product-grid/);assert.equal((h.match(/chat-product-result/g)||[]).length,3);assert.match(h,/View product/);assert.match(h,/SAR/);});
test('Chat comparison has semantic table, source values and missing-data legend',()=>{const h=run('chatComparison(CATALOG.filter(p=>p.category==="smartphones"))');assert.match(h,/<table class="chat-compare-table"/);assert.match(h,/scope="row"/);assert.match(h,/6.3″ OLED/);assert.match(h,/Not recorded in the catalog/);});
test('Updated checkout removes superseded form and retains only replacement',()=>{const h=run('appendAssistantResponse([{role:"assistant",blocks:[{type:"commerce_form",data:{proposal_id:"old"}}]}],{blocks:[{type:"commerce_form",data:{proposal_id:"new",supersedes:"old"}}]})');assert.equal(h[0].blocks.length,0);assert.equal(h[1].blocks[0].data.proposal_id,"new");});
test('Business-only MCP records resolve accurate catalog media by stable finish',()=>{
 assert.equal(run('assetFor({...CATALOG[0],media:{}},"catalog",1)'),run('assetFor(CATALOG[0],"catalog",1)'));
 assert.equal(run('assetFor({...CATALOG[0],media:{}},"catalog")'),run('assetFor(CATALOG[0],"catalog")'));
 assert.match(run('media({id:"unknown-model",name:"Absent",media:{}})'),/Image unavailable/);
});
test('Verified account never renders stale identity or registration controls',()=>{
 run('verified=true;assistantMessages=[{role:"assistant",text:"Stale prompt",verification_required:true,registration_requested:true}]');
 const h=run('connectedAssistant(false)');assert.doesNotMatch(h,/data-chat-recovery|data-chat-registration/);
 run('verified=false;assistantMessages=[]');
});
test('Generic receipt displays escaped fields without an action endpoint',()=>{
 const h=run('renderBlock({type:"record",data:{status:"pending",note:"<script>alert(1)</script>"},action:{phase:"pending",id:"qa-visit-1"}})');
 assert.match(h,/Awaiting confirmation/);assert.doesNotMatch(h,/<script>|<button|<form/);assert.match(h,/&lt;script&gt;/);
});
test('Different pending effects survive when one is replaced',()=>{
 const h=run('appendAssistantResponse([{role:"assistant",blocks:[{type:"record",data:{},action:{phase:"pending",id:"old"}},{type:"form",data:{proposal_id:"unrelated"}}]}],{blocks:[{type:"record",data:{},action:{phase:"pending",id:"new",supersedes:"old"}}]})');
 assert.equal(h[0].blocks.length,1);assert.equal(h[0].blocks[0].data.proposal_id,"unrelated");assert.equal(h[1].blocks[0].action.id,"new");
});
test('Authoritative notice is localized content and escaped',()=>{
 const h=run('renderBlock({type:"notice",data:{text:"<b>Denied</b>"}})');assert.match(h,/role="status"/);assert.match(h,/&lt;b&gt;/);assert.doesNotMatch(h,/<b>/);
});
test('Configuration requires explicit variant selection when alternatives exist',()=>{
 const html=run('configurationCard(get("macbook-air-m5"))');
 assert.doesNotMatch(html,/name="color"[^>]*checked/);
 assert.doesNotMatch(html,/name="option"[^>]*checked/);
 assert.match(html,/name="fulfillment"[^>]*required/);
 const empty=run('configSelection(get("macbook-air-m5"),new Map([["color",null],["option","0"],["qty","1"],["fulfillment","delivery"]]))');
 assert.equal(empty,"");
});
test('Question-only interaction can avoid duplicating its heading',()=>{
 const h=run('interactionForm({title:"Which brand?",fields:[{label:"Brand",kind:"single",options:[{label:"Apple",value:"Apple"}]}]},true)');
 assert.doesNotMatch(h,/<h3>/);assert.match(h,/Apple/);assert.match(h,/data-chat-interaction/);assert.doesNotMatch(h,/data-commerce-form/);
});
test('Archived preferences remain visible and non-executable after reply',()=>{
 const h=run('archivedInteraction({title:"What matters?",fields:[{label:"Use",kind:"single",options:[{label:"Design",value:"Design"},{label:"Work",value:"Work"}]}]},true,"Use: Design")');
 assert.match(h,/Design/);assert.match(h,/Work/);assert.match(h,/selected-reply/);assert.doesNotMatch(h,/<input|<button|<form/);
});
test('Single catalog card uses compact eager photo markup',()=>{
 const h=run('productResults([get("macbook-air-m5")])');
 assert.match(h,/data-count="1"/);assert.match(h,/loading="eager"/);assert.match(h,/macbook-air-m5/);
});
test('Choice tiles preserve keyboard-native inputs and the complete card label',()=>{
 const h=run('interactionForm({title:"Which use?",fields:[{label:"Use",kind:"single",options:[{label:"Work",value:"Work"},{label:"Study",value:"Study"}]}]})');
 assert.match(h,/class="interaction-choice choice-tile"><input type="radio"/);assert.match(h,/<span>Work<\/span>/);
});
test('Knowledge cards show source on demand instead of duplicating long prose',()=>{
 const h=run('uiRenderers.text({articles:[{title:["Warranty","الضمان"],body:["Details","تفاصيل"]}]})');
 assert.match(h,/<details class="chat-article chat-source"><summary>Warranty<\/summary>/);assert.match(h,/Details/);
});
test('Single field prepares draft from tile without an extra form step',()=>{
 const h=run('interactionForm({title:"Which use?",fields:[{label:"Use",kind:"single",options:[{label:"Work",value:"Work"}]}]})');
 assert.match(h,/data-quick-choice/);assert.doesNotMatch(h,/Use selections|type="submit"/);
});
test('Quick card changes only its previous draft and never auto-sends',()=>{
 const main=nodes.get('#main'),saved=main.querySelector,composer={value:'Keep my comment'},field={dataset:{fieldLabel:'Use'}};
 const input={type:'radio',checked:true,value:'Work',matches:()=>false,closest:s=>s==='[data-quick-choice]'?{}:s==='[data-field-label]'?field:null};
 main.querySelector=()=>composer;
 const before=run('assistantMessages.length');
 try{
  for(const fn of listeners.input)fn({target:input});
  assert.equal(composer.value,'Keep my comment\nWork');
  input.dataset={reply:'Battery drains quickly'};input.value='battery';
  for(const fn of listeners.input)fn({target:input});
  assert.equal(composer.value,'Keep my comment\nBattery drains quickly');
  input.dataset.reply='البطارية تخلص بسرعة';
  for(const fn of listeners.input)fn({target:input});
  assert.equal(composer.value,'Keep my comment\nالبطارية تخلص بسرعة');
  input.dataset={};input.value='Travel';
  for(const fn of listeners.input)fn({target:input});
  assert.equal(composer.value,'Keep my comment\nTravel');
  assert.equal(run('assistantMessages.length'),before);
 }finally{main.querySelector=saved;}
});
test('Untouched budget is not a successful form control',()=>{
 const h=run('interactionForm({title:"Choose",fields:[{label:"Budget",kind:"range",minimum:100,maximum:500,step:50,unit:"SAR"}]})');
 assert.match(h,/Not selected/);assert.match(h, /data-range-name="answer-0"/);assert.doesNotMatch(h,/type="range"[^>]* name=/);
 const output={},input={type:'range',dataset:{rangeName:'answer-0'},value:'200',matches:()=>false,closest:s=>s==='[data-chat-interaction]'?{}:s==='fieldset'?{querySelector:()=>output}:null};
 for(const fn of listeners.input)fn({target:input});
 assert.equal(input.name,'answer-0');assert.equal(output.textContent,'200');
});
test('Readable option text, stable value and archived choice survive together',()=>{
 const interaction='({title:"Use",fields:[{kind:"single",label:"Where?",options:[{label:"Drawing outside",value:"new_type_92"}]}]})';
 const html=run('interactionForm('+interaction+')');
 assert.match(html,/value="new_type_92" data-reply="Drawing outside"/);
 const archived=run('archivedInteraction('+interaction+',false,"Drawing outside")');
 assert.match(archived,/selected-reply/);
 assert.doesNotMatch(archived,/new_type_92/);
});
test('Multi-select and budget use labels and units without raw field codes',()=>{
 const main=nodes.get('#main'),saved=main.querySelector,composer={value:'',focus(){}};
 main.querySelector=()=>composer;
 const fields=[{querySelectorAll:()=>[{dataset:{reply:'Sketching'}},{dataset:{reply:'Reading'}}]},
 {dataset:{unit:'SAR'},querySelectorAll:()=>[]}];
 const form={matches:s=>s==='[data-chat-interaction]',querySelectorAll:()=>fields};
 ctx.FormData=class{getAll(k){return k==='answer-1'?['4000']:[]}};
 try{
  for(const fn of listeners.submit)fn({target:form,preventDefault(){}});
  assert.equal(composer.value,'Sketching\nReading\n4000 SAR');
 }finally{main.querySelector=saved;delete ctx.FormData}
});
test('Escaped markdown comparison is semantic without raw table separators',()=>{
 const html=run('richText('+JSON.stringify('| | A | B |\n|---|---|---|\n| Size | **small** | <img src=x> |')+')');
 assert.match(html,/<table/);assert.match(html,/&lt;img/);assert.doesNotMatch(html,/<img|---/);
});
test('Archived budget remembers the units-only reply',()=>{
 const html=run('archivedInteraction({title:"Budget?",fields:[{label:"Budget",kind:"range",minimum:500,maximum:5000,step:100,unit:"SAR"}]},true,"4000 SAR")');
 assert.match(html,/4000 SAR/);assert.doesNotMatch(html,/No recorded/);
});
test('Return drafts fold the optional note; warranty drafts require both fields',()=>{const r=run('claimForm({proposal_id:"p1",order_id:"o",item_id:"i",kind:"return",reason_code:"unopened",product_name:"MX Master 4"})');assert.match(r,/<details class="claim-fields claim-note"/);assert.doesNotMatch(r,/ required/);const w=run('claimForm({proposal_id:"p2",order_id:"o",item_id:"i",kind:"warranty",reason_code:"device_fault",product_name:"Zenbook"})');assert.match(w,/<div class="claim-fields"><label>/);assert.match(w,/name="issue"[^>]* required/)});
test('The question re-sent after in-chat sign-in is shown once',()=>{run('assistantMessages=[{role:"user",text:"where is my order?"},{role:"assistant",text:"Sign in",verification_required:true},{role:"user",text:"where is my order?"},{role:"assistant",text:"On its way"}]');assert.equal(run('resentAfterSignIn(2)'),true);assert.equal(run('resentAfterSignIn(0)'),false);run('assistantMessages[1]={role:"assistant",text:"Sign in",status:"verify"}');assert.equal(run('resentAfterSignIn(2)'),true);run('assistantMessages[1]={role:"assistant",text:"ok",status:"dialogue"}');assert.equal(run('resentAfterSignIn(2)'),false);run('assistantMessages=[]')});
test('A mobile typed in chat prefills only the in-chat sign-in form',()=>{assert.equal(run('mobileIn("my number is 050 000 0001 thanks")'),'0500000001');assert.equal(run('mobileIn("رقمي ٠٥٠٠٠٠٠٠٠٢")'),'0500000002');assert.equal(run('mobileIn("+966 50 000 0003")'),'+966500000003');assert.equal(run('mobileIn("order 12345678901")'),'');run('typedMobile="0500000001";recoveryChallenge=null');assert.match(run('recoveryForm(true)'),/value="0500000001"/);assert.doesNotMatch(run('recoveryForm(false)'),/value=/);run('typedMobile=""')});
test('Matching question and label omit duplicate headings while retaining field name',()=>{
 const h=run('interactionForm({title:"Where?",fields:[{label:"Where",kind:"single",options:[{label:"Home",value:"h"}]}]},true)');
 assert.doesNotMatch(h,/<legend|<h3/);assert.match(h,/aria-label="Where"/);
});
test('Reply failures are one short line, with Retry only where it can help',()=>{
 assert.equal(run('chatFailure({code:"provider_out_of_credit",reference:"r1"}).code'),'provider_out_of_credit');
 assert.equal(run('chatFailure({code:"weird",reference:"r2"}).code'),'assistant_unavailable');
 assert.equal(run('chatFailure(new TypeError("Failed to fetch")).code'),'connection');
 run('chatError=chatFailure({code:"provider_out_of_credit",reference:"abc123"})');let h=run('chatErrorCard()');
 assert.match(h,/unavailable right now/);assert.doesNotMatch(h,/retry-chat/);assert.doesNotMatch(h,/abc123/);assert.doesNotMatch(h.replace(/data-failure="[^"]*"/,""),/HTTP|OpenRouter|credit/i);
 run('chatError=chatFailure({code:"provider_rate_limited",reference:"x"})');h=run('chatErrorCard()');assert.match(h,/retry-chat/);assert.match(h,/Too many requests/);
 run('chatError=chatFailure({code:"provider_out_of_credit",reference:"y",operator:{http_status:402}})');assert.match(run('chatErrorCard()'),/HTTP 402 · y/);
 run('lang="ar";chatError=chatFailure({code:"provider_unreachable",reference:"q"})');assert.match(run('chatErrorCard()'),/انقطع الاتصال/);run('lang="en";chatError=null');assert.equal(run('chatErrorCard()'),'');
});
test('Credit notice: amount for the store team only, one plain line for customers',()=>{
 run('assistantStatus={enabled:true,available:true,operator:false}');assert.equal(run('assistantNotice()'),'');
 run('assistantStatus={enabled:true,available:false,operator:false}');let h=run('assistantNotice()');assert.match(h,/unavailable right now/);assert.doesNotMatch(h,/\$/);
 run('assistantStatus={enabled:true,available:true,operator:true,credit:{state:"low",remaining_usd:0.42,limit_usd:4}}');h=run('assistantNotice()');assert.match(h,/\$0\.42/);assert.match(h,/tone-warn/);assert.match(h,/openrouter\.ai\/settings\/credits/);
 run('assistantStatus={enabled:true,available:false,operator:true,credit:{state:"exhausted"}}');assert.match(run('assistantNotice()'),/used up/);
 run('assistantStatus={enabled:true,available:true,operator:true,credit:{state:"untracked"}}');assert.equal(run('assistantNotice()'),'');
 run('assistantStatus={enabled:true,available:true,operator:true,credit:{state:"ok",remaining_usd:4}}');assert.equal(run('assistantNotice()'),'');run('assistantStatus=null');
 run('assistantStatus={enabled:true,available:false,operator:false};chatError=chatFailure({code:"provider_out_of_credit",reference:"r"})');assert.equal(run('chatErrorCard()'),'','one notice, not two');
 run('chatError=chatFailure({code:"provider_rate_limited",reference:"r"})');assert.match(run('chatErrorCard()'),/retry-chat/);run('chatError=null;assistantStatus=null');
});
test('Orders list shows when each order arrives or arrived',()=>{
 const soon=new Date(Date.now()+2*864e5).toISOString(), past=new Date(Date.now()-3*864e5).toISOString();
 run('verified=true;orders='+JSON.stringify([{id:'VX-ETA',created:past,delivery:'delivery',status:'dispatched',estimated_delivery_at:soon,lines:[{id:'galaxy-s26-ultra',color:0,option:0,qty:1,unitPrice:4999}]},{id:'VX-PICK',created:past,delivery:'pickup',status:'preparing',estimated_delivery_at:soon,lines:[{id:'galaxy-s26-ultra',color:0,option:0,qty:1,unitPrice:4999}]},{id:'VX-DONE',created:past,delivery:'delivery',status:'completed',delivered_at:past,lines:[{id:'galaxy-s26-ultra',color:0,option:0,qty:1,unitPrice:4999}]}]));
 const h=run('ordersPage()');assert.match(h,/Arrives by /);assert.match(h,/Ready for pickup by /);assert.match(h,/Delivered /);assert.equal((h.match(/record-eta/g)||[]).length,3);
 assert.match(run('orderPage("VX-ETA",false)'),/Arrives by /);
 run('lang="ar"');assert.match(run('ordersPage()'),/يصل بحلول/);run('lang="en"');
});
console.log(JSON.stringify({type:"offline JS logic and markup tests (mocked DOM; not visual/browser)",passed:checks.length,checks},null,2));
