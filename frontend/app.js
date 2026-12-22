'use strict';
const $=(q,el=document)=>el.querySelector(q), $$=(q,el=document)=>[...el.querySelectorAll(q)];
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const read=(key,fallback)=>{try{return JSON.parse(localStorage.getItem('voltix-review:'+key))??fallback}catch{return fallback}};
const write=(key,val)=>{try{localStorage.setItem('voltix-review:'+key,JSON.stringify(val))}catch{}};
let lang=read('lang','en')==='ar'?'ar':'en';
const t=(en,ar)=>lang==='ar'?ar:en,L=x=>x[lang], A=x=>x[lang==='ar'?1:0];
const price=n=>new Intl.NumberFormat(lang==='ar'?'ar-SA':'en-SA',{style:'currency',currency:'SAR',maximumFractionDigits:0}).format(n);
const get=id=>CATALOG.find(p=>p.id===id), cat=id=>CATEGORIES.find(c=>c.id===id);
const route=()=>{const hash=location.hash.slice(1)||'/';const [path,q='']=hash.split('?');return {path: path.split('/').filter(Boolean), params:new URLSearchParams(q)}};
const url=(path='',params={})=>'#/'+path+(Object.keys(params).length?'?'+new URLSearchParams(params):'');
const navigate=(path,params)=>{if(location.hash===url(path,params)){render();window.scrollTo(0,0)}else location.hash=url(path,params)};
const isOrder=o=>o&&typeof o.id==='string'&&Array.isArray(o.lines)&&o.lines.length>0&&Number.isFinite(Date.parse(o.created));
const isLine=l=>l&&get(l.id)&&Number.isInteger(l.color)&&l.color>=0&&l.color<get(l.id).colors.length&&Number.isInteger(l.option)&&l.option>=0&&l.option<get(l.id).options.length&&Number.isInteger(l.qty)&&l.qty>0&&l.qty<=9;
let cart=read('cart',[]);cart=Array.isArray(cart)?cart.filter(isLine):[];
let orders=BOOT_SESSION.orders||[], claims=BOOT_SESSION.claims||[];
let assistantStatus=null;
let historyBefore=BOOT_SESSION.history_before||0, historyTotal=BOOT_SESSION.history_total||0, historyBusy=false, chatDraft="", chatResetOpen=false, chatError=null, claimBusy=false;
const claimEdits=new Map();
let chatStage={stage:"connecting"}, revealing=null;
let comparison=read('compare',[]);comparison=Array.isArray(comparison)?comparison.filter(id=>get(id)).slice(0,3):[];
let verified=BOOT_SESSION.verified, demoMobile=BOOT_SESSION.mobile, accountName=BOOT_SESSION.name||"", accountCity=BOOT_SESSION.city||"", agentEnabled=BOOT_SESSION.agent_enabled;
let recoveryCode=null,recoveryChallenge=null,sessionEpoch=0,accountMode="signin",typedMobile="";
// A mobile number the customer typed in chat prefills the sign-in form in this browser only; the model sees it masked.
function mobileIn(text){const m=String(text||"").replace(/[٠-٩]/g,d=>"٠١٢٣٤٥٦٧٨٩".indexOf(d)).match(/(?<!\d)(?:\+?966|00966|0)[\s()-]*5(?:[\s()-]*\d){8}(?!\d)/);return m?m[0].replace(/[\s()-]/g,""):""}
let checkoutRequest=null, submitting=false, assistantMessages=BOOT_SESSION.messages||[], assistantBusy=false, identityBusy=false;
let heroIndex=0,selected={color:0,option:0,angle:'catalog'}, filters={category:'all',brands:[],query:'',sort:'featured',max:10000,stock:false},mobileFilters=false;
let revealObserver,toastTimer,sessionRoute='',deliveryChoice='delivery',paymentChoice='online';
const I={
 arrow:'<path d="M5 12h14m-6-6 6 6-6 6"/>',back:'<path d="M19 12H5m6-6-6 6 6 6"/>',search:'<circle cx="10.8" cy="10.8" r="6.6"/><path d="m16 16 4.2 4.2"/>',bag:'<path d="M5 7h14l1 14H4L5 7Z"/><path d="M9 8V6a3 3 0 0 1 6 0v2"/>',user:'<circle cx="12" cy="8" r="3.5"/><path d="M4.5 21v-1c0-4 3.3-6 7.5-6s7.5 2 7.5 6v1"/>',chat:'<path d="M21 11.5a8.5 8.5 0 0 1-8.5 8.5H4l1.6-4.2A8.5 8.5 0 1 1 21 11.5Z"/><path d="M8 11h8M8 15h5"/>',menu:'<path d="M4 7h16M4 12h16M4 17h16"/>',close:'<path d="m6 6 12 12M18 6 6 18"/>',plus:'<path d="M12 5v14M5 12h14"/>',minus:'<path d="M5 12h14"/>',check:'<path d="m5 12 4 4L19 6"/>',filter:'<path d="M4 7h16M7 12h10M10 17h4"/><circle cx="8" cy="7" r="2" fill="white"/><circle cx="15" cy="12" r="2" fill="white"/>',box:'<rect x="4" y="6" width="16" height="15" rx="2"/><path d="M4 10h16M9 6V3h6v3"/>',card:'<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 10h18M7 15h4"/>',cancel:'<circle cx="12" cy="12" r="9"/><path d="m9 9 6 6M15 9l-6 6"/>',return:'<path d="m8 5-5 5 5 5M3 10h10a6 6 0 0 1 0 12"/>',shield:'<path d="m12 3 8 3v6c0 5-4 8-8 10-4-2-8-5-8-10V6l8-3Z"/><path d="m8 12 3 3 5-6"/>',tool:'<path d="M14 6a5 5 0 0 0-6 6L3 17l4 4 5-5a5 5 0 0 0 6-6l-3 3-3-3 2-4Z"/>',compare:'<path d="M3 5h8v14H3zM13 5h8v14h-8z"/>',chevron:'<path d="m9 5 7 7-7 7"/>',external:'<path d="M7 17 17 7M8 7h9v9"/>'
};
Object.assign(I,{send:'<path d="M12 19V5m-6 6 6-6 6 6"/>',trash:'<path d="M4 7h16M9 7V4h6v3M6 7l1 14h10l1-14M10 11v6m4-6v6"/>',screen:'<rect x="3" y="4" width="18" height="13" rx="2"/><path d="M8 21h8m-4-4v4"/>',chip:'<rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9 2v4m6-4v4M9 18v4m6-4v4M2 9h4m-4 6h4m12-6h4m-4 6h4"/>',battery:'<rect x="2" y="7" width="18" height="10" rx="2"/><path d="M22 10v4M6 10v4m4-4v4"/>',camera:'<rect x="3" y="6" width="18" height="14" rx="2"/><circle cx="12" cy="13" r="4"/><path d="m8 6 2-3h4l2 3"/>',sound:'<path d="M3 9v6h4l5 4V5L7 9H3m13-1a6 6 0 0 1 0 8m3-11a10 10 0 0 1 0 14"/>',bolt:'<path d="m13 2-9 12h7l-1 8 10-12h-7z"/>',down:'<path d="m6 9 6 6 6-6"/>'});
Object.assign(I,{frame:'<rect x="4" y="4" width="16" height="16" rx="3"/><path d="M9 4v16M4 9h16"/>',pen:'<path d="m13 6 5 5M4 20l5-1 11-11-5-5L4 14z"/>',watch:'<rect x="6" y="6" width="12" height="12" rx="3"/><path d="m9 6 1-4h4l1 4m-6 12 1 4h4l1-4M12 9v3l2 1"/>',pulse:'<path d="M2 12h5l3-7 4 14 3-7h5"/>',drop:'<path d="M12 3c3 5 7 8 7 12a7 7 0 1 1-14 0c0-4 4-7 7-12Z"/>',headphones:'<path d="M3 14v-3a9 9 0 0 1 18 0v3"/><rect x="3" y="12" width="5" height="8" rx="2"/><rect x="16" y="12" width="5" height="8" rx="2"/>',hand:'<path d="M6 12V7a2 2 0 0 1 4 0v4-6a2 2 0 0 1 4 0v6-4a2 2 0 0 1 4 0v7l2-2 2 2-5 7H9l-5-7 2-2Z"/>',target:'<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1"/>',plug:'<path d="M9 3v5m6-5v5M6 8h12v3a6 6 0 0 1-12 0V8Zm6 9v4"/>',clock:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',info:'<circle cx="12" cy="12" r="9"/><path d="M12 11v5m0-8h.01"/>'});
const icon=(name)=>'<svg aria-hidden="true" viewBox="0 0 24 24" class="icon '+(['arrow','back','chevron'].includes(name)?'arrow-icon':'')+'">'+(I[name]||I.check)+'</svg>';
const btn=(label,action,cls='primary',extra='',symbol='')=>'<button type="button" class="btn '+cls+'" data-action="'+action+'" '+extra+'>'+esc(label)+(symbol?icon(symbol):'')+'</button>';
const link=(label,to,cls='link',symbol='arrow')=>'<a class="'+cls+'" href="'+esc(to)+'">'+esc(label)+(symbol?icon(symbol):'')+'</a>';
const ib=(name,label,action,extra='')=>'<button type="button" class="icon-btn" aria-label="'+esc(label)+'" data-tip="'+esc(label)+'" data-action="'+action+'" '+extra+'>'+icon(name)+'</button>';
function assetFor(p,kind='catalog',variant){
 if(!p)return null;
 const m=p.media||{}, v=m.variants||{};
 const live=get(p.id);
 if(variant===undefined&&live&&live!==p)return assetFor(live,kind);
 if(variant!==undefined){
  // Historical order snapshots keep commercial data immutable; resolve current media by finish name.
  const finish=p.colors?.[variant]?.en;
  if(live && live!==p && finish){const match=live.colors.findIndex(c=>c.en===finish);if(match>=0)return assetFor(live,kind,match);}

  const exact=v[variant]?.[kind];
  // Only a single-finish model can safely fall back to model-level imagery.
  return exact||(p.colors?.length===1?m[kind]:null)||null;
 }
 return v[0]?.[kind]||m[kind]||Object.values(v).find(x=>x[kind])?.[kind]||null;
}
const homeAsset=(section,key)=>(typeof HOME_MEDIA==='undefined'?null:HOME_MEDIA?.[section]?.[key])||null;
function media(p,kind='catalog',opts={}){
 const source=opts.source||assetFor(p,kind,opts.variant);
 const label=opts.label||t('Image unavailable','الصورة غير متوفرة');
 const alt=opts.alt??(p?.name?([p.name,opts.variant!==undefined&&p.colors?.[opts.variant]?L(p.colors[opts.variant]):''].filter(Boolean).join(' — ')): '');
 return '<div class="media '+(opts.cls||'')+(source?' with-photo':'')+'" '+(opts.style?'style="'+esc(opts.style)+'"':'')+'>'+(source?'<img src="'+esc(source)+'" alt="'+esc(alt)+'" loading="'+(opts.eager?'eager':'lazy')+'" decoding="async">':'<span class="media-caption">'+esc(label)+'</span>')+'</div>';
}
document.addEventListener('error',e=>{const img=e.target;if(img?.tagName!=='IMG'||!img.closest?.('.chat-product-photo,.chat-compare-table'))return;const box=img.closest('.media');if(!box)return;box.classList.remove('with-photo');const label=document.createElement('span');label.className='media-caption';label.textContent=t('Image unavailable','الصورة غير متوفرة');img.replaceWith(label)},true);
function toast(en,ar){const e=$('#toast');e.textContent=t(en,ar);e.classList.add('show');clearTimeout(toastTimer);toastTimer=setTimeout(()=>e.classList.remove('show'),2700)}
function header(){
 const {path}=route(),[r,id]=path;
 const current=r==='category'?'category/'+id:r==='product'?'category/'+(get(id)?.category||''):r==='article'?'support':r==='order'?'orders':r==='checkout'?'cart':r||'';
 const nav=(name,to)=>'<a href="'+url(to)+'" '+(to===current?'aria-current="page"':'')+'>'+esc(name)+'</a>';
 $('#header').innerHTML='<div class="shell nav"><a class="logo" href="#/" aria-label="Voltix home">voltix<b>.</b></a><nav class="nav-links" aria-label="'+t('Main navigation','التنقل الرئيسي')+'">'+nav(t('Store','المتجر'),'store',['store','search','category','product'])+CATEGORIES.map(c=>nav(L(c),'category/'+c.id)).join('')+nav(t('Support','الدعم'),'support',['support','article','assistant'])+'</nav><div class="nav-actions">'+ib('menu',t('Open menu','فتح القائمة'),'menu','id="menuBtn" aria-expanded="false" aria-controls="mobileNav"')+ib('search',t('Search','البحث'),'search')+'<a class="icon-btn desktop-only" href="#/orders" aria-label="'+t('My orders','طلباتي')+'" data-tip="'+t('My orders','طلباتي')+'">'+icon('user')+'</a>'+ib('chat',t('Voltix Assistant','مساعد Voltix'),'assistant')+'<a class="icon-btn" href="#/cart" aria-label="'+t('Shopping bag','حقيبة التسوق')+'" data-tip="'+t('Shopping bag','حقيبة التسوق')+'">'+icon('bag')+(cart.length?'<span class="count">'+cart.reduce((s,l)=>s+l.qty,0)+'</span>':'')+'</a><button class="lang" data-action="language" aria-label="'+t('Switch to Arabic','التبديل إلى الإنجليزية')+'">'+t('العربية','English')+'</button></div></div><nav class="category-nav" id="mobileNav" aria-label="'+t('Mobile navigation','تنقل الجوال')+'">'+nav(t('Home','الرئيسية'),'',['home'])+nav(t('Store','المتجر'),'store',[])+CATEGORIES.map(c=>nav(L(c),'category/'+c.id)).join('')+nav(t('My orders','طلباتي'),'orders',[])+nav(t('Support','الدعم'),'support',[])+nav(t('Assistant','المساعد'),'assistant',[])+'</nav>';
 // Menu availability follows the responsive stylesheet.
 $('#menuBtn')?.classList.add('mobile-menu'); 
}
function footer(){
 $('#footer').innerHTML='<div class="shell footer-grid"><div><a class="logo" href="#/">voltix<b>.</b></a><p>'+t('A multi-brand electronics storefront.','متجر إلكترونيات متعدد العلامات التجارية.')+'</p></div><div><h3>'+t('Shop','التسوق')+'</h3>'+CATEGORIES.map(c=>'<a href="'+url('category/'+c.id)+'">'+L(c)+'</a>').join('')+'</div><div><h3>'+t('Customer care','خدمة العملاء')+'</h3>'+[[t('My orders','طلباتي'),'orders'],[t('Help center','مركز المساعدة'),'support'],[t('Voltix Assistant','مساعد Voltix'),'assistant'],[t('Compare devices','مقارنة الأجهزة'),'compare']].map(([s,p])=>'<a href="'+url(p)+'">'+s+'</a>').join('')+'</div><div><h3>'+t('Explore','استكشف')+'</h3>'+[[t('All products','جميع المنتجات'),'store'],[t('Search','البحث'),'search'],[t('Shopping bag','حقيبة التسوق'),'cart']].map(([s,p])=>'<a href="'+url(p)+'">'+s+'</a>').join('')+'</div></div><div class="shell footer-tail"><span>© Voltix · '+t('Electronics','إلكترونيات')+'</span><span>'+t('No real charges or shipments','لا دفع أو شحن حقيقي')+'</span><span>'+t('Saudi Arabia · English / Arabic','السعودية · العربية / الإنجليزية')+'</span></div>';
}
function breadcrumb(items){return '<div class="breadcrumb"><a href="#/">'+t('Home','الرئيسية')+'</a>'+items.map(([name,to])=>icon('chevron')+(to?'<a href="'+esc(to)+'">'+esc(name)+'</a>':'<span>'+esc(name)+'</span>')).join('')+'</div>'}
function sectionHead(title,to,label){return '<div class="section-head"><h2>'+title+'</h2>'+(to?link(label||t('View all','عرض الكل'),to):'')+'</div>'}
function productCard(p){
 const href=url('product/'+p.id), chosen=comparison.includes(p.id);
 return '<article class="product"><a href="'+href+'" aria-label="'+esc(p.name)+'">'+media(p)+'</a><div class="topline"><span>'+esc(p.brand)+'</span><div class="swatches" aria-hidden="true">'+p.colors.map(c=>'<span class="mini-swatch" style="background:'+c.hex+'"></span>').join('')+'</div></div><h3><a href="'+href+'"><bdi>'+esc(p.name)+'</bdi></a></h3><p class="shortname">'+esc(A(p.description))+'</p><div class="product-bottom"><span class="price"><bdi>'+price(p.price)+'</bdi></span><a href="'+href+'" class="add-quick" aria-label="'+t('View ','عرض ')+esc(p.name)+'">'+t('View','عرض')+icon('arrow')+'</a></div><label class="compare-toggle"><input type="checkbox" data-compare="'+p.id+'" '+(chosen?'checked':'')+'>'+t('Compare','مقارنة')+'</label></article>';
}
const products=ps=>'<div class="products">'+ps.map(productCard).join('')+'</div>';
function hero(){
 const c=CAMPAIGNS[heroIndex],p=get(c.id),category=cat(p.category),source=homeAsset('heroes',p.category);
 return '<section class="hero" data-tone="'+c.tone+'" aria-label="'+t('Featured collections','التشكيلات المختارة')+'"><div class="hero-copy"><span class="hero-name">'+esc(L(category))+'</span><h1>'+esc(A(c.headline))+'</h1><p>'+esc(A(category.line))+'</p><div class="actions">'+link(t('Shop collection','تسوق التشكيلة'),url('category/'+category.id),'btn primary')+link(t('Explore store','تصفح المتجر'),url('store'),'link')+'</div></div><div class="hero-media">'+media(null,'catalog',{source,alt:'',label:t('Collection image unavailable','صورة التشكيلة غير متوفرة'),eager:true})+'</div><div class="hero-controls">'+ib('back',t('Previous feature','العرض السابق'),'hero-prev')+'<div class="hero-index">'+CAMPAIGNS.map((_,i)=>'<button class="hero-dot" data-action="hero-select" data-index="'+i+'" aria-label="'+t('Feature ','العرض ')+(i+1)+'" aria-current="'+(i===heroIndex)+'"></button>').join('')+'</div>'+ib('arrow',t('Next feature','العرض التالي'),'hero-next')+'</div></section>';
}
function brandTile(b){
 const mark=BRAND_MARKS[b];
 return '<a class="brand-tile" href="'+url('store',{brand:b})+'" aria-label="'+esc(b)+'" data-tip="'+esc(b)+'">'+(mark?'<img class="brand-mark '+(mark.symbol?'brand-symbol':mark.wide?'brand-wide':'brand-wordmark')+'" src="'+esc(mark.src)+'" alt="'+esc(b)+'" loading="lazy" decoding="async">':esc(b))+'</a>';
}
function home(){
 const picked=FEATURED.map(get).filter(Boolean);
 return '<div class="shell hero-wrap" id="heroWrap">'+hero()+'</div><section class="shell category-band">'+sectionHead(t('Shop by category','تسوق حسب الفئة'),url('store'),t('All products','كل المنتجات'))+'<div class="categories">'+CATEGORIES.map(c=>'<a class="category" href="'+url('category/'+c.id)+'">'+media(null,'catalog',{source:homeAsset('categories',c.id),alt:'',label:t('Category image unavailable','صورة الفئة غير متوفرة')})+'<div class="category-line">'+L(c)+icon('arrow')+'</div></a>').join('')+'</div></section><section class="shell section reveal">'+sectionHead(t('Featured selection','تشكيلة مختارة'),url('store'))+products(picked)+'</section><section class="shell section reveal"><div class="editorial">'+EDITORIAL.map(([id,h,b,c,tone])=>{const p=get(id);return '<article class="story '+tone+'"><div class="story-copy"><p class="eyebrow">'+esc(L(cat(c)))+'</p><h2>'+esc(A(h))+'</h2>'+link(A(b),url('category/'+c),'link')+'</div>'+media(null,'catalog',{source:homeAsset('editorial',c),alt:'',label:t('Collection image unavailable','صورة التشكيلة غير متوفرة')})+'</article>'}).join('')+'</div></section><section class="shell section reveal">'+sectionHead(t('Explore by brand','تصفح حسب العلامة'))+'<div class="brands">'+[...new Set(CATALOG.map(p=>p.brand))].map(brandTile).join('')+'</div></section><section class="shell section reveal">'+sectionHead(t('Everyday essentials','أساسيات يومك'),url('category/accessories'))+products(CATALOG.filter(p=>p.category==='accessories').slice(0,4))+'</section><section class="shell section reveal"><div class="support-strip"><div><h2>'+t('Here to help.','هنا لمساعدتك.')+'</h2><p>'+t('Find answers about your devices, orders and support.','اعثر على إجابات حول أجهزتك وطلباتك وخدمات الدعم.')+'</p></div><div class="actions">'+link(t('Help center','مركز المساعدة'),url('support'),'btn outline','')+btn(t('Voltix Assistant','مساعد Voltix'),'assistant','dark','','chat')+'</div></div></section>';
}
const catalogMax=Math.max(1000,Math.ceil(Math.max(...CATALOG.map(p=>p.price))/100)*100),catalogMin=Math.max(0,Math.floor(Math.min(...CATALOG.map(p=>p.price))/100)*100);
const SEARCH_ALIASES=BOOT_SEARCH_ALIASES;
const normalizeSearch=v=>String(v||'').normalize('NFKD').replace(/[\u0300-\u036f\u064b-\u065f\u0670]/g,'').toLowerCase().replace(/[أإآ]/g,'ا').replace(/ى/g,'ي').replace(/ة/g,'ه').replace(/[٠-٩]/g,c=>'٠١٢٣٤٥٦٧٨٩'.indexOf(c)).replace(/[^\p{L}\p{N}]+/gu,' ').trim();
const tokens=v=>normalizeSearch(v).split(/\s+/).filter(Boolean);
function editDistance(a,b){let row=Array.from({length:b.length+1},(_,i)=>i);for(let i=1;i<=a.length;i++){const next=[i];for(let j=1;j<=b.length;j++)next[j]=Math.min(next[j-1]+1,row[j]+1,row[j-1]+(a[i-1]===b[j-1]?0:1));row=next}return row[b.length]}
function searchScore(p,query){
 const q=normalizeSearch(query);if(!q)return 0;const c=cat(p.category);
 const name=normalizeSearch(p.name),brand=normalizeSearch(p.brand),category=normalizeSearch(c.en+' '+c.ar+' '+(SEARCH_ALIASES[c.id]||''));
 const details=normalizeSearch([p.id,p.description.join(' '),SEARCH_ALIASES[p.brand],SEARCH_ALIASES[p.id],...p.options.map(o=>o.label),...p.colors.map(c=>c.en+' '+c.ar),...p.specs.map(v=>v.en+' '+v.ar+' '+v.value),...(p.features||[]).map(f=>f.title.join(' ')+' '+f.body.join(' '))].filter(Boolean).join(' '));
 let score=name===q?100:name.includes(q)?35:brand===q?25:0;const words=tokens(name+' '+brand+' '+category+' '+details);
 for(const w of tokens(q)){
  if(tokens(name).includes(w))score+=14;else if(tokens(brand).includes(w))score+=12;else if(tokens(category).includes(w))score+=10;else if(words.includes(w))score+=7;else if(w.length>=2&&words.some(x=>x.startsWith(w)))score+=4;else if(w.length>=4&&words.some(x=>Math.abs(x.length-w.length)<=1&&editDistance(x,w)<=1))score+=1;else return -1;
 }return score;
}
function resetFilters(category='all',params=new URLSearchParams()){
 filters={category:category==='all'||cat(category)?category:'all',brands:params.has('brand')&&CATALOG.some(p=>p.brand===params.get('brand'))?[params.get('brand')]:[],query:params.get('q')||'',sort:'featured',max:catalogMax,stock:false};mobileFilters=false;
}
function searchField(){return '<div class="search-box"><label for="query">'+icon('search')+'<span class="sr-only">'+t('Search products','بحث عن المنتجات')+'</span></label><input type="search" id="query" autocomplete="off" placeholder="'+t('Search products, brands or categories','ابحث عن المنتجات أو العلامات أو الفئات')+'" value="'+esc(filters.query)+'" aria-label="'+t('Search products','بحث عن المنتجات')+'"><button class="icon-btn search-clear" data-action="clear-query" aria-label="'+t('Clear search','مسح البحث')+'" '+(!filters.query?'hidden':'')+'>'+icon('close')+'</button></div>'}
function searchSuggestions(){
 if(route().path[0]!=='search')return '';
 const q=filters.query.trim(),ps=filtered();
 if(q){
  if(!ps.length)return '';
  return '<span class="suggestions-label">'+t('Matching products','منتجات مطابقة')+'</span>'+ps.slice(0,3).map(p=>'<a class="suggestion" href="'+url('product/'+p.id)+'">'+icon('search')+'<bdi>'+esc(p.name)+'</bdi>'+icon('arrow')+'</a>').join('');
 }
 const brands=[...new Set(CATALOG.filter(p=>p.available).map(p=>p.brand))].slice(0,5);
 return '<span class="suggestions-label">'+t('Browse brands','تصفح العلامات')+'</span>'+brands.map(s=>'<button class="suggestion" data-action="search-term" data-term="'+esc(s)+'">'+icon('search')+esc(s)+'</button>').join('');
}
function activeFilters(){const a=[...filters.brands.map(b=>['brand',b,b]),...(filters.stock?[['stock','',t('In stock','متوفر')]]:[]),...(filters.max<catalogMax?[['price','',t('Up to ','حتى ')+price(filters.max)]]:[])];return a.map(([k,v,l])=>'<button class="filter-chip" data-action="remove-filter" data-kind="'+k+'" data-value="'+esc(v)+'">'+esc(l)+icon('close')+'</button>').join('')}
function listFilters(){return '<aside class="filters '+(mobileFilters?'open':'')+'" id="filters"><div class="filter-top"><h3>'+t('Filters','الفلاتر')+'</h3><button class="link small" data-action="reset-filters">'+t('Reset','إعادة ضبط')+'</button></div>'+(route().path[0]!=='category'?'<div class="filter-group"><label for="categoryFilter" class="group-head">'+t('Category','الفئة')+'</label><select id="categoryFilter" aria-label="'+t('Category','الفئة')+'">'+[{id:'all',en:'All products',ar:'كل المنتجات'},...CATEGORIES].map(c=>'<option value="'+c.id+'" '+(filters.category===c.id?'selected':'')+'>'+esc(L(c))+'</option>').join('')+'</select></div>':'')+'<div class="filter-group"><p class="group-head">'+t('Brand','العلامة التجارية')+'</p>'+[...new Set(CATALOG.filter(p=>filters.category==='all'||p.category===filters.category).map(p=>p.brand))].sort().map(b=>'<label><input type="checkbox" data-brand="'+esc(b)+'" '+(filters.brands.includes(b)?'checked':'')+'>'+esc(b)+'</label>').join('')+'</div><div class="filter-group"><p class="group-head">'+t('Maximum price','الحد الأعلى للسعر')+'</p><strong id="maxPrice">'+price(filters.max)+'</strong><input type="range" min="'+catalogMin+'" max="'+catalogMax+'" step="100" value="'+filters.max+'" id="priceRange" aria-label="'+t('Maximum price','الحد الأعلى للسعر')+'"><p class="small">'+price(catalogMin)+' – '+price(catalogMax)+'</p></div><div class="filter-group"><label><input type="checkbox" id="stockFilter" '+(filters.stock?'checked':'')+'>'+t('In stock only','المتوفر فقط')+'</label></div></aside>'}
function sortControl(){const options=[['featured',filters.query.trim()?t('Relevance','الصلة بالبحث'):t('Featured','مختارة')],['low',t('Price: low to high','السعر: الأقل أولًا')],['high',t('Price: high to low','السعر: الأعلى أولًا')],['az',t('Name: A–Z','الاسم: أ–ي')]];return '<div class="sort-wrap"><span class="small muted">'+t('Sort by','ترتيب حسب')+'</span><details class="sort-menu"><summary aria-label="'+t('Sort by','ترتيب حسب')+'"><span id="sortLabel">'+options.find(x=>x[0]===filters.sort)[1]+'</span>'+icon('down')+'</summary><div class="sort-options">'+options.map(([id,label])=>'<button data-action="sort-option" data-id="'+id+'" aria-pressed="'+(filters.sort===id)+'">'+label+(filters.sort===id?icon('check'):'')+'</button>').join('')+'</div></details></div>'}
function categoryCampaign(c){
 const source=homeAsset('category_pages',c.id);
 // Editorial category imagery is not a product photo or a product link.
 return source?'<div class="category-campaign category-showcase">'+media(null,'catalog',{source,alt:'',eager:true})+'</div>':'';
}
function storePage(mode,categoryId){
 const c=cat(categoryId);
 return '<div class="shell '+(mode==='search'?'search-page':'')+'"><div class="page-head">'+breadcrumb([[t('Store','المتجر'),mode==='store'?null:url('store')],...(c?[[L(c),null]]:mode==='search'?[[t('Search','البحث'),null]]:[])])+'<div class="store-intro"><div><h1>'+ (c?L(c):mode==='search'?t('Search','البحث'):t('The store.','المتجر.'))+'</h1><p>'+ (c?A(c.line):mode==='search'?t('Find the device, brand or accessory you’re looking for.','اعثر على الجهاز أو العلامة أو الملحق الذي تبحث عنه.'):t('Explore electronics from the brands you love.','استكشف الإلكترونيات من العلامات التي تحبها.'))+'</p></div>'+(c?categoryCampaign(c):'')+'</div></div>'+searchField()+(mode==='search'?'<div class="suggestions" id="searchSuggestions">'+searchSuggestions()+'</div>':'')+'<div class="catalog-layout catalog-no-tabs">'+listFilters()+'<div><div class="results-top"><div style="display:flex;align-items:center;gap:12px">'+btn(t('Filters','الفلاتر'),'toggle-filters','outline filter-mobile','aria-expanded="'+mobileFilters+'"','filter')+'<p id="resultCount" aria-live="polite"></p></div>'+sortControl()+'</div><div id="activeFilters" class="active-filters"></div><div id="results"></div></div></div></div>';
}
function filtered(){
 const q=filters.query.trim();let ps=CATALOG.map(p=>({p,score:searchScore(p,q)})).filter(({p,score})=>score>=0&&(filters.category==='all'||p.category===filters.category)&&(!filters.brands.length||filters.brands.includes(p.brand))&&p.price<=filters.max&&(!filters.stock||p.available));
 if(filters.sort==='low')ps.sort((a,b)=>a.p.price-b.p.price);else if(filters.sort==='high')ps.sort((a,b)=>b.p.price-a.p.price);else if(filters.sort==='az')ps.sort((a,b)=>a.p.name.localeCompare(b.p.name));else if(q)ps.sort((a,b)=>b.score-a.score);return ps.map(x=>x.p)
}
function empty(title,body,action='store',label=t('Explore store','تصفح المتجر')){return '<div class="empty">'+icon('box')+'<h3>'+title+'</h3><p>'+body+'</p>'+link(label,url(action),'btn primary')+'</div>'}
function updateResults(){const node=$('#results');if(!node)return;const ps=filtered(),q=filters.query.trim();$('#resultCount').textContent=ps.length+' '+(ps.length===1?t('product','منتج'):t('products','منتجات'));node.innerHTML=ps.length?products(ps):'<div class="empty">'+icon('search')+'<h3>'+t('No matching products','لا توجد منتجات مطابقة')+'</h3><p>'+t('Try a different search or remove filters.','جرّب بحثًا مختلفًا أو أزل الفلاتر.')+'</p><div class="actions">'+(q?btn(t('Clear search','مسح البحث'),'clear-query','outline'):'')+btn(t('Clear filters','مسح الفلاتر'),'clear-facets')+'</div></div>';if($('#maxPrice'))$('#maxPrice').textContent=price(filters.max);if($('#sortLabel')&&filters.sort==='featured')$('#sortLabel').textContent=q?t('Relevance','الصلة بالبحث'):t('Featured','مختارة');if($('#searchSuggestions'))$('#searchSuggestions').innerHTML=searchSuggestions();if($('#activeFilters'))$('#activeFilters').innerHTML=activeFilters();if($('.search-clear'))$('.search-clear').hidden=!q}
function experience(p){
 const features=p.features||[];if(!features.length)return '';
 // One truthful product portrait, not repeated "feature" photos implying undocumented details.
 const finish=selected.color||0;
 const kind=['detail','back','front','catalog'].find(k=>assetFor(p,k,finish));
 const source=kind?assetFor(p,kind,finish):null;
 const portrait=source?'<div class="feature-portrait">'+media(p,kind,{source,variant:finish,alt:p.name+' — '+L(p.colors[finish]),cls:'feature-photo'})+'</div>':'';
 return '<section class="section product-features"><div class="section-head"><h2>'+t('Product highlights','أبرز المزايا')+'</h2></div><div class="product-experience '+(portrait?'has-portrait':'')+'">'+portrait+'<div class="feature-layout">'+features.map((f,i)=>'<article class="feature-card feature-compact '+(!i?'feature-lead':'')+'"><span class="feature-symbol">'+icon(f.icon)+'</span><div class="feature-copy"><h3>'+esc(A(!i&&f.marketing?f.marketing:f.title))+'</h3><p>'+esc(A(f.body))+'</p></div></article>').join('')+'</div></div></section>';
}
function highlights(p){const icons={'Display':'screen','Resolution':'screen','Refresh rate':'screen','Processor':'chip','Main camera':'camera','Battery mode':'battery','Capacity':'battery','Output':'bolt','Ports':'bolt','Driver':'sound','Type':'sound','Resistance':'shield','Water rating':'shield','Sensor':'chip','Weight':'box','Thickness':'box'};return '<section class="section highlights"><div class="section-head"><h2>'+t('Technical specifications','المواصفات التقنية')+'</h2></div><div class="highlight-grid">'+p.specs.map((s,i)=>'<article class="highlight '+(i===0?'highlight-feature':'')+'"><div class="highlight-icon">'+icon(icons[s.en]||'check')+'</div><p>'+esc(L(s))+'</p><h3><bdi>'+esc(s.value)+'</bdi></h3></article>').join('')+'</div></section>'}
function productPage(p){
 if(!p)return notFound();const c=cat(p.category);
 const labels={catalog:t('Overview','نظرة عامة'),front:t('Front','أمام'),back:t('Back / side','الخلف / الجانب'),detail:t('Detail','تفاصيل')};
 const angleNames=Object.fromEntries(Object.entries(labels).filter(([k])=>assetFor(p,k,selected.color)));
 if(!Object.keys(angleNames).length)angleNames.catalog=labels.catalog;
 if(!(selected.angle in angleNames))selected.angle=Object.keys(angleNames)[0];
 const opts=p.options[selected.option],color=p.colors[selected.color];
 return '<div class="shell"><div class="page-head" style="padding-bottom:5px">'+breadcrumb([[L(c),url('category/'+c.id)],[p.name,null]])+'</div><div class="product-detail"><div class="gallery"><div class="thumbnails">'+Object.entries(angleNames).map(([k,l])=>'<button class="thumb '+(selected.angle===k?'active':'')+'" data-action="angle" data-angle="'+k+'" aria-label="'+l+'" aria-pressed="'+(selected.angle===k)+'">'+media(p,k,{label:l,variant:selected.color})+'</button>').join('')+'</div><div id="mainPhoto">'+media(p,selected.angle,{cls:'main-photo',label:t('Image unavailable for this finish','الصورة غير متوفرة لهذا اللون')+' · '+L(color),variant:selected.color,eager:true})+'</div></div><div class="details"><p class="eyebrow">'+p.brand+'</p><h1><bdi>'+esc(p.name)+'</bdi></h1><p class="desc">'+esc(A(p.description))+'</p><div class="detail-price"><bdi>'+price(p.price+opts.delta)+'</bdi></div><p class="stock '+(!p.available?'out':'')+'">'+(p.available?t('In stock','متوفر'):t('Out of stock','غير متوفر'))+'</p><div class="option-group" style="margin-top:25px"><div class="label">'+t('Color','اللون')+' — <span>'+L(color)+'</span></div><div class="color-options">'+p.colors.map((c,i)=>'<button type="button" class="color-option '+(selected.color===i?'active':'')+'" data-action="color" data-index="'+i+'" aria-label="'+esc(L(c))+'" data-tip="'+esc(L(c))+'" aria-pressed="'+(selected.color===i)+'"><span style="background:'+c.hex+'"></span></button>').join('')+'</div></div><div class="option-group"><div class="label">'+t('Configuration','المواصفات المختارة')+'</div><div class="option-buttons">'+p.options.map((o,i)=>'<button class="option-btn '+(selected.option===i?'active':'')+'" data-action="option" data-index="'+i+'" aria-pressed="'+(selected.option===i)+'">'+esc(o.label)+'</button>').join('')+'</div></div><div class="buy-actions">'+btn(t('Add to bag','أضف إلى الحقيبة'),'add-cart','primary','data-id="'+p.id+'" '+(!p.available?'disabled':''),'bag')+btn(comparison.includes(p.id)?t('Remove from compare','إزالة من المقارنة'):t('Compare','مقارنة'),'compare-product','outline','data-id="'+p.id+'"','compare')+'</div><p class="detail-note">'+t('Choose your preferred configuration.','اختر المواصفات التي تناسبك.')+'</p></div></div>'+experience(p)+highlights(p)+'<section class="section">'+sectionHead(t('You may also like','قد يعجبك أيضًا'),url('category/'+c.id))+products(CATALOG.filter(x=>x.id!==p.id&&x.category===p.category).slice(0,4))+'</section></div>';
}
function compareToggle(id){const p=get(id);if(!p)return;if(comparison.includes(id))comparison=comparison.filter(v=>v!==id);else if(comparison.length>=3){toast('Compare up to three devices.','يمكن مقارنة ثلاثة أجهزة كحد أقصى.');return}else if(comparison.length&&get(comparison[0]).category!==p.category){toast('Choose devices from the same category.','اختر أجهزة من الفئة نفسها.');return}else comparison.push(id);write('compare',comparison);updateDock();if(route().path[0]==='compare'||route().path[0]==='product')render(false);else $$('[data-compare]').forEach(e=>e.checked=comparison.includes(e.dataset.compare))}
function updateDock(){const p=route().path[0];$('#compareDock').innerHTML=comparison.length&&!['compare','cart','checkout','orders','order','assistant'].includes(p)?'<div class="compare-inner"><span class="dock-symbol">'+icon('compare')+'</span><p><strong>'+comparison.length+'</strong> / 3 '+t('selected','محدد')+'</p>'+link(t('Compare','مقارنة'),url('compare'),'btn secondary','arrow')+ib('close',t('Clear comparison','مسح المقارنة'),'clear-compare')+'</div>':''}

function comparePage(){
 const ps=comparison.map(get).filter(Boolean);const keys=[...new Set(ps.flatMap(p=>p.specs.map(s=>s.en)))];return '<div class="shell"><div class="page-head">'+breadcrumb([[t('Compare','المقارنة'),null]])+'<h1>'+t('Compare devices.','قارن الأجهزة.')+'</h1><p>'+t('Compare published specifications side by side. Add up to three devices in one category.','قارن المواصفات المنشورة جنبًا إلى جنب. أضف حتى ثلاثة أجهزة من فئة واحدة.')+'</p></div>'+(ps.length?'<div class="compare-toolbar"><span>'+ps.length+' / 3 '+t('devices selected','أجهزة محددة')+'</span>'+ (ps.length<3?link(t('Add devices','إضافة أجهزة'),url('category/'+ps[0].category),'btn primary','plus'):'')+'</div><div class="table-scroll"><table class="compare-table"><thead><tr><th scope="col">'+t('Specifications','المواصفات')+'</th>'+ps.map(p=>'<th scope="col">'+media(p)+'<h3>'+esc(p.name)+'</h3><p>'+price(p.price)+'</p>'+'<div class="compare-actions">'+link(t('View product','عرض المنتج'),url('product/'+p.id),'btn secondary','')+'<button class="danger icon-btn" aria-label="'+t('Remove','إزالة')+'" data-tip="'+t('Remove','إزالة')+'" data-action="compare-product" data-id="'+p.id+'">'+icon('trash')+'</button></div></th>').join('')+'</tr></thead><tbody><tr><td>'+t('Brand','العلامة')+'</td>'+ps.map(p=>'<td>'+p.brand+'</td>').join('')+'</tr>'+keys.map(k=>'<tr><td>'+L(ps.flatMap(p=>p.specs).find(s=>s.en===k))+'</td>'+ps.map(p=>'<td><bdi>'+esc(p.specs.find(s=>s.en===k)?.value||'—')+'</bdi></td>').join('')+'</tr>').join('')+'</tbody></table></div><p class="small muted" style="margin-top:15px">'+t('A dash indicates that this specification is not included in the reviewed catalog.','تشير الشرطة إلى أن هذه المواصفة غير مدرجة في الكتالوج المراجع.')+'</p>':empty(t('No devices selected','لم يتم تحديد أجهزة'),t('Select Compare on a product to begin.','حدد مقارنة على أحد المنتجات للبدء.')) )+'</div>';
}
const unit=l=>Number.isFinite(l.unitPrice)&&l.unitPrice>=0?l.unitPrice:get(l.id).price+get(l.id).options[l.option].delta;
const total=ls=>ls.reduce((sum,l)=>sum+unit(l)*l.qty,0);
function addCart(id){checkoutRequest=null;const p=get(id);if(!p?.available)return;const v={id,color:selected.color,option:selected.option,qty:1};const match=cart.find(l=>l.id===id&&l.color===v.color&&l.option===v.option);if(match){if(match.qty===9){toast('Quantity limit reached.','تم بلوغ الحد الأعلى للكمية.');return}match.qty++}else cart.push(v);write('cart',cart);header();toast('Added to your bag.','تمت الإضافة إلى حقيبة التسوق.')}
function lineHTML(l,i,editable){
 const p=l.product||get(l.id),title='<h3><a href="'+url('product/'+p.id)+'"><bdi>'+esc(p.name)+'</bdi></a></h3>',config='<p>'+esc(L(p.colors[l.color]))+' · <bdi>'+esc(p.options[l.option].label)+'</bdi></p>',amount='<strong><bdi>'+price(unit(l)*l.qty)+'</bdi></strong>';
 const photo=media(p,'catalog',{variant:l.color});
 if(!editable)return '<article class="cart-line review-line">'+photo+'<div class="line-copy">'+title+config+'<p>'+t('Quantity: ','الكمية: ')+l.qty+'</p></div><div class="line-price">'+amount+'</div></article>';
 return '<article class="cart-line bag-line bag-line-v9 bag-line-v10">'+photo+'<div class="line-copy">'+title+config+(l.qty>1?'<p class="unit-price"><bdi>'+price(unit(l))+'</bdi> '+t('each','للوحدة')+'</p>':'')+'</div><div class="bag-qty"><div class="qty" role="group" aria-label="'+t('Quantity','الكمية')+' — '+esc(p.name)+'"><button data-action="qty" data-index="'+i+'" data-delta="-1" '+(l.qty<=1?'disabled':'')+' aria-label="'+t('Decrease quantity','تقليل الكمية')+'">'+icon('minus')+'</button><strong aria-live="polite">'+l.qty+'</strong><button data-action="qty" data-index="'+i+'" data-delta="1" aria-label="'+t('Increase quantity','زيادة الكمية')+'" '+(l.qty>=9?'disabled':'')+'>'+icon('plus')+'</button></div></div><div class="line-price">'+amount+'<button data-action="remove-cart" data-index="'+i+'" class="line-remove" aria-label="'+esc(t('Remove ','إزالة ')+p.name)+'">'+icon('trash')+'<span>'+t('Remove','إزالة')+'</span></button></div></article>';
}
function purchaseSteps(step){
 const steps=[[t('Bag','الحقيبة'),'cart'],[t('Checkout','إتمام الطلب'),'checkout'],[t('Confirmation','التأكيد'),'']];
 return '<nav class="purchase-steps purchase-progress" aria-label="'+t('Purchase progress','مراحل الشراء')+'"><div class="purchase-progress-track" role="progressbar" aria-label="'+t('Purchase progress','مراحل الشراء')+'" aria-valuemin="0" aria-valuemax="3" aria-valuenow="'+(step+1)+'" aria-valuetext="'+esc(steps[step][0])+'">'+steps.map((_,i)=>'<span class="'+(i<=step?'filled':'')+'"></span>').join('')+'</div><div class="purchase-progress-labels">'+steps.map(([label,to],i)=>'<span class="purchase-step '+(i<step?'complete':i===step?'current':'')+'" '+(i===step?'aria-current="step"':'')+'>'+(i<step&&to&&step<2?'<a href="'+url(to)+'">'+label+'</a>':label)+'</span>').join('')+'</div></nav>';
}
function purchaseHead(step,title,desc,items){return '<div class="page-head purchase-head">'+breadcrumb(items)+'<h1>'+title+'</h1>'+(desc?'<p>'+desc+'</p>':'')+purchaseSteps(step)+'</div>'}
function itemCount(ls){const n=ls.reduce((s,l)=>s+l.qty,0);return n+' '+(n===1?t('item','منتج'):t('items','منتجات'))}
function itemList(ls,editable=false,label=t('Items in this order','منتجات الطلب')){return '<section class="purchase-panel item-panel'+(editable?' bag-items-panel':'')+'"><div class="panel-heading"><h2>'+label+'</h2><span>'+itemCount(ls)+'</span></div><div class="purchase-lines">'+ls.map((l,i)=>lineHTML(l,i,editable)).join('')+'</div></section>'}
function summary(ls,checkout=false){return '<aside class="summary purchase-summary"><h2>'+t('Order summary','ملخص الطلب')+'</h2><div class="sumrow"><span>'+t('Items','المنتجات')+'</span><strong>'+ls.reduce((s,l)=>s+l.qty,0)+'</strong></div><div class="sumrow"><span>'+t('Subtotal','المجموع الفرعي')+'</span><strong><bdi>'+price(total(ls))+'</bdi></strong></div><div class="sumrow"><span>'+t('Delivery','التوصيل')+'</span><strong>'+t('Free','مجاني')+'</strong></div><div class="sumrow total"><span>'+t('Total','الإجمالي')+'</span><bdi>'+price(total(ls))+'</bdi></div>'+(checkout?btn((verified?t('Place order','تأكيد الطلب'):t('Sign in to continue','سجّل الدخول للمتابعة')),'place-order','primary','data-testid="place-order"','arrow'):link(t('Continue to checkout','متابعة إتمام الطلب'),url('checkout'),'btn primary','arrow')+link(t('Continue shopping','متابعة التسوق'),url('store'),'btn outline bag-continue','arrow'))+'<div class="purchase-note">'+icon('shield')+'<span>'+t('No real charges','لا تحصيل حقيقي')+'</span></div></aside>'}
function cartPage(){return '<div class="shell purchase-shell bag-page">'+purchaseHead(0,t('Your bag.','حقيبتك.'),t('Review your selection before checkout.','راجع اختياراتك قبل إتمام الطلب.'),[[t('Bag','الحقيبة'),null]])+(cart.length?'<div class="purchase-grid"><div class="purchase-main">'+itemList(cart,true,t('Your items','منتجاتك'))+'</div>'+summary(cart)+'</div>':empty(t('Your bag is empty','حقيبتك فارغة'),t('Explore the collection to find your next device.','استكشف التشكيلة للعثور على جهازك القادم.')))+'</div>'}
function paymentOptions(delivery,selected='online'){
 const options=[['online',t('Pay online','الدفع الإلكتروني'),t('Simulated payment','عملية دفع محاكاة')], delivery==='pickup'?['on_pickup',t('Pay at pickup','الدفع عند الاستلام'),t('Due when collected','مستحق عند الاستلام')]:['on_delivery',t('Pay on delivery','الدفع عند التوصيل'),t('Due on delivery','مستحق عند التوصيل')]];
 return '<fieldset class="payment-options"><legend>'+t('Payment method','طريقة الدفع')+'</legend>'+options.map(([value,label,detail])=>'<label class="payment-option"><input type="radio" name="payment_method" value="'+value+'" '+(selected===value?'checked':'')+' required><span><strong>'+label+'</strong><small>'+detail+'</small></span></label>').join('')+'</fieldset>';
}
function paymentLabel(o){
 if(!o.payment)return t('No payment record','لا يوجد سجل دفع');
 const methods={online:t('Online','إلكتروني'),on_pickup:t('At pickup','عند الاستلام'),on_delivery:t('On delivery','عند التوصيل')};
 const states={paid:t('Paid (simulated)','مدفوع (محاكاة)'),pending:t('Payment due','بانتظار الدفع'),refunded:t('Refunded (simulated)','مسترد (محاكاة)'),voided:t('Payment cancelled','أُلغي الدفع')};
 return (methods[o.payment.method]||'')+' · '+(states[o.payment.status]||'');
}
const demoBanner=()=>'<div class="demo-banner purchase-demo">'+icon('info')+'<div><strong>'+t('Checkout','إتمام الطلب')+'</strong><p>'+t('No real payments or shipments. Use test account details only.','لا دفع أو شحن فعلي. استخدم بيانات اختبارية فقط.')+'</p></div></div>';
function checkoutPage(){if(!cart.length)return cartPage();return '<div class="shell purchase-shell">'+purchaseHead(1,t('Checkout.','إتمام الطلب.'),'',[[t('Bag','الحقيبة'),url('cart')],[t('Checkout','إتمام الطلب'),null]])+demoBanner()+'<div class="purchase-grid"><div class="purchase-main"><section class="purchase-panel"><div class="panel-heading"><h2>'+t('Customer','العميل')+'</h2></div><div class="purchase-info"><span class="purchase-icon">'+icon('user')+'</span><div><strong>'+esc(accountName||t('Voltix customer','عميل Voltix'))+'</strong><p>'+(verified?t('Signed in','مسجل الدخول'):t('Sign in or create an account to place your order.','سجّل الدخول أو أنشئ حسابًا لتأكيد الطلب.'))+'</p>'+(!verified?link(t('Sign in or create account','سجّل الدخول أو أنشئ حسابًا'),url('orders'),'link','arrow'):'')+'</div></div></section><section class="purchase-panel"><div class="panel-heading"><h2>'+t('Delivery method','طريقة التوصيل')+'</h2></div><div class="delivery-options">'+[['delivery','box',t('Delivery','توصيل'),accountCity?accountCity:t('Delivery to your selected destination','التوصيل إلى وجهتك المختارة')],['pickup','bag',t('Store pickup','استلام من المتجر'),t('No actual pickup location','لا يوجد موقع استلام فعلي')]].map(([value,symbol,label,desc])=>'<label class="delivery-option"><input type="radio" name="delivery" value="'+value+'" '+(deliveryChoice===value?'checked':'')+'><span class="purchase-icon">'+icon(symbol)+'</span><div><strong>'+label+'</strong><p>'+esc(desc)+'</p></div><span class="delivery-cost">'+t('Free','مجاني')+'</span></label>').join('')+'</div></section><section class="purchase-panel"><div class="panel-heading"><h2>'+t('Payment','الدفع')+'</h2></div><div class="purchase-info"><span class="purchase-icon">'+icon('shield')+'</span><div><strong>'+t('Choose how to pay','اختر طريقة الدفع')+'</strong></div></div>'+paymentOptions(deliveryChoice,paymentChoice)+'</section>'+itemList(cart,false,t('Review items','مراجعة المنتجات'))+'</div>'+summary(cart,true)+'</div></div>'}
async function placeOrder(){
 if(!cart.length||submitting)return;submitting=true;
 checkoutRequest=checkoutRequest||crypto.randomUUID();
 const b=$('[data-action="place-order"]');if(b)b.disabled=true;
 try{
  if(!verified){navigate('orders');return;}
  const result=await API.request('orders','POST',{expected_total:total(cart),lines:cart.map(({id,color,option,qty})=>({id,color,option,qty})),delivery:deliveryChoice,request_id:checkoutRequest,payment_method:paymentChoice});
  orders=[result.order,...orders.filter(o=>o.id!==result.order.id)];verified=true;demoMobile=result.mobile;cart=[];write('cart',cart);checkoutRequest=null;deliveryChoice='delivery';paymentChoice='online';navigate('order/'+result.order.id,{created:'1'});if(recoveryCode)toast('Save your access code in My Orders.','احفظ رمز الدخول من طلباتي.');
 }catch{toast('Could not place order. Refresh to check current prices and availability, then retry.','تعذر إنشاء الطلب. حدّث الصفحة للتحقق من الأسعار والتوفر ثم أعد المحاولة.')}
 finally{submitting=false;if(b)b.disabled=false;}
}
function applySession(x){sessionEpoch++;API.sessionTag=x.session_tag;claimEdits.clear();chatError=null;chatResetOpen=false;verified=x.verified;demoMobile=x.mobile;accountName=x.name||'';accountCity=x.city||'';accountMode='signin';orders=x.orders||[];claims=x.claims||[];historyBefore=x.history_before||0;historyTotal=x.history_total||0;chatDraft="";agentEnabled=x.agent_enabled;assistantMessages=x.messages||[];recoveryCode=x.recovery_code||null;recoveryChallenge=null;}
function registrationIssue(form, error) {
 const output=form.querySelector('.registration-error');
 if(output)output.textContent=error.code==='mobile_unavailable'?t('This number is already in use. Sign in instead or use a different test number.','هذا الرقم مستخدم. سجّل الدخول أو استخدم رقم اختبار آخر.'):error.code==='invalid_mobile'?t('Enter a Saudi mobile number, for example 0500000042.','أدخل رقم جوال سعودي، مثل 0500000042.'):t('We couldn’t create your account. Check the details and try again.','تعذر إنشاء الحساب. تحقق من البيانات وحاول مرة أخرى.');
}
async function createChatAccount(data, form){
 if(!data||verified||identityBusy||assistantBusy)return;
 identityBusy=true;
 let pending=null, success=false;
 try{const session=await API.request('accounts?resume_pending=true','POST',data);pending=session.resume_message||null;applySession(session);success=true;toast('Account created. Save your access code in My Orders.','تم إنشاء الحساب. احفظ رمز الدخول من طلباتي.')}
 catch(error){registrationIssue(form,error)}
 finally{identityBusy=false;if(success)renderChat()}
 if(pending&&verified)await sendChatMessage(pending);
}
async function demoLogout(){try{applySession(await API.request('session','DELETE'));render(false);renderChat()}catch{toast('Could not sign out.','تعذر تسجيل الخروج.')}} 
function registrationForm(inChat=false){
 if(verified)return '<div class="registration-note"><p>'+t('You are signed in. To create a separate account, sign out first.','أنت مسجل الدخول. لإنشاء حساب مستقل، سجّل الخروج أولًا.')+'</p>'+btn(t('Sign out','تسجيل الخروج'),'demo-logout','outline')+'</div>';
 return '<form class="purchase-panel registration-card account-form" data-registration-form '+(inChat?'data-chat-registration':'')+'><h3>'+t('Create an account','إنشاء حساب')+'</h3><p class="account-form-intro">'+t('Your orders and support requests, all in one place.','طلباتك وخدمات الدعم، في مكان واحد.')+'</p><label>'+t('Full name','الاسم الكامل')+'<input name="name" minlength="2" maxlength="70" required autocomplete="off" placeholder="'+t('e.g. Noura Alotaibi','مثال: نورة العتيبي')+'"></label><label>'+t('Mobile number','رقم الجوال')+'<input name="mobile" type="tel" inputmode="tel" maxlength="32" required autocomplete="off" placeholder="0500000042" dir="ltr"></label><label>'+t('City','المدينة')+'<input name="city" minlength="2" maxlength="80" required autocomplete="off" placeholder="'+t('e.g. Riyadh','مثال: الرياض')+'"></label><p class="registration-error" role="alert"></p><button class="btn primary" type="submit">'+t('Create account','إنشاء الحساب')+'</button><small>'+t('Use test account details. Your access code is shown here; no SMS is sent.','استخدم بيانات اختبارية. سيظهر رمز الدخول هنا، ولن تُرسل رسالة نصية.')+'</small></form>';
}
document.addEventListener('submit',async e=>{
 const form=e.target;if(!form.matches('[data-registration-form]'))return;
 e.preventDefault();if(identityBusy||assistantBusy)return;
 const fields=new FormData(form);
 const data=Object.fromEntries(['name','mobile','city'].map(k=>[k,String(fields.get(k)||'').trim()]));
 if(Object.values(data).some(v=>!v))return;
 const submit=form.querySelector('button[type=submit]');submit.disabled=true;
 try{
 if(form.hasAttribute('data-chat-registration'))await createChatAccount(data,form);
 else{identityBusy=true;try{applySession(await API.request('accounts','POST',data));render(false)}catch(error){registrationIssue(form,error)}finally{identityBusy=false}}
 }finally{submit.disabled=false}
});
function accountAccess(){
 return '<div class="account-switch" role="group" aria-label="'+t('Account access','الدخول للحساب')+'">'+[['signin',t('Sign in','تسجيل الدخول')],['register',t('Create account','إنشاء حساب')]].map(([value,label])=>'<button type="button" data-action="account-mode" data-value="'+value+'" aria-pressed="'+(accountMode===value)+'">'+label+'</button>').join('')+'</div><div class="account-form-wrap">'+(accountMode==='register'?registrationForm():recoveryForm())+'</div>';
}
function recoveryForm(inChat=false){return '<form data-recovery-form '+(inChat?'data-chat-recovery':'')+' class="purchase-panel account-form"><h3>'+(inChat?t('Verify your account','تحقق من حسابك'):t('Sign in with mobile','تسجيل الدخول بالجوال'))+'</h3>'+ (recoveryChallenge?'<label>'+t('Access code','رمز الدخول')+'<input name="code" type="text" inputmode="numeric" pattern="[0-9]{6}" autocomplete="off" required maxlength="6"></label>':'<label>'+t('Mobile number','رقم الجوال')+'<input name="mobile" type="tel" autocomplete="off" required maxlength="32" placeholder="0500000001" dir="ltr"'+(inChat&&typedMobile?' value="'+esc(typedMobile)+'"':'')+'></label>')+'<button class="btn primary" type="submit">'+(recoveryChallenge?(inChat?t('Verify & continue','تحقق وتابع'):t('Verify','تحقق')):t('Continue','متابعة'))+'</button><details class="sample-account"><summary>'+t('Try a sample account','جرّب حسابًا نموذجيًا')+'</summary><p dir="auto">'+t('Layan Allhidaan · 0500000001 · Access code 246810. No SMS is sent.','ليان اللحيدان · 0500000001 · رمز الدخول 246810. لا تُرسل رسالة نصية.')+'</p></details>'+'</form>'}
document.addEventListener('submit',async e=>{
 if(!e.target.matches('[data-recovery-form]'))return;
 e.preventDefault();
 if(identityBusy||assistantBusy)return;
 const form=e.target, inChat=form.hasAttribute('data-chat-recovery'), button=form.querySelector('button');
 const data=new FormData(form); let resume=null;
 identityBusy=true; button.disabled=true;
 try {
   if(recoveryChallenge){
     const session=await API.request('identity/verify','POST',{challenge_id:recoveryChallenge,code:data.get('code'),resume_pending:inChat});
     resume=session.resume_message||null;
     applySession(session);typedMobile='';
   }else{
     recoveryChallenge=(await API.request('identity/start','POST',{mobile:data.get('mobile')})).challenge_id;
   }
 }catch{
   toast('Verification failed. Try again.','تعذر التحقق. حاول مرة أخرى.');
   recoveryChallenge=null;
 }finally{
   identityBusy=false;
   render(false);
   renderChat();
   if(inChat && !verified){const surface=$('#assistantDialog')?.open?$('#assistantDialog'):$('#main');surface?.querySelector('[data-chat-recovery] input')?.focus();}
 }
 if(inChat&&resume&&verified)await sendChatMessage(resume);
});
function claimKind(kind){return kind==='return'?t('Return request','طلب إرجاع'):t('Warranty request','طلب ضمان')}
function claimReason(code){return code==='unopened'?t('Unopened item','منتج غير مفتوح'):code==='device_fault'?t('Reported device fault','عطل في الجهاز') : ''}
function claimCard(c,context='chat'){
 const o=orders.find(o=>o.id===c.order_id), item=o?.lines.find(l=>l.item_id===c.item_id);
 const current=claims.find(x=>x.id===c.id);if(current)c=current;
 const withdrawn=c.status==='withdrawn';
 const name=c.product_name||item?.product?.name||item?.id;
 const date=c.submitted_at&&Number.isFinite(Date.parse(c.submitted_at))?new Intl.DateTimeFormat(lang==='ar'?'ar-SA':'en-SA',{dateStyle:'medium',calendar:'gregory'}).format(new Date(c.submitted_at)):'';
 return '<article class="claim-record"><div class="claim-record-head"><span class="claim-icon">'+icon('shield')+'</span><div><strong>'+esc(claimKind(c.kind))+'</strong><small><bdi>'+esc(c.id)+'</bdi></small></div><span class="claim-status">'+(withdrawn?t('Withdrawn','مسحوبة'):t('Submitted for review','مقدمة للمراجعة'))+'</span></div>'+(name?'<p class="claim-product">'+esc(name)+'</p>':'')+(c.details?'<div class="claim-detail"><small>'+t('Reported issue','المشكلة المبلّغ عنها')+'</small><strong>'+esc(c.details.issue)+'</strong><p>'+esc(c.details.description)+'</p></div>':c.kind==='warranty'?'<p class="small">'+t('No detailed description was recorded.','لم يُسجل وصف تفصيلي.')+'</p>':'')+(date?'<small>'+t('Submitted','تاريخ التقديم')+' · '+esc(date)+'</small>':'')+timelineSteps([{label:t('Submitted','تم التقديم'),detail:t('Request recorded','تم تسجيل الطلب')},withdrawn?{label:t('Withdrawn','تم السحب'),detail:t('Request closed','أُغلقت المطالبة')}:{label:t('Awaiting review','بانتظار المراجعة'),detail:t('No decision yet','لا يوجد قرار بعد')}],withdrawn?2:1,'claim-timeline')+'<p class="small">'+(withdrawn?t('This request is closed.','أُغلق هذا الطلب.'):t('Awaiting a review decision.','بانتظار قرار المراجعة.'))+'</p>'+(context==='order'?'':link(t('View order','عرض الطلب'),url('order/'+encodeURIComponent(c.order_id)),'btn outline','arrow'))+'</article>';
}
function claimsSection(id=null){
 const items=claims.filter(c=>!id||c.order_id===id);
 return '<section class="claim-section"><div class="section-head"><h2>'+t('Support requests','طلبات الدعم')+'</h2><span class="muted">'+items.length+'</span></div>'+(items.length?'<div class="claim-grid">'+items.map(c=>claimCard(c,id?'order':'orders')).join('')+'</div>':'<p class="muted">'+t('No support requests yet.','لا توجد طلبات دعم بعد.')+'</p>')+'</section>';
}
// When the customer can expect the order, or when it arrived. Dates in the shop's locale.
function fmtDay(iso){return new Intl.DateTimeFormat(lang==='ar'?'ar-SA':'en-SA',{weekday:'short',day:'numeric',month:'short',calendar:'gregory'}).format(new Date(iso))}
function orderWhen(o){
 if(o.status==='cancelled')return o.cancelled_at?t('Cancelled ','أُلغي ')+fmtDay(o.cancelled_at):'';
 if(o.status==='completed')return o.delivered_at?(o.delivery==='pickup'?t('Collected ','تم الاستلام '):t('Delivered ','تم التوصيل '))+fmtDay(o.delivered_at):'';
 if(!o.estimated_delivery_at)return '';
 return (o.delivery==='pickup'?t('Ready for pickup by ','جاهز للاستلام بحلول '):t('Arrives by ','يصل بحلول '))+fmtDay(o.estimated_delivery_at);
}
function ordersPage(){
 const title='<div class="page-head">'+breadcrumb([[t('My orders','طلباتي'),null]])+'<h1>'+t('My orders.','طلباتي.')+'</h1><p>'+t('Track and review your purchases.','تابع مشترياتك وراجعها.')+'</p></div>';
 if(!verified)return '<div class="shell orders-page">'+title+'<div class="account-layout"><section class="account-panel"><span class="account-symbol">'+icon('user')+'</span><h2>'+t('Access your orders','ادخل إلى طلباتك')+'</h2><p>'+t('Sign in with your mobile or create an account.','سجّل الدخول بالجوال أو أنشئ حسابًا.')+'</p>'+accountAccess()+'</section><aside class="account-help"><span class="support-symbol">'+icon('shield')+'</span><h3>'+t('Your order information','معلومات طلبك')+'</h3><p>'+t('Your orders and support requests are linked to your account.','ترتبط طلباتك ومطالبات الدعم بحسابك.')+'</p>'+link(t('Get help','احصل على المساعدة'),url('support'),'btn outline','arrow')+'</aside></div></div>';
 const rows=[...orders].sort((a,b)=>String(b.created).localeCompare(String(a.created))).map(o=>{
 const date=new Intl.DateTimeFormat(lang==='ar'?'ar-SA':'en-SA',{dateStyle:'medium',calendar:'gregory'}).format(new Date(o.created));
 const stage=o.status==='cancelled'?0:Math.max(1,['received','preparing','dispatched','completed'].indexOf(o.status)+1);const statusLabel=chatStatus(o);
 const items=o.lines.map(l=>{const p=l.product||get(l.id);return '<div class="order-record-item">'+media(p,'catalog',{variant:l.color})+'<div class="record-item-info"><h3><bdi>'+esc(p.name)+'</bdi></h3><p>'+esc(L(p.colors[l.color]))+' · <bdi>'+esc(p.options[l.option].label)+'</bdi></p><span>'+t('Qty: ','الكمية: ')+l.qty+'</span></div></div>'}).join('');
 return '<article class="order-record"><div class="order-record-header"><div class="record-identity"><span class="record-label">'+t('Order','الطلب')+'</span><h3><bdi>'+esc(o.id)+'</bdi></h3><div class="order-meta"><span>'+date+'</span><span>·</span><span>'+itemCount(o.lines)+'</span></div></div><div class="record-status"><div class="record-progress-title"><strong>'+icon(o.status==='cancelled'?'close':'check')+esc(statusLabel)+'</strong><span>'+ (o.status==='cancelled'?'':stage+t(' of 4',' من 4'))+'</span></div><div class="record-progress-track" role="progressbar" aria-label="'+t('Order progress','تقدم الطلب')+'" aria-valuemin="0" aria-valuemax="4" aria-valuenow="'+stage+'" aria-valuetext="'+esc(statusLabel)+'">'+Array.from({length:4},(_,i)=>'<span class="'+(i<stage?'filled':'')+'"></span>').join('')+'</div>'+(orderWhen(o)?'<span class="record-eta">'+icon('box')+esc(orderWhen(o))+'</span>':'')+(o.payment?'<span class="record-progress-caption">'+esc(paymentLabel(o))+'</span>':'')+'</div></div><div class="order-record-items">'+items+'</div>'+(claims.some(c=>c.order_id===o.id)?'<div class="order-claim-indicator">'+icon('check')+t('Support requests · View order for details','طلبات دعم · التفاصيل في الطلب')+'</div>':'')+'<div class="order-record-footer"><div class="record-total"><span>'+t('Order total','إجمالي الطلب')+'</span><strong><bdi>'+price(total(o.lines))+'</bdi></strong></div>'+link(t('View order','عرض الطلب'),url('order/'+o.id),'btn secondary','arrow')+'</div></article>';
 }).join('');
 return '<div class="shell orders-page">'+title+'<div class="account-bar"><span class="account-symbol">'+icon('user')+'</span><div><h3>'+esc(accountName||t('Voltix customer','عميل Voltix'))+'</h3><p>'+t('Mobile: ','الجوال: ')+esc(demoMobile||'')+(accountCity?' · '+esc(accountCity):'')+'</p>'+(recoveryCode?'<p>'+t('Save your access code: ','احفظ رمز الدخول: ')+esc(recoveryCode)+'</p>':'')+'</div>'+btn(t('Sign out','تسجيل الخروج'),'demo-logout','outline')+'</div><section class="orders-history"><div class="section-head"><h2>'+t('Order history','سجل الطلبات')+'</h2><span class="muted">'+orders.length+' '+(orders.length===1?t('order','طلب'):t('orders','طلبات'))+'</span></div>'+(orders.length?'<div class="order-list">'+rows+'</div>':empty(t('No orders yet','لا توجد طلبات'),t('Your orders will appear here.','ستظهر طلباتك هنا.')))+'</section>'+claimsSection()+'</div>';
}
function orderPage(id,created){const o=verified?orders.find(o=>o.id===id):null;if(!o)return '<div class="shell"><div class="page-head"><h1>'+t('Order unavailable','الطلب غير متاح')+'</h1></div>'+empty(t('Sign in required','يتطلب تسجيل الدخول'),t('Open My Orders to continue.','افتح طلباتي للمتابعة.'),'orders',t('My orders','طلباتي'))+'</div>';
 const steps=[[t('Order received','تم استلام الطلب'),t('Order accepted.','تم قبول الطلب.')],[t('Preparing','التجهيز'),t('Not started.','لم يبدأ.')],[o.delivery==='pickup'?t('Ready for pickup','جاهز للاستلام'):t('Dispatched','تم الشحن'),t('Not started.','لم يبدأ.')],[t('Completed','مكتمل'),t('Awaiting completion.','بانتظار الاكتمال.')]];
 const stage=o.status==='cancelled'?0:Math.max(1,['received','preparing','dispatched','completed'].indexOf(o.status)+1);
 const title=created?purchaseHead(2,t('Order received.','تم استلام الطلب.'),t('Your order has been created.','تم إنشاء طلبك.'),[[t('My orders','طلباتي'),url('orders')],[t('Confirmation','التأكيد'),null]]):'<div class="page-head purchase-head">'+breadcrumb([[t('My orders','طلباتي'),url('orders')],[o.id,null]])+'<h1>'+t('Order details.','تفاصيل الطلب.')+'</h1></div>';
 return '<div class="shell purchase-shell">'+title+'<div class="confirmation-banner"><span class="confirmation-icon">'+icon('check')+'</span><div><h2>'+ esc(chatStatus(o))+'</h2><p><bdi>'+esc(o.id)+'</bdi> · '+new Intl.DateTimeFormat(lang==='ar'?'ar-SA':'en-SA',{dateStyle:'medium',calendar:'gregory'}).format(new Date(o.created))+'</p></div>'+link(t('My orders','طلباتي'),url('orders'),'btn secondary','arrow')+'</div><div class="purchase-grid"><div class="purchase-main"><section class="purchase-panel"><div class="panel-heading"><h2>'+t('Delivery timeline','مراحل التوصيل')+'</h2><span>'+ (o.delivery==='pickup'?t('Store pickup','استلام من المتجر'):t('Delivery','توصيل'))+'</span></div><div class="timeline purchase-timeline">'+(o.status==='cancelled'?'<div class="cancelled-note">'+icon('close')+' '+t('Order cancelled','تم إلغاء الطلب')+'</div>':steps.map(([l,b],i)=>'<div class="timeline-row"><span class="timeline-dot '+(i<stage?'done':'')+'">'+(i<stage?icon('check'):'')+'</span><div><h3>'+l+'</h3><p>'+(i<stage?t('Complete','مكتمل'):b)+'</p></div></div>').join(''))+(o.estimated_delivery_at&&o.status!=='cancelled'&&o.status!=='completed'?'<p class="timeline-eta">'+esc(orderWhen(o))+'</p>':'')+'</div></section>'+itemList(o.lines,false)+claimsSection(o.id)+'</div><aside class="summary purchase-summary"><h2>'+t('Order summary','ملخص الطلب')+'</h2><div class="sumrow"><span>'+t('Quantity','الكمية')+'</span><strong>'+itemCount(o.lines)+'</strong></div><div class="sumrow"><span>'+t('Payment','الدفع')+'</span><strong>'+esc(paymentLabel(o))+'</strong></div><div class="sumrow total"><span>'+t('Total','الإجمالي')+'</span><bdi>'+price(total(o.lines))+'</bdi></div><div class="purchase-note">'+icon('shield')+'<span>'+t('No real charges','لا تحصيل حقيقي')+'</span></div>'+link(t('Continue shopping','متابعة التسوق'),url('store'),'btn primary','arrow')+link(t('Support options','خيارات الدعم'),url('support'),'btn outline','arrow')+'</aside></div></div>';
}
const SERVICE_TOPICS=Object.fromEntries(ARTICLES.map(a=>[a.id,a]));
function serviceCard(a,active=false){
 const m=SERVICE_TOPICS[a.id];return '<a class="support-card '+(active?'is-current':'')+'" data-tone="'+m.tone+'" href="'+url('article/'+a.id)+'" '+(active?'aria-current="page"':'')+'><span class="support-symbol">'+icon(m.icon)+'</span><div class="support-copy"><h3>'+esc(A(a.title))+'</h3><p>'+esc(A(m.desc))+'</p></div><span class="support-arrow">'+icon('chevron')+'</span></a>';
}
function serviceAssistant(){return '<aside class="service-assistant"><span class="service-assistant-icon">'+icon('chat')+'</span><div><h2>Voltix Assistant</h2><p>'+(agentEnabled?t('Ask about a product, an order, a return or a device problem.','اسأل عن منتج أو طلب أو إرجاع أو مشكلة في جهازك.'):t('Assistant is disabled in the current server session.','المساعد غير مفعّل في جلسة الخادم الحالية.'))+'</p></div>'+link(t('Open assistant','فتح المساعد'),url('assistant'),'btn light','arrow')+'</aside>'}
function supportPage(){return '<div class="shell service-page"><div class="page-head">'+breadcrumb([[t('Support','الدعم'),null]])+'<h1>'+t('How can we help?','كيف نساعدك؟')+'</h1><p>'+t('Support for all your devices and purchases.','الدعم لجميع أجهزتك ومشترياتك.')+'</p></div><section class="service-topics"><div class="section-head"><h2>'+t('Find answers by topic','ابحث عن إجابتك حسب الموضوع')+'</h2></div><div class="support-grid">'+ARTICLES.map(a=>serviceCard(a)).join('')+'</div></section>'+serviceAssistant()+'</div>'}
function articlePage(id){const a=SERVICE_TOPICS[id];if(!a)return notFound();const m=SERVICE_TOPICS[id];return '<div class="shell service-page"><div class="page-head">'+breadcrumb([[t('Support','الدعم'),url('support')],[A(a.title),null]])+'<h1>'+t('Support','الدعم')+'</h1></div><div class="service-layout"><div class="service-sidebar"><nav class="service-nav" aria-label="'+t('Support topics','مواضيع الدعم')+'">'+ARTICLES.map(x=>serviceCard(x,x.id===id)).join('')+'</nav>'+serviceAssistant()+'</div><div class="service-main"><article class="service-detail" data-tone="'+m.tone+'"><div class="service-detail-head"><span class="support-symbol">'+icon(m.icon)+'</span><div><h2>'+esc(A(a.title))+'</h2><p>'+esc(A(m.desc))+'</p></div></div><div class="service-detail-body"><div class="policy-copy">'+richText(A(a.body))+'</div><div class="actions">'+link(A(m.action),url(m.route),'btn primary','arrow')+'</div></div></article></div></div></div>'}
function assistantSurface(dialog=false){if(agentEnabled)return connectedAssistant(dialog);return '<div class="assistant-surface"><div class="assistant-top"><div style="display:flex;align-items:center;gap:12px"><span class="assistant-icon">'+icon('chat')+'</span><div><h2>Voltix Assistant</h2><span>'+t('Assistant disabled','المساعد غير مفعّل')+'</span></div></div>'+(dialog?ib('close',t('Close','إغلاق'),'close-assistant'):link(t('Help center','مركز المساعدة'),url('support'),'link',''))+'</div><div class="assistant-body"><h2>'+t('How can we help?','كيف نساعدك؟')+'</h2><p>'+t('The store was started without inference. Stop the running server, launch Voltix with the assistant enabled, and refresh this page.','تم تشغيل المتجر بدون تفعيل الموديل. أوقف الخادم الحالي، ثم شغّل Voltix مع تفعيل المساعد وحدّث الصفحة.')+'</p><pre class="launch-command" dir="ltr">powershell -ExecutionPolicy Bypass -File .\\Start-Voltix.ps1 -Agent</pre><p>'+t('Enter your OpenRouter key in the terminal window when asked. Never share it in chat.','أدخل مفتاح OpenRouter في نافذة الطرفية عند الطلب. لا تشاركه في المحادثة.')+'</p><div class="assistant-links">'+[[t('Find a product','ابحث عن منتج'),'search'],[t('View my orders','عرض طلباتي'),'orders'],[t('Returns & warranty','الإرجاع والضمان'),'support']].map(([l,p])=>'<a href="'+url(p)+'" '+(dialog?'data-close-dialog="true"':'')+'>'+l+icon('arrow')+'</a>').join('')+'</div></div><div class="composer"><textarea aria-label="'+t('Message to assistant','رسالة للمساعد')+'" rows="2" disabled placeholder="'+t('Start the assistant to send messages.','فعّل المساعد لإرسال الرسائل.')+'"></textarea><p class="small">'+t('No AI responses are simulated.','لا تتم محاكاة ردود الذكاء الاصطناعي.')+'</p>'+(dialog?link(t('Open full assistant','فتح المساعد الكامل'),url('assistant'),'link'):'')+'</div></div>'}
function notFound(){return '<div class="shell"><div class="page-head"><h1>'+t('Page not found','الصفحة غير موجودة')+'</h1></div>'+empty(t('Let’s get back to the store.','لنعد إلى المتجر.'),'')+'</div>'}
// A bag link made by an AI app (prepare_cart): id.color.option.qty, comma separated. Only valid, in-stock lines are kept.
function sharedBag(text){const out=[],seen=new Set();for(const part of String(text||'').split(',').slice(0,30)){const [id,c,o,q]=part.split('.');const p=get(id),color=+c,option=+o,qty=+q;if(!p?.available||!Number.isInteger(color)||!Number.isInteger(option)||!Number.isInteger(qty)||color<0||option<0||color>=p.colors.length||option>=p.options.length||qty<1||qty>9||seen.has(id+'.'+color+'.'+option))continue;seen.add(id+'.'+color+'.'+option);out.push({id,color,option,qty})}return out}
function render(animate=true){
 document.documentElement.lang=lang;document.documentElement.dir=lang==='ar'?'rtl':'ltr';const {path,params}=route(),[r,id]=path;
 if(r==='cart'&&params.has('items')){const shared=sharedBag(params.get('items'));history.replaceState(null,'','#/cart');if(shared.length){cart=shared;checkoutRequest=null;write('cart',cart);toast('Your bag is ready. Review it, then check out.','حقيبتك جاهزة. راجعها ثم أكمل الطلب.')}else toast('Those items are no longer available.','هذه المنتجات لم تعد متوفرة.');return render(animate)}
 header();footer();const main=$('#main');const key=path.join('/')+'?'+params.toString();
 if(key!==sessionRoute){if(['store','category','search'].includes(r))resetFilters(r==='category'?id:'all',params);if(r==='product')selected={color:0,option:0,angle:'catalog'};sessionRoute=key}
 let markup='';switch(r){case undefined:markup=home();break;case 'store':case 'search':case 'category':markup=r==='category'&&!cat(id)?notFound():storePage(r,id);break;case 'product':markup=productPage(get(id));break;case 'compare':markup=comparePage();break;case 'cart':markup=cartPage();break;case 'checkout':markup=checkoutPage();break;case 'orders':markup=ordersPage();break;case 'order':markup=orderPage(id,params.has('created'));break;case 'support':markup=supportPage();break;case 'article':markup=articlePage(id);break;case 'assistant':markup='<div class="assistant-layout shell">'+assistantSurface()+'</div>';break;default:markup=notFound()}
 main.innerHTML=markup;if(animate){main.classList.remove('route-enter');void main.offsetWidth;main.classList.add('route-enter')}
 updateResults();updateDock();observeReveals();document.title=(r? r.charAt(0).toUpperCase()+r.slice(1)+' — ':'')+'Voltix';
}
function observeReveals(){revealObserver?.disconnect();if(matchMedia('(prefers-reduced-motion: reduce)').matches||!('IntersectionObserver'in window))return;revealObserver=new IntersectionObserver(entries=>{entries.forEach(e=>{if(e.isIntersecting){e.target.classList.remove('pending');e.target.classList.add('entered');revealObserver.unobserve(e.target)}})},{rootMargin:'0px 0px 40px 0px',threshold:.05});$$('.reveal').forEach(el=>{if(el.getBoundingClientRect().top>innerHeight+30)el.classList.add('pending');revealObserver.observe(el)})}
function openAssistant(){const d=$('#assistantDialog');d.innerHTML=assistantSurface(true);if(!d.open)d.showModal();const body=d.querySelector('.assistant-body');if(body)body.scrollTop=body.scrollHeight}
function closeAssistant(){const d=$('#assistantDialog');if(d.open)d.close()}
function refreshProduct(action,val){const p=get(route().path[1]);if(!p)return;if(action==='color')selected.color=val;if(action==='option')selected.option=val;if(action==='angle')selected.angle=val;const oldY=window.scrollY;render(false);window.scrollTo(0,oldY);const focus=action==='angle'?'[data-angle="'+selected.angle+'"]':'[data-action="'+action+'"][data-index="'+val+'"]';$(focus)?.focus({preventScroll:true});$('#mainPhoto')?.animate([{opacity:.5,transform:'scale(.99)'},{opacity:1,transform:'none'}],{duration:matchMedia('(prefers-reduced-motion: reduce)').matches?0:250,easing:'ease-out'})}
function refreshFilterPanel(){const el=$('#filters');if(el)el.outerHTML=listFilters();updateResults()}
document.addEventListener('click',e=>{
 if(!e.target.closest('.sort-menu'))$('.sort-menu[open]')?.removeAttribute('open');
 const a=e.target.closest('a[href^="#/"]');if(a&&$('#assistantDialog').open)closeAssistant();
 const b=e.target.closest('[data-action]');if(!b||b.disabled)return;const {action,id,index,category,angle,term,delta}=b.dataset;
 switch(action){
 case 'menu':{const nav=$('#mobileNav');const opened=nav.classList.toggle('open');b.setAttribute('aria-expanded',opened);break}
 case 'language':lang=lang==='en'?'ar':'en';write('lang',lang);render(false);if($('#assistantDialog').open)$('#assistantDialog').innerHTML=assistantSurface(true);break;
 case 'search':navigate('search');setTimeout(()=>$('#query')?.focus(),50);break;
 case 'assistant':openAssistant();break;case 'close-assistant':closeAssistant();break;
 case 'hero-prev':case 'hero-next':case 'hero-select':heroIndex=action==='hero-select'?Number(index):(heroIndex+(action==='hero-next'?1:-1)+CAMPAIGNS.length)%CAMPAIGNS.length;$('#heroWrap').innerHTML=hero();$('[data-action="hero-select"][data-index="'+heroIndex+'"]')?.focus({preventScroll:true});break;
 
 case 'toggle-filters':mobileFilters=!mobileFilters;$('#filters').classList.toggle('open',mobileFilters);b.setAttribute('aria-expanded',mobileFilters);break;
 case 'reset-filters':resetFilters(route().path[0]==='category'?route().path[1]:'all');render(false);$('#query')?.focus();break;
 case 'sort-option':filters.sort=id;{const w=b.closest('.sort-wrap');w.outerHTML=sortControl();$('.sort-menu summary')?.focus();updateResults()}break;
 case 'search-term':filters.query=term;$('#query').value=term;updateResults();$('#query').focus();break;
 case 'clear-query':filters.query='';if($('#query')){$('#query').value='';$('#query').focus()}updateResults();break;
 case 'clear-facets':filters.category=route().path[0]==='category'?route().path[1]:'all';filters.brands=[];filters.max=catalogMax;filters.stock=false;refreshFilterPanel();break;
 case 'remove-filter':if(b.dataset.kind==='brand')filters.brands=filters.brands.filter(x=>x!==b.dataset.value);if(b.dataset.kind==='stock')filters.stock=false;if(b.dataset.kind==='price')filters.max=catalogMax;refreshFilterPanel();break;
 case 'color':case 'option':refreshProduct(action,Number(index));break;case 'angle':refreshProduct(action,angle);break;
 case 'add-cart':addCart(id);break;case 'compare-product':compareToggle(id);break;
 case 'clear-compare':comparison=[];write('compare',comparison);render(false);break;
 case 'qty':{checkoutRequest=null;let l=cart[Number(index)];if(!l)break;l.qty=Math.min(9,Math.max(1,l.qty+Number(delta)));write('cart',cart);render(false);const q=$('[data-action="qty"][data-index="'+index+'"][data-delta="'+delta+'"]');if(q&&!q.disabled)q.focus({preventScroll:true});else $('[data-action="qty"][data-index="'+index+'"][data-delta="'+(-Number(delta))+'"]')?.focus({preventScroll:true});break}
 case 'remove-cart':checkoutRequest=null;cart.splice(Number(index),1);write('cart',cart);render(false);($('[data-action="remove-cart"][data-index="'+Math.min(Number(index),cart.length-1)+'"]')||$('.purchase-shell .empty .btn'))?.focus({preventScroll:true});break;
 case 'place-order':placeOrder();break;
 case 'retry-chat':if(chatDraft&&!assistantBusy)sendChatMessage(chatDraft);break;
 case 'new-chat':if(!assistantBusy&&!claimBusy&&!identityBusy&&!historyBusy){chatResetOpen=true;renderChat(false);$('[data-action="cancel-new-chat"]',($('#assistantDialog')?.open?$('#assistantDialog'):$('#main')))?.focus()}break;
 case 'cancel-new-chat':chatResetOpen=false;renderChat(false);break;
 case 'confirm-new-chat':clearChat();break;
 case 'older-chat':loadOlderChat();break;
 case 'chat-draft':setChatDraft(b.dataset.draft||'');break;
 case 'chat-other':setChatDraft('');break;
 case 'chat-create-account':navigate('orders');accountMode='register';render(false);break;
 case 'demo-login':navigate('orders');break;
 case 'account-mode':accountMode=b.dataset.value==='register'?'register':'signin';recoveryChallenge=null;render(false);$('[data-action=account-mode][aria-pressed=true]')?.focus();break;
 case 'demo-logout':demoLogout();break;
 }
});
document.addEventListener('input',e=>{if(e.target.id==='query'){filters.query=e.target.value;updateResults()}if(e.target.id==='priceRange'){filters.max=Number(e.target.value);updateResults()}});
document.addEventListener('change',e=>{const x=e.target;if(x.name==='delivery'&&x.checked&&route().path[0]==='checkout'){checkoutRequest=null;deliveryChoice=x.value;paymentChoice='online';render(false);}if(x.name==='payment_method'&&x.checked&&!x.closest('[data-commerce-form]')&&route().path[0]==='checkout'){checkoutRequest=null;paymentChoice=x.value;}if(x.dataset.compare){compareToggle(x.dataset.compare);x.checked=comparison.includes(x.dataset.compare)}if(x.dataset.brand){filters.brands=x.checked?[...new Set([...filters.brands,x.dataset.brand])]:filters.brands.filter(b=>b!==x.dataset.brand);updateResults()}if(x.id==='categoryFilter'){filters.category=x.value;filters.brands=filters.brands.filter(b=>CATALOG.some(p=>p.brand===b&&(filters.category==='all'||p.category===filters.category)));refreshFilterPanel();$('#categoryFilter')?.focus();}if(x.id==='sort'){filters.sort=x.value;updateResults()}if(x.id==='stockFilter'){filters.stock=x.checked;updateResults()}});
$('#assistantDialog').addEventListener('click',e=>{if(e.target===$('#assistantDialog'))closeAssistant()});
window.addEventListener('hashchange',()=>{closeAssistant();render();window.scrollTo(0,0);$('#main').focus({preventScroll:true})});

document.addEventListener('keydown',e=>{if(e.key==='Escape'){const m=$('.sort-menu[open]');if(m){m.open=false;m.querySelector('summary').focus()}}});

function inlineMarkdown(value){
 return esc(value).replace(/\*\*([^*\n]+)\*\*/g,'<strong>$1</strong>').replace(/`([^`\n]+)`/g,'<code>$1</code>');
}
function markdownRow(line){
 const raw=(line||'').trim();
 if(!raw.startsWith('|')||!raw.endsWith('|'))return [];
 return raw.slice(1,-1).split('|').map(x=>x.trim());
}
function richText(value){
 const source=String(value||'').replace(/\r\n?/g,'\n').replace(/\s+•\s+/g,'\n- '), lines=source.split('\n');
 let out='', list='', paragraph=[];
 const flush=()=>{if(paragraph.length){out+='<p dir="auto">'+paragraph.map(inlineMarkdown).join('<br>')+'</p>';paragraph=[]}};
 const closeList=()=>{if(list){out+='</'+list+'>';list=''}};
 for(let i=0;i<lines.length;i++){
   const raw=lines[i], header=markdownRow(raw), divider=markdownRow(lines[i+1]);
   if(header.length>=2&&header.length<=12&&header.length===divider.length&&divider.every(v=>/^:?-{3,}:?$/.test(v))){
     const rows=[];
     let j=i+2;
     while(j<lines.length){
       const cells=markdownRow(lines[j]);
       if(cells.length!==header.length)break;
       rows.push(cells);j++;
     }
     if(rows.length){
       flush();closeList();
       out+='<div class="chat-compare" tabindex="0"><table class="chat-compare-table"><thead><tr>'+header.map(h=>'<th scope="col">'+inlineMarkdown(h)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(row=>'<tr>'+row.map((v,k)=>k===0?'<th scope="row">'+inlineMarkdown(v)+'</th>':'<td>'+inlineMarkdown(v)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
       i=j-1;continue;
     }
   }
   const line=raw.trim(); if(!line){flush();closeList();continue}
   const item=line.match(/^([-*•]|\d+[.)])\s+(.+)$/);
   if(item){flush();const tag=/^\d/.test(item[1])?'ol':'ul';if(list!==tag){closeList();list=tag;out+='<'+tag+' dir="auto">'}out+='<li>'+inlineMarkdown(item[2])+'</li>';continue}
   closeList();const heading=line.match(/^#{1,4}\s+(.+)$/);
   if(heading){flush();out+='<h3 dir="auto">'+inlineMarkdown(heading[1])+'</h3>'}else paragraph.push(line);
 }
 flush();closeList();return out;
}
function timelineSteps(steps,completed,extra=''){
 return '<ol class="chat-timeline '+extra+'">'+steps.map((step,i)=>'<li class="'+(i<completed?'done':i===completed?'current':'pending')+'" '+(i===completed?'aria-current="step"':'')+'><span class="step-dot">'+(i<completed?icon('check'):'')+'</span><div><strong>'+esc(step.label)+'</strong>'+(step.detail?'<small>'+esc(step.detail)+'</small>':'')+'</div></li>').join('')+'</ol>';
}
function orderTimeline(o){
 if(o.status==='cancelled')return '<div class="cancelled-note">'+icon('close')+t('Order cancelled','تم إلغاء الطلب')+'</div>';
 const labels=[t('Order received','تم استلام الطلب'),t('Preparing','التجهيز'),o.delivery==='pickup'?t('Ready for pickup','جاهز للاستلام'):t('Dispatched','تم الشحن'),t('Completed','مكتمل')];
 const step=chatStages.indexOf(o.status);
 return timelineSteps(labels.map((label,i)=>({label,detail:i===step&&step!==3?t('Current status','الحالة الحالية'):''})),step===3?4:Math.max(0,step));
}
function archivedChoices(choices,nextText=''){
 return '<div class="chat-choices archived-choices" aria-label="'+t('Earlier suggested replies','الردود المقترحة السابقة')+'">'+choices.map(x=>'<span class="chat-choice'+(nextText===x.draft?' selected-reply':'')+'">'+esc(x.label)+(nextText===x.draft?icon('check'):'')+'</span>').join('')+'</div>';
}
function choiceButtons(choices, other=true){
 return '<div class="chat-choices" aria-label="'+t('Suggested replies','ردود مقترحة')+'">'+choices.map(x=>'<button type="button" class="chat-choice" data-action="chat-draft" data-draft="'+esc(x.draft)+'">'+esc(x.label)+icon('arrow')+'</button>').join('')+(other?'<button type="button" class="chat-choice other" data-action="chat-other">'+t('Other…','أخرى…')+'</button>':'')+'</div>';
}
function welcomeChat(){
 const options=[
 {label:t('Find a device','ابحث عن جهاز'),draft:t('Help me find a device that suits my needs.','ساعدني في اختيار جهاز يناسب احتياجاتي.')},
 {label:t('Compare products','قارن المنتجات'),draft:t('Help me compare two products.','ساعدني في مقارنة منتجين.')},
 {label:t('Track my orders','تابع طلباتي'),draft:t('What is the status of my current orders?','ما حالة طلباتي الحالية؟')},
 {label:t('Get support','احصل على الدعم'),draft:t('I need help with a product I purchased.','أحتاج إلى مساعدة بشأن منتج اشتريته.')}];
 return '<div class="chat-empty"><span class="welcome-mark">'+icon('chat')+'</span><h2>'+t('How can we help?','كيف نساعدك؟')+'</h2><p>'+t('Find a device, track an order or get support.','ابحث عن جهاز أو تابع طلبًا أو احصل على الدعم.')+'</p>'+choiceButtons(options,false)+'</div>';
}
function chatProgressLabel(e){
 const toolLabels={prepare_claim_withdrawal:t('Reviewing support request','أراجع طلب الدعم'),search_products:t('Checking the catalog','أبحث في الكتالوج'),search_knowledge:t('Checking support policies','أراجع سياسات الدعم'),find_customer_orders:t('Looking up your orders','أبحث عن طلباتك'),get_order:t('Checking order details','أراجع تفاصيل الطلب'),prepare_claim:t('Preparing a claim draft','أجهز مسودة المطالبة'),list_claims:t('Checking support requests','أراجع طلبات الدعم'),prepare_demo_checkout:t('Preparing your quote','أجهز عرض الشراء'),prepare_demo_cancellation:t('Checking cancellation eligibility','أتحقق من إمكانية الإلغاء')};
 return e.stage==='tool'?(toolLabels[e.tool]||t('Using a Voltix tool','أستخدم إحدى أدوات Voltix')):e.stage==='validating'?t('Checking the response','أراجع الرد'):e.stage==='connecting'?t('Connecting','جاري الاتصال'):t('Thinking','أفكر في طلبك');
}
function workingRow(){
 return '<div class="chat-working" role="status"><span class="working-pulse" aria-hidden="true"></span><span data-chat-stage>'+esc(chatProgressLabel(chatStage))+'</span><span class="working-dots" aria-hidden="true"><i></i><i></i><i></i></span></div>';
}
function activeChatSurface(){const dialog=$('#assistantDialog');return dialog?.open?dialog:$('#main')}
function setChatDraft(value){
 if(assistantBusy||identityBusy||claimBusy)return;
 const textarea=activeChatSurface()?.querySelector('[data-chat-form] textarea');
 if(!textarea)return;
 chatDraft=value;textarea.value=value;textarea.focus();textarea.setSelectionRange?.(value.length,value.length);
}
function commerceCard(d,confirmed=false){
 if(d.inactive)return '<p class="chat-meta">'+t('This draft is no longer active.','لم تعد هذه المسودة فعّالة.')+'</p>';
 if(d.resolved)return '';
 const o=d.order, cancel=d.kind==='cancel', heading=confirmed?(cancel?t('Order cancelled','تم إلغاء الطلب'):t('Order placed','تم إنشاء الطلب')):(cancel?t('Review cancellation','راجع الإلغاء'):(d.supersedes?t('Review updated order','راجع طلبك المعدّل'):t('Review your order','راجع طلبك')));
 const items=o.lines.map(l=>'<div class="chat-item">'+media(l.product||get(l.id),'catalog',{variant:l.color})+'<div><strong>'+esc(l.product.name)+'</strong><small>'+esc(L(l.product.colors[l.color]))+' · '+esc(l.product.options[l.option].label)+' · '+t('Qty','الكمية')+' '+l.qty+'</small><bdi>'+price(l.unitPrice*l.qty)+'</bdi></div></div>').join('');
 const totalLine='<div class="commerce-total"><span>'+t('Order total','إجمالي الطلب')+'</span><strong>'+price(total(o.lines))+'</strong></div>';
 return '<'+(confirmed?'article':'form')+' class="chat-action commerce-card '+(confirmed?'confirmed':'')+'" '+(confirmed?'':'data-commerce-form="'+esc(d.proposal_id)+'"')+'><div class="chat-action-head"><span class="claim-draft-icon">'+icon(confirmed?'check':'bag')+'</span><div><h3>'+heading+'</h3><small>'+ (confirmed||cancel?esc(o.id):t('Checkout','إتمام الشراء'))+'</small></div></div>'+items+totalLine+'<p class="chat-meta">'+(o.delivery==='pickup'?t('Store pickup','استلام من المتجر'):t('Delivery','توصيل'))+' · '+(confirmed?esc(paymentLabel(o)):t('No real charge','لا تحصيل حقيقي'))+'</p>'+(confirmed?link(t('View order','عرض الطلب'),url('order/'+encodeURIComponent(o.id)),'btn outline','arrow'):(cancel?'':paymentOptions(o.delivery))+'<p class="chat-meta">'+t('Nothing changes until you confirm. Quote expires in 10 minutes.','لن يتغير شيء حتى تؤكد. صلاحية المسودة 10 دقائق.')+'</p><div class="claim-form-actions"><button type="submit" class="btn '+(cancel?'outline':'primary')+'" '+(claimBusy||assistantBusy?'disabled':'')+'>'+ (cancel?t('Confirm cancellation','تأكيد الإلغاء'):t('Place order','تأكيد الطلب'))+'</button>'+discardButton(d.proposal_id,'commerce')+'</div><p class="claim-error" role="status"></p>')+'</'+(confirmed?'article':'form')+'>';
}
const chatStages=['received','preparing','dispatched','completed'];
function chatStatus(o){if(o.status==='cancelled')return t('Cancelled','ملغى');if(o.status==='dispatched'&&o.delivery==='pickup')return t('Ready for pickup','جاهز للاستلام');return [t('Order received','تم استلام الطلب'),t('Preparing','قيد التجهيز'),t('Dispatched','قيد التوصيل'),(o.delivery==='pickup'?t('Collected','تم الاستلام'):t('Delivered','تم التسليم'))][Math.max(0,chatStages.indexOf(o.status))]}
function chatOrder(o,timeline=false){
 const stage=Math.max(1,chatStages.indexOf(o.status)+1);
 return '<article class="chat-order"><div class="chat-order-head"><a href="'+url('order/'+encodeURIComponent(o.id))+'"><bdi>'+esc(o.id)+'</bdi>'+icon('arrow')+'</a><span class="chat-status">'+esc(chatStatus(o))+'</span></div>'+o.lines.map(l=>'<div class="chat-item">'+media(l.product||get(l.id),'catalog',{variant:l.color})+'<div><strong>'+esc((l.product||get(l.id)).name)+'</strong><small>'+esc((l.product||get(l.id)).options[l.option].label)+' · '+t('Qty','الكمية')+' '+l.qty+'</small><bdi>'+price(l.unitPrice*l.qty)+'</bdi></div></div>').join('')+(timeline?orderTimeline(o):'')+(o.status!=='cancelled'&&o.status!=='completed'&&o.estimated_delivery_at?'<p class="chat-meta">'+esc(orderWhen(o))+'</p>':'')+(o.payment?'<p class="chat-meta">'+esc(paymentLabel(o))+'</p>':'')+(o.status==='completed'&&orderWhen(o)?'<p class="chat-meta">'+esc(orderWhen(o))+'</p>':'')+'</article>';
}
function chatProduct(p){
 const href=url('product/'+encodeURIComponent(p.id));
 return '<article class="chat-product-result"><a class="chat-product-photo" href="'+href+'" aria-label="'+esc(p.name)+'">'+media(p,'catalog',{eager:true})+'</a><div class="chat-product-copy"><small>'+esc(p.brand)+'</small><strong>'+esc(p.name)+'</strong><bdi>'+price(p.price)+'</bdi>'+(!p.available?'<span class="chat-stock">'+t('Out of stock','غير متوفر')+'</span>':'')+link(t('View product','عرض المنتج'),href,'chat-product-link','arrow')+'</div></article>';
}
function productResults(products){return products.length?'<div class="chat-product-grid" data-count="'+products.length+'">'+products.map(chatProduct).join('')+'</div>':''}
function chatComparison(products){
 if(!Array.isArray(products)||products.length<2)return productResults(products||[]);
 const specs=[...new Set(products.flatMap(p=>p.specs.map(s=>s.en)))];
 const rows=[{label:t('Base price','السعر الأساسي'),values:products.map(p=>price(p.price))},{label:t('Availability','التوفر'),values:products.map(p=>p.available?t('In stock','متوفر'):t('Out of stock','غير متوفر'))},...specs.map(key=>({label:lang==='ar'?(products.flatMap(p=>p.specs).find(s=>s.en===key)?.ar||key):key,values:products.map(p=>p.specs.find(s=>s.en===key)?.value||null)}))];
 return '<div class="chat-compare"><table class="chat-compare-table" aria-label="'+t('Product comparison','مقارنة المنتجات')+'"><thead><tr><th scope="col">'+t('Specification','المواصفة')+'</th>'+products.map(p=>'<th scope="col"><div class="compare-product-head">'+media(p)+'<strong>'+esc(p.name)+'</strong>'+link(t('View','عرض'),url('product/'+encodeURIComponent(p.id)),'chat-product-link','arrow')+'</div></th>').join('')+'</tr></thead><tbody>'+rows.map(row=>'<tr><th scope="row">'+esc(row.label)+'</th>'+row.values.map(v=>'<td>'+(v===null?'<span class="compare-missing" title="'+t('Not recorded','غير مسجل')+'">—</span>':'<bdi>'+esc(v)+'</bdi>')+'</td>').join('')+'</tr>').join('')+'</tbody></table>'+(rows.some(row=>row.values.includes(null))?'<p class="comparison-note">'+t('— Not recorded in the catalog','— غير مسجل في الكتالوج')+'</p>':'')+'</div>';
}
function claimForm(d){
 if(d.inactive)return '<p class="chat-meta">'+t('This draft is no longer active.','لم تعد هذه المسودة فعّالة.')+'</p>';
 if(d.resolved)return '';
 const item=orders.find(o=>o.id===d.order_id)?.lines.find(l=>l.item_id===d.item_id);
 const edited=claimEdits.get(d.proposal_id)||d.details||{}, required=d.kind==='warranty'?' required':'';
 return '<form class="chat-action" data-claim-form="'+esc(d.proposal_id)+'"><div class="chat-action-head"><span class="claim-draft-icon">'+icon('shield')+'</span><div><h3>'+esc(claimKind(d.kind))+'</h3><small>'+t('Review before submission','راجع قبل التقديم')+'</small></div><span class="claim-status draft">'+t('Draft','مسودة')+'</span></div>'+(item?'<div class="chat-item">'+media(item.product||get(item.id),'catalog',{variant:item.color})+'<strong>'+esc(d.product_name||d.item_id)+'</strong></div>':'<strong>'+esc(d.product_name||d.item_id)+'</strong>')+'<p class="chat-meta"><bdi>'+esc(d.order_id)+'</bdi> · '+esc(claimReason(d.reason_code))+'</p>'+(d.kind==='warranty'?'<div class="claim-fields"><label>'+t('Issue / reason','المشكلة أو السبب')+'<input maxlength="120" name="issue" value="'+esc(edited.issue||'')+'"'+required+'></label><label>'+t('Description','الوصف')+'<textarea maxlength="2000" name="description" rows="3"'+required+'>'+esc(edited.description||'')+'</textarea></label></div>':'<details class="claim-fields claim-note"'+(edited.issue?' open':'')+'><summary>'+t('Add a note (optional)','أضف ملاحظة (اختياري)')+'</summary><label>'+t('Issue / reason','المشكلة أو السبب')+'<input maxlength="120" name="issue" value="'+esc(edited.issue||'')+'"'+required+'></label><label>'+t('Description','الوصف')+'<textarea maxlength="2000" name="description" rows="3"'+required+'>'+esc(edited.description||'')+'</textarea></label></details>')+'<p class="chat-meta">'+t('No request is submitted until you confirm. Do not enter real personal or payment information.','لن تُقدَّم المطالبة حتى تؤكد. لا تدخل معلومات شخصية أو مالية حقيقية.')+'</p><div class="claim-form-actions"><button class="btn primary" type="submit" data-confirm="'+esc(d.proposal_id)+'" '+((claimBusy||assistantBusy)?'disabled':'')+'>'+t('Submit request','تقديم المطالبة')+'</button>'+discardButton(d.proposal_id,'claim')+'</div><p class="claim-error" role="status"></p></form>';
}
function chatResetPanel(){
 if(!chatResetOpen)return '';
 return '<div class="chat-reset" role="alertdialog" aria-label="'+t('Start a new conversation?','بدء محادثة جديدة؟')+'"><div><strong>'+t('Start a new conversation?','بدء محادثة جديدة؟')+'</strong><p>'+t('This clears the chat history, not your orders or claims. You stay signed in.','سيُمسح سجل المحادثة فقط دون الطلبات أو المطالبات، وستبقى جلسة حسابك.')+'</p></div><div class="chat-reset-actions">'+btn(t('Cancel','إلغاء'),'cancel-new-chat','outline')+btn(t('Start new','بدء محادثة'),'confirm-new-chat','primary')+'</div></div>';
}
function chatIdentity(){return '<span class="chat-identity '+(verified?'verified':'guest')+'">'+icon(verified?'shield':'user')+esc(verified?(accountName||t('Signed in','مسجل الدخول')):t('Guest','زائر'))+'</span>'}
function discardButton(id,kind){
 return '<button type="button" class="btn outline" data-discard-kind="'+esc(kind)+'" data-discard-id="'+esc(id)+'">'+t('Discard draft','إلغاء المسودة')+'</button>';
}
function withdrawalForm(d){
 if(d.inactive)return '<p class="chat-meta">'+t('This draft is no longer active.','لم تعد هذه المسودة فعّالة.')+'</p>';
 if(d.resolved)return '';
 const c=d.claim;
 return '<form class="chat-action" data-withdrawal-form="'+esc(d.proposal_id)+'"><div class="chat-action-head"><span class="claim-draft-icon">'+icon('shield')+'</span><div><h3>'+t('Withdraw support request','سحب طلب الدعم')+'</h3><small>'+esc(c.id)+'</small></div></div><strong>'+esc(c.product_name||c.item_id)+'</strong><p>'+t('The request will be closed. Your order remains unchanged.','سيُغلق طلب الدعم، ولن يتغير طلب الشراء.')+'</p><div class="claim-form-actions"><button type="submit" class="btn primary">'+t('Confirm withdrawal','تأكيد السحب')+'</button>'+discardButton(d.proposal_id,'withdrawal')+'</div><p class="claim-error" role="status"></p></form>';
}
function sameQuestion(left,right){
 const key=v=>String(v||'').trim().replace(/[?؟]+$/u,'').trim().toLowerCase();
 return key(left)===key(right);
}
// True when the reply text already ends with the card's question, so the card need not repeat it.
function repeatsQuestion(text,title){
 const key=v=>String(v||'').trim().replace(/[?؟.!\s]+$/u,'').replace(/\s+/g,' ').toLowerCase();
 const t=key(text), q=key(title);
 return !!q&&(t===q||t.endsWith(' '+q)||t.endsWith('.'+q)||t.endsWith('،'+q));
}
function archivedInteraction(data, hideTitle=false, nextText=''){
 const lines=String(nextText).split('\n');
 return '<section class="chat-action interactive-card archived-interaction" aria-label="'+t('Earlier choices','اختيارات سابقة')+'">'+(hideTitle?'':'<h3>'+esc(data.title)+'</h3>')+data.fields.map(f=>{
  const line=lines.find(v=>v.startsWith(f.label+': '));
  const range=f.kind==='range'&&lines.find(v=>{
   const suffix=f.unit?' '+f.unit:'';
   if(suffix&&!v.endsWith(suffix))return false;
   const n=v.slice(0,v.length-suffix.length);
   return /^\d+$/.test(n)&&Number(n)>=f.minimum&&Number(n)<=f.maximum&&(Number(n)-f.minimum)%f.step===0;
  });
  const value=line?line.slice(f.label.length+2):range||(f.kind==='text'&&data.fields.length===1?nextText:'');
  return '<div class="archived-field">'+(sameQuestion(f.label,data.title)?'':'<strong>'+esc(f.label)+'</strong>')+((f.kind==='single'||f.kind==='multiple')?'<div class="interaction-choices">'+f.options.map(o=>{
   const chosen=lines.includes(o.label)||value===o.value||(f.kind==='multiple'&&value.split(', ').includes(o.value));
   return '<span class="interaction-choice'+(chosen?' selected-reply':'')+'">'+esc(o.label)+(chosen?icon('check'):'')+'</span>';
  }).join('')+'</div>':(value?'<p dir="auto">'+esc(value)+'</p>':'<small>'+t('No recorded selection','لا يوجد اختيار مسجل')+'</small>'))+'</div>';
 }).join('')+'</section>';
}
function interactionForm(data, hideTitle=false){
 const quick=data.fields.length===1&&data.fields[0].kind==='single';
 return '<form class="chat-action interactive-card" data-chat-interaction'+(quick?' data-quick-choice':'')+'>'+(hideTitle?'':'<h3>'+esc(data.title)+'</h3>')+data.fields.map((f,i)=>{
  const name='answer-'+i, label=sameQuestion(f.label,data.title)?'':'<legend>'+esc(f.label)+'</legend>';
  if(f.kind==='single'||f.kind==='multiple')return '<fieldset aria-label="'+esc(f.label)+'" data-field-label="'+esc(f.label)+'">'+label+'<div class="interaction-choices">'+f.options.map(o=>'<label class="interaction-choice choice-tile"><input type="'+(f.kind==='single'?'radio':'checkbox')+'" name="'+name+'" value="'+esc(o.value)+'" data-reply="'+esc(o.label)+'"><span>'+esc(o.label)+'</span></label>').join('')+'</div></fieldset>';
  if(f.kind==='range')return '<fieldset aria-label="'+esc(f.label)+'" data-unit="'+esc(f.unit||'')+'" data-field-label="'+esc(f.label)+'">'+label+'<div class="range-value"><output>'+t('Not selected','لم يُحدّد')+'</output> '+esc(f.unit||'')+'</div><input type="range" data-range-name="'+name+'" min="'+f.minimum+'" max="'+f.maximum+'" step="'+f.step+'" value="'+f.minimum+'"><div class="range-limits"><span>'+f.minimum+'</span><span>'+f.maximum+'</span></div></fieldset>';
  return '<fieldset aria-label="'+esc(f.label)+'" data-field-label="'+esc(f.label)+'">'+label+'<textarea name="'+name+'" rows="2" maxlength="300" aria-label="'+esc(f.label)+'"></textarea></fieldset>';
 }).join('')+(quick?'<small class="choice-hint">'+t('Tap an option to draft your reply, or type your own.','اختر خيارًا لتجهيز ردك، أو اكتب ردك بنفسك.')+'</small></form>':'<span role="status" data-choice-error></span><div class="claim-form-actions"><button type="submit" class="btn primary">'+t('Use selections','استخدم الاختيارات')+'</button><button type="button" class="btn outline" data-action="chat-other">'+t('Other / write my own','أخرى / اكتب بنفسي')+'</button></div></form>');
}
function configurationCard(p){
 return '<form class="chat-action interactive-card configuration-card" data-product-config="'+esc(p.id)+'"><div class="chat-item">'+media(p,'catalog',{variant:0})+'<div><h3>'+esc(p.name)+'</h3><strong data-config-price>'+price(p.price)+'</strong></div></div><fieldset><legend>'+t('Finish','اللون')+'</legend><div class="interaction-choices">'+p.colors.map((c,i)=>'<label class="interaction-choice"><input type="radio" name="color" value="'+i+'" '+(p.colors.length===1?'checked':'')+' required><span><i class="finish-swatch" style="background:'+esc(c.hex)+'"></i>'+esc(L(c))+'</span></label>').join('')+'</div></fieldset><fieldset><legend>'+t('Configuration','المواصفات')+'</legend><div class="interaction-choices">'+p.options.map((o,i)=>'<label class="interaction-choice"><input type="radio" name="option" value="'+i+'" '+(p.options.length===1?'checked':'')+' required><span>'+esc(o.label)+' · '+price(p.price+o.delta)+'</span></label>').join('')+'</div></fieldset><label>'+t('Quantity','الكمية')+'<input name="qty" type="number" min="1" max="9" value="1" required></label><fieldset><legend>'+t('Fulfillment','طريقة الاستلام')+'</legend><div class="interaction-choices"><label class="interaction-choice"><input name="fulfillment" type="radio" value="delivery" required><span>'+t('Delivery','التوصيل')+'</span></label><label class="interaction-choice"><input name="fulfillment" type="radio" value="pickup" required><span>'+t('Store pickup','الاستلام من المتجر')+'</span></label></div></fieldset><button type="submit" class="btn primary">'+t('Use configuration','استخدم المواصفات')+'</button><small>'+t('Review or edit the selection in your message before sending.','راجع أو عدّل المواصفات في رسالتك قبل الإرسال.')+'</small></form>';
}
function configSelection(p,data){
 if(data.get('color')===null||data.get('option')===null)return '';
 const color=Number(data.get('color')),option=Number(data.get('option')),qty=Number(data.get('qty')),fulfillment=data.get('fulfillment');
 if(!p.colors[color]||!p.options[option]||!Number.isInteger(qty)||qty<1||qty>9||!['delivery','pickup'].includes(fulfillment))return '';
 return t('I would like to order ','أرغب في طلب ')+qty+' × '+p.name+' · '+L(p.colors[color])+' · '+p.options[option].label+' · '+(fulfillment==='pickup'?t('Store pickup','استلام من المتجر'):t('Delivery','توصيل'));
}
document.addEventListener('input',e=>{
 const input=e.target;
 if(input.type==='radio'&&input.checked&&input.closest?.('[data-quick-choice]')){
  const field=input.closest('[data-field-label]');
  const composer=activeChatSurface()?.querySelector('[data-chat-form] textarea');
  if(field&&composer){
   const previous=field.dataset.lastDraft||'';
   const current=composer.value;
   const choice=input.dataset?.reply || input.value;
   if(current&&(!previous||(current!==previous&&!current.endsWith('\n'+previous)))){
    chatDraft=current+'\n'+choice;
   }else chatDraft=current&&previous?current.slice(0,-previous.length)+choice:choice;
   field.dataset.lastDraft=choice;
   composer.value=chatDraft;
  }
 }
 if(input.type==='range'&&input.closest('[data-chat-interaction]')){input.name=input.dataset.rangeName;const o=input.closest('fieldset').querySelector('output');if(o)o.textContent=input.value}
 const form=input.closest?.('[data-product-config]');if(!form)return;
 const p=get(form.dataset.productConfig);if(!p)return;
 const data=new FormData(form),color=data.get('color')===null?null:Number(data.get('color')),option=data.get('option')===null?null:Number(data.get('option')),qty=Number(data.get('qty'));
 const amount=form.querySelector('[data-config-price]');if(amount&&p.options[option]&&Number.isFinite(qty))amount.textContent=price((p.price+p.options[option].delta)*qty);
 const photo=form.querySelector('.chat-item>.media');if(photo&&color!==null)photo.outerHTML=media(p,'catalog',{variant:color});
});
document.addEventListener('submit',e=>{
 const form=e.target;
 if(form.matches('[data-chat-interaction]')){
  e.preventDefault();const data=new FormData(form),parts=[];
  form.querySelectorAll('[data-field-label]').forEach((field,i)=>{
   const choices=Array.from(field.querySelectorAll('input[data-reply]:checked'));
   if(choices.length)parts.push(...choices.map(input=>input.dataset.reply));
   else for(const value of data.getAll('answer-'+i)){
    if(String(value).trim())parts.push([String(value).trim(),field.dataset.unit].filter(Boolean).join(' '));
   }
  });
  if(parts.length)setChatDraft(parts.join('\n'));
  else {const hint=form.querySelector('[data-choice-error]');if(hint)hint.textContent=t('Choose an option or type your reply.','اختر أحد الخيارات أو اكتب ردك.')}
 }else if(form.matches('[data-product-config]')){
  e.preventDefault();const p=get(form.dataset.productConfig);if(p)setChatDraft(configSelection(p,new FormData(form)));
 }
});
async function refreshActionSession(epoch){
 const session=await API.request('session');if(epoch!==sessionEpoch)return;
 orders=session.orders||[]; claims=session.claims||[];assistantMessages=session.messages;
 historyBefore=session.history_before||0;historyTotal=session.history_total||0;claimBusy=false;render(false);renderChat();
}
document.addEventListener('submit',async e=>{
 const form=e.target;if(!form.matches('[data-withdrawal-form]'))return;
 e.preventDefault();if(claimBusy||assistantBusy||identityBusy||historyBusy)return;
 claimBusy=true;const button=form.querySelector('button[type="submit"]');button.disabled=true;
 try{const epoch=sessionEpoch;await API.request('claims/withdraw','POST',{proposal_id:form.dataset.withdrawalForm});await refreshActionSession(epoch)}
 catch{form.querySelector('.claim-error').textContent=t('Withdrawal was not confirmed. Check the request or ask for a fresh draft.','لم يتأكد السحب. راجع المطالبة أو اطلب مسودة جديدة.');button.disabled=false}
 finally{claimBusy=false}
});
document.addEventListener('click',async e=>{
 const button=e.target.closest?.('[data-discard-id]');if(!button||claimBusy||assistantBusy||identityBusy||historyBusy)return;
 claimBusy=true;button.disabled=true;
 try{const epoch=sessionEpoch;await API.request('drafts/discard','POST',{proposal_id:button.dataset.discardId,kind:button.dataset.discardKind});await refreshActionSession(epoch)}
 catch{toast('Could not discard this draft.','تعذر إلغاء المسودة.');button.disabled=false}
 finally{claimBusy=false}
});

// Read-only extension results; never interpret values as executable markup or URLs.
function receiptRecord(d){
 const entries=Object.entries(d||{}).slice(0,24);
 return '<dl class="chat-article">'+entries.map(([k,v])=>'<dt>'+esc(k.replaceAll('_',' '))+'</dt><dd dir="auto">'+esc(typeof v==='object'?JSON.stringify(v):String(v??'—'))+'</dd>').join('')+'</dl>';
}
const uiRenderers={
 record:d=>receiptRecord(d),
 notice:d=>'<p role="status" class="chat-article" dir="auto">'+esc(d.text)+'</p>',
 configuration:d=>configurationCard(d.products[0]),
 withdrawal_form:d=>withdrawalForm(d),
 text:d=>(d.articles||[]).map(a=>'<details class="chat-article chat-source"><summary>'+esc(A(a.title))+'</summary>'+richText(A(a.body))+'</details>').join(''),
 image:d=>productResults(d.products||[]),
 card:d=>productResults(d.products||[])+(d.orders||(d.order?[d.order]:[])).map(o=>chatOrder(o)).join(''),
 comparison:d=>chatComparison(d.products),
 timeline:d=>(d.orders||(d.order?[d.order]:[])).map(o=>chatOrder(o,true)).join(''),
 table:d=>(d.claims||[]).map(c=>claimCard(c)).join('')+(d.products||[]).map(chatProduct).join('')+(d.orders||(d.order?[d.order]:[])).map(o=>chatOrder(o)).join(''),
 form:d=>claimForm(d),
 confirmation:d=>claimCard(d),
 commerce_form:d=>commerceCard(d),
 commerce_confirmation:d=>commerceCard(d,true)
};
function renderBlock(block,historical=false){try{
 const output=uiRenderers[block.type]?.(block.data)||'';
 const historicalConfiguration=historical&&block.type==='configuration';
 const pending=block.type==='record'&&block.action?.phase==='pending';
 return (pending?'<p role="status">'+t('Awaiting confirmation. This action has no available confirmation control.','بانتظار التأكيد. لا تتوفر وسيلة تأكيد لهذا الإجراء.')+'</p>':'')+(historicalConfiguration?'<fieldset class="archived-config" disabled aria-label="'+t('Previous configuration','المواصفات السابقة')+'">'+output+'</fieldset>':output);
}catch{return ''}}
function resentAfterSignIn(i){const m=assistantMessages[i],gate=assistantMessages[i-1],asked=assistantMessages[i-2];return m?.role==='user'&&!!(gate?.verification_required||gate?.registration_requested||gate?.status==='verify'||gate?.status==='account')&&asked?.role==='user'&&asked.text===m.text}
function connectedAssistant(dialog){
 const entries=assistantMessages.map((m,i)=>{
  if(resentAfterSignIn(i))return '';
  const last=i===assistantMessages.length-1, typing=revealing===m, nextText=assistantMessages[i+1]?.role==='user'?assistantMessages[i+1].text:'';
  return '<article class="chat-entry '+(m.role==='user'?'chat-user':'chat-assistant')+(m.status==='denied'?' chat-denied':m.status==='unavailable'?' chat-unavailable':'')+'"><span class="chat-author">'+esc(m.role==='user'?t('You','أنت'):'Voltix Assistant')+'</span><div class="chat-content">'+(m.role==='user'?'<p dir="auto">'+esc(m.text)+'</p>':typing?'<div class="typing-copy" data-typing-copy aria-hidden="true"></div>':richText(m.text))+(typing?'':(m.blocks||[]).map(b=>renderBlock(b,!last||assistantBusy)).join(''))+(!typing&&m.suggestions?.length?(last&&!assistantBusy?choiceButtons(m.suggestions):archivedChoices(m.suggestions,nextText)):'')+(!typing&&last&&!verified&&m.verification_required?recoveryForm(true)+'<details class="register-disclosure"><summary>'+t('New to Voltix? Create an account','جديد في Voltix؟ أنشئ حسابًا')+'</summary>'+registrationForm(true)+'</details>':'')+(!typing&&last&&!verified&&m.registration_requested?registrationForm(true):'')+(!typing&&m.interaction?(last&&!assistantBusy?interactionForm(m.interaction,repeatsQuestion(String(m.text).split('\n').at(-1),m.interaction.title)):archivedInteraction(m.interaction,repeatsQuestion(String(m.text).split('\n').at(-1),m.interaction.title),nextText)):'')+'</div></article>';
 }).join('');
 return '<div class="assistant-surface connected-chat"><div class="assistant-top"><div class="assistant-heading"><span class="assistant-icon">'+icon('chat')+'</span><div><h2>Voltix Assistant</h2><span>'+t('Shopping & support','التسوق والدعم')+'</span></div></div><div class="chat-header-actions">'+chatIdentity()+ib('plus',t('New conversation','محادثة جديدة'),'new-chat')+(dialog?ib('close',t('Close','إغلاق'),'close-assistant'):link(t('Help center','مركز المساعدة'),url('support'),'link',''))+'</div></div>'+'<div data-ops-slot>'+assistantNotice()+'</div>'+chatResetPanel()+(recoveryCode?'<div class="access-code-notice"><strong>'+t('Save your access code','احفظ رمز الدخول')+'</strong><bdi>'+esc(recoveryCode)+'</bdi>'+link(t('My orders','طلباتي'),url('orders'),'link')+'</div>':'')+'<div class="assistant-body" aria-live="polite">'+(historyBefore>0?'<button class="btn outline chat-older" data-action="older-chat">'+t('Earlier messages','الرسائل السابقة')+'</button>':'')+(entries||welcomeChat())+(assistantBusy&&!revealing?workingRow():'')+'</div>'+chatErrorCard()+'<form class="composer chat-composer" data-chat-form><textarea name="message" aria-label="'+t('Message','رسالة')+'" placeholder="'+t('Ask Voltix…','اسأل Voltix…')+'" maxlength="2000" '+((assistantBusy||identityBusy)?'disabled':'')+' required>'+esc(chatDraft)+'</textarea><button class="chat-send" aria-label="'+t('Send','إرسال')+'" title="'+t('Send','إرسال')+'" type="submit" '+((assistantBusy||identityBusy)?'disabled':'')+'>'+icon('send')+'</button></form></div>';
}
function pendingBlockId(block){
 return block.action?.phase==='pending'?block.action.id:
 ['form','commerce_form','withdrawal_form'].includes(block.type)?block.data?.proposal_id:null;
}
function appendAssistantResponse(entries,response){
 const ids=new Set((response.blocks||[]).flatMap(b=>[pendingBlockId(b),b.action?.supersedes,b.data?.supersedes,...(b.action?.replaces||[])].filter(Boolean)));
 return entries.map(m=>m.blocks?{...m,blocks:m.blocks.filter(b=>!ids.has(pendingBlockId(b)))}:m).concat({role:'assistant',...response});
}
function renderChat(scroll=true){
 const dialog=$('#assistantDialog'), previous=activeChatSurface()?.querySelector('.assistant-body')?.scrollTop||0;
 if(dialog?.open)dialog.innerHTML=assistantSurface(true);
 else if(route().path[0]==='assistant')render(false);
 const body=(dialog?.open?dialog:$('#main'))?.querySelector('.assistant-body');
 if(body){body.scrollTop=scroll?body.scrollHeight:previous;}
}
async function loadOlderChat(){
 if(historyBusy||assistantBusy||!historyBefore)return;
 historyBusy=true;const epoch=sessionEpoch, before=historyBefore;
 try{const result=await API.request('chat/history?before='+before);if(epoch!==sessionEpoch)return;
 const surface=$('#assistantDialog')?.open?$('#assistantDialog'):$('#main'), old=surface?.querySelector('.assistant-body'), height=old?.scrollHeight||0, top=old?.scrollTop||0;
 assistantMessages=[...result.messages,...assistantMessages];historyBefore=result.history_before;renderChat(false);
 const body=surface?.querySelector('.assistant-body');if(body)body.scrollTop=top+body.scrollHeight-height;
 }catch{toast('Could not load earlier messages.','تعذر تحميل الرسائل السابقة.')}finally{historyBusy=false}
}
async function clearChat(){
 if(assistantBusy||claimBusy||identityBusy||historyBusy||!chatResetOpen)return;
 historyBusy=true;try{const epoch=sessionEpoch;const result=await API.request('chat/history','DELETE');if(epoch!==sessionEpoch)return;assistantMessages=result.messages;historyBefore=0;historyTotal=0;chatDraft='';chatResetOpen=false;chatError=null;claimEdits.clear();renderChat()}catch{toast('Could not clear conversation.','تعذر مسح المحادثة.')}finally{historyBusy=false}
}
document.addEventListener('input',e=>{if(e.target.matches('[data-chat-form] textarea'))chatDraft=e.target.value});
document.addEventListener('keydown',e=>{if(e.target.matches('[data-chat-form] textarea')&&e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();e.target.form.requestSubmit()}});
async function revealReply(message,epoch){
 if(!message?.text||matchMedia('(prefers-reduced-motion: reduce)').matches)return;
 revealing=message;renderChat();
 const target=activeChatSurface()?.querySelector('[data-typing-copy]');
 if(!target){revealing=null;return}
 target.innerHTML=richText(message.text);
 const walker=document.createTreeWalker(target,NodeFilter.SHOW_TEXT);
 const chunks=[];let textNode;
 while((textNode=walker.nextNode())){chunks.push({node:textNode,chars:Array.from(textNode.data),at:0});textNode.data=''}
 const length=chunks.reduce((sum,c)=>sum+c.chars.length,0),batch=Math.max(3,Math.ceil(length/105));
 let index=0;
 while(index<chunks.length&&epoch===sessionEpoch&&target.isConnected){
  const body=target.closest('.assistant-body'),pinned=body&&body.scrollHeight-body.clientHeight-body.scrollTop<70;
  let remaining=batch;
  while(remaining>0&&index<chunks.length){
   const chunk=chunks[index],count=Math.min(remaining,chunk.chars.length-chunk.at);
   chunk.node.appendData(chunk.chars.slice(chunk.at,chunk.at+count).join(''));chunk.at+=count;remaining-=count;
   if(chunk.at===chunk.chars.length)index++;
  }
  if(pinned)body.scrollTop=body.scrollHeight;
  await new Promise(resolve=>setTimeout(resolve,18));
 }
 revealing=null;
}
// One short line per failure, like other chat apps. The reference is for the store team only.
const CHAT_FAILURES={
 provider_out_of_credit:['The assistant is unavailable right now. Please try again later.','المساعد غير متاح حاليًا. حاول لاحقًا.'],
 provider_auth:['The assistant is unavailable right now. Please try again later.','المساعد غير متاح حاليًا. حاول لاحقًا.'],
 provider_rate_limited:['Too many requests. Try again in a moment.','طلبات كثيرة حاليًا. حاول بعد لحظات.'],
 provider_unreachable:['Connection lost. Check your internet and try again.','انقطع الاتصال. تحقق من الإنترنت وحاول مرة أخرى.'],
 assistant_unavailable:['Something went wrong. Please try again.','حدث خطأ. حاول مرة أخرى.'],
 connection:['Can’t connect. Check your internet and try again.','تعذر الاتصال. تحقق من الإنترنت وحاول مرة أخرى.']
};
function chatFailure(error){
 const code=CHAT_FAILURES[error?.code]?error.code:(error?.reference?'assistant_unavailable':'connection');
 return {code,reference:error?.reference||null,operator:error?.operator||null};
}
function chatErrorCard(){
 if(!chatError)return '';
 const text=CHAT_FAILURES[chatError.code]||CHAT_FAILURES.assistant_unavailable;
 const op=chatError.operator, retry=!['provider_out_of_credit','provider_auth'].includes(chatError.code);
 if(!retry&&assistantNotice())return ''; // the line above the chat already says it
 const ref=op&&chatError.reference?'<span class="chat-ref" dir="ltr">'+esc((op.http_status?'HTTP '+op.http_status+' · ':'')+chatError.reference)+'</span>':'';
 return '<div class="chat-error" role="alert" data-failure="'+chatError.code+'">'+icon('info')+'<p>'+t(text[0],text[1])+'</p>'+ref+(retry?'<button type="button" class="chat-retry" data-action="retry-chat">'+t('Retry','إعادة المحاولة')+'</button>':'')+'</div>';
}
function usd(value){return '$'+Number(value||0).toFixed(2)}
// One line above the conversation. Credit figures only when the server runs with
// operator notices on; customers just see that the assistant is unavailable.
function assistantNotice(){
 const s=assistantStatus;if(!s||!s.enabled)return '';
 const c=s.credit||{};
 if(!s.operator)return s.available?'':'<div class="ops-banner tone-danger" role="status">'+icon('info')+'<p>'+t('The assistant is unavailable right now.','المساعد غير متاح حاليًا.')+'</p></div>';
 const add='<a class="ops-link" href="https://openrouter.ai/settings/credits" target="_blank" rel="noopener">'+t('Add credit','إضافة رصيد')+'</a>';
 if(c.state==='exhausted')return '<div class="ops-banner tone-danger" role="alert">'+icon('info')+'<p>'+t('AI credit is used up.','انتهى رصيد الذكاء الاصطناعي.')+'</p>'+add+'</div>';
 if(c.state==='low')return '<div class="ops-banner tone-warn" role="status">'+icon('info')+'<p>'+t('Low AI credit: ','رصيد الذكاء الاصطناعي منخفض: ')+'<b dir="ltr">'+usd(c.remaining_usd)+'</b>'+t(' left.',' متبقٍ.')+'</p>'+add+'</div>';
 return '';
}
function paintAssistantNotice(){document.querySelectorAll('[data-ops-slot]').forEach(node=>{node.innerHTML=assistantNotice()})}
async function refreshAssistantStatus(){
 if(!agentEnabled||typeof API==='undefined'||!API.request)return;
 try{assistantStatus=await API.request('assistant/status');paintAssistantNotice();document.querySelectorAll('.chat-error').forEach(node=>{if(!chatErrorCard())node.remove()})}catch{}
}
async function sendChatMessage(message){
 if(assistantBusy||claimBusy||identityBusy||historyBusy||!message)return;
 const epoch=sessionEpoch;
 assistantBusy=true;chatStage={stage:'connecting'};chatDraft='';chatError=null;chatResetOpen=false;
 if(!verified)typedMobile=mobileIn(message)||typedMobile;
 const pending={role:'user',text:message};assistantMessages.push(pending);
 renderChat();
 try{
   const response=await API.streamChat({message,language:lang},event=>{if(epoch!==sessionEpoch)return;chatStage=event;const node=activeChatSurface()?.querySelector('[data-chat-stage]');if(node)node.textContent=chatProgressLabel(event)});
   if(epoch===sessionEpoch&&typeof response.session_verified==='boolean'&&response.session_verified!==verified){applySession(await API.request('session'));return;}
   if(epoch===sessionEpoch){const total=response.history_total||historyTotal+2;historyBefore=Math.max(0,historyBefore-Math.max(0,historyTotal+2-total));historyTotal=total;assistantMessages=appendAssistantResponse(assistantMessages,response).slice(-200);try{await revealReply(assistantMessages.at(-1),epoch)}catch{revealing=null}}
 }catch(error){
   if(epoch===sessionEpoch){assistantMessages=assistantMessages.filter(m=>m!==pending);chatDraft=message;chatError=chatFailure(error);}
 }finally{
   revealing=null;assistantBusy=false;
   renderChat();
   refreshAssistantStatus();
 }
}
document.addEventListener('submit',async e=>{
 if(!e.target.matches('[data-chat-form]'))return;
 e.preventDefault();
 const message=String(new FormData(e.target).get('message')||'').trim();
 await sendChatMessage(message);
});
document.addEventListener('input',e=>{
 const form=e.target.closest?.('[data-claim-form]');if(!form)return;
 claimEdits.set(form.dataset.claimForm,{issue:form.elements.issue.value,description:form.elements.description.value});
});
document.addEventListener('submit',async e=>{
 const form=e.target;if(!form.matches('[data-claim-form]'))return;
 e.preventDefault();if(claimBusy||assistantBusy||identityBusy||historyBusy)return;
 const issue=form.elements.issue.value.trim(),description=form.elements.description.value.trim();
 const status=form.querySelector('.claim-error');
 if((issue&&!description)||(!issue&&description)||((form.elements.issue.required)&&(!issue||!description))){status.textContent=t('Fill in both the issue and description.','أكمل المشكلة والوصف معًا.');return}
 claimBusy=true;const b=form.querySelector('button[type="submit"]');b.disabled=true;
 const payload={proposal_id:form.dataset.claimForm,...(issue&&description?{details:{issue,description}}:{})};
 try{const epoch=sessionEpoch;await API.request('claims/confirm','POST',payload);const session=await API.request('session');if(epoch===sessionEpoch){claimEdits.delete(payload.proposal_id);claims=session.claims||[];historyBefore=session.history_before||0;historyTotal=session.history_total||0;assistantMessages=session.messages;claimBusy=false;render(false);renderChat()}}
 catch{status.textContent=t('Could not confirm this request. Your details are still here. Check My Orders or ask for a new draft if it expired.','تعذر تأكيد المطالبة. تفاصيلك لا تزال هنا. راجع طلباتي أو اطلب مسودة جديدة إن انتهت صلاحيتها.');b.disabled=false}
 finally{claimBusy=false}
});
document.addEventListener('submit',async e=>{
 const form=e.target;if(!form.matches('[data-commerce-form]'))return;
 e.preventDefault();if(claimBusy||assistantBusy||identityBusy||historyBusy)return;
 claimBusy=true;const button=form.querySelector('button[type="submit"]');button.disabled=true;
 const epoch=sessionEpoch;
 try{
  const method=new FormData(form).get('payment_method');await API.request('commerce/confirm','POST',{proposal_id:form.dataset.commerceForm,...(method?{payment_method:method}:{})});
  const session=await API.request('session');
  if(epoch===sessionEpoch){orders=session.orders||[];claims=session.claims||[];assistantMessages=session.messages;historyBefore=session.history_before;historyTotal=session.history_total;claimBusy=false;render(false);renderChat()}
 }catch(error){const messages={payment_declined:t('Payment was declined in the simulator. No order was created; choose another method or retry.','لم ينجح الدفع المحاكى، ولم يُنشأ الطلب. اختر طريقة أخرى أو أعد المحاولة.'),payment_method:t('Choose a payment method compatible with your delivery option.','اختر طريقة دفع تناسب طريقة الاستلام.'),proposal_expired:t('This quote expired. Ask for a new one.','انتهت صلاحية العرض. اطلب عرضًا جديدًا.'),quote_changed:t('The catalog changed. Request a fresh quote.','تغيّر الكتالوج. اطلب عرضًا جديدًا.')};form.querySelector('.claim-error').textContent=messages[error.code]||t('Action not confirmed. Check My Orders before retrying.','لم يُؤكد الإجراء. راجع طلباتي قبل إعادة المحاولة.');button.disabled=false}
 finally{claimBusy=false}
});
render();
refreshAssistantStatus();
