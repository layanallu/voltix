'use strict';
const API = {
 sessionTag:null,
 headers(json){
   return {...(json?{'Content-Type':'application/json'}:{}),...(this.sessionTag?{'X-Voltix-Session':this.sessionTag}:{})};
 },
 async checkSession(response){
   if(response.status===409){
     const error=await response.clone().json().catch(()=>null);
     if(error?.detail?.code==='session_changed'){
       location.reload();
       throw new Error('Session changed');
     }
   }
   return response;
 },
 async request(path,method='GET',body){
  const r=await fetch('/api/'+path,{method,credentials:'same-origin',headers:this.headers(body),body:body?JSON.stringify(body):undefined});
  await this.checkSession(r);
  if(!r.ok){const e=new Error('Request failed ('+r.status+')');e.status=r.status;try{const body=await r.json();e.reference=body.detail?.reference;e.code=body.detail?.failure_code||body.detail?.code;e.operator=body.detail?.operator}catch{}throw e;}
  return r.json();
 },
 async streamChat(body,onProgress){
  const r=await fetch('/api/chat/stream',{method:'POST',credentials:'same-origin',headers:this.headers(true),body:JSON.stringify(body)});
  await this.checkSession(r);
  if(!r.ok||!r.body)throw new Error('Chat stream unavailable');
  const reader=r.body.getReader(), decoder=new TextDecoder();let buffer='',result=null;
  const consume=line=>{
    if(!line.trim())return;
    const event=JSON.parse(line);
    if(event.type==='progress')onProgress(event);
    else if(event.type==='result')result=event.result;
    else if(event.type==='error'){const error=new Error('Assistant unavailable');error.reference=event.reference;error.code=event.code;error.operator=event.operator;throw error;}
  };
  try{
    while(true){const {done,value}=await reader.read();if(done)break;
      buffer+=decoder.decode(value,{stream:true});let i;
      while((i=buffer.indexOf('\n'))>=0){consume(buffer.slice(0,i));buffer=buffer.slice(i+1);}
      if(buffer.length>2000000)throw new Error('Stream frame too large');
    }
    buffer+=decoder.decode();if(buffer.trim())consume(buffer);
    if(!result)throw new Error('Incomplete assistant response');
    return result;
  }finally{try{await reader.cancel()}catch{}reader.releaseLock();}
 },
 async start(){const [catalog,session]=await Promise.all([this.request('catalog'),this.request('session')]);return {catalog,session};}
};
let CATALOG,CATEGORIES,CAMPAIGNS,ARTICLES,FEATURED,EDITORIAL,BOOT_SEARCH_ALIASES,BOOT_SESSION,HOME_MEDIA;
API.start().then(({catalog,session})=>{
 ({products:CATALOG,categories:CATEGORIES,campaigns:CAMPAIGNS,articles:ARTICLES,featured:FEATURED,editorial:EDITORIAL}=catalog);
 HOME_MEDIA=catalog.presentation||{};
 BOOT_SEARCH_ALIASES=catalog.search_aliases||{};
 BOOT_SESSION=session;API.sessionTag=session.session_tag;
 const script=document.createElement('script');script.src='/static/app.js';script.onerror=bootError;document.body.append(script);
}).catch(bootError);
function bootError(){const main=document.querySelector('#main');main.replaceChildren();const box=document.createElement('div');box.className='shell page-head';const h=document.createElement('h1');h.textContent='Store unavailable.';const p=document.createElement('p');p.textContent='Please try again. / يرجى المحاولة مرة أخرى.';const b=document.createElement('button');b.className='btn primary';b.textContent='Retry / إعادة المحاولة';b.onclick=()=>location.reload();box.append(h,p,b);main.append(box);}
