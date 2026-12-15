// v15: network-first for pages/scripts so fixes arrive promptly; cache fallback offline. GET same-origin only.
// Cross-origin audio (Vietnamese TTS) is not intercepted: returning early lets the browser play it.
// Activate only deletes old caches and claims clients. Never await client.navigate() here:
// on WebKit/iOS that promise waits for the new page, which waits for activate, and the worker deadlocks.
const C='tuvung-v15';const F=['./','index.html','app.js','app.js?v=15','manifest.webmanifest','manifest.webmanifest?v=15','favicon.ico','favicon.ico?v=15','favicon-32.png','favicon-32.png?v=15','icon-180.png','icon-180.png?v=15','icon-192.png','icon-192.png?v=15','icon-512.png','icon-512.png?v=15'];
self.addEventListener('install',e=>{self.skipWaiting();e.waitUntil(caches.open(C).then(c=>c.addAll(F)).catch(()=>{}))});
self.addEventListener('activate',e=>{e.waitUntil(caches.keys().then(k=>Promise.all(k.filter(x=>x.startsWith('tuvung-')&&x!==C&&x!=='tuvung-audio').map(x=>caches.delete(x)))).then(()=>self.clients.claim()))});
self.addEventListener('fetch',e=>{const r=e.request;if(r.method!=='GET')return;const u=new URL(r.url);if(u.origin!==location.origin)return;
  const key=r.mode==='navigate'?'./':r;
  e.respondWith(fetch(r).then(n=>{if(n&&n.ok&&n.type==='basic'&&!n.redirected){const cp=n.clone();caches.open(C).then(c=>c.put(key,cp)).catch(()=>{})}return n})
    .catch(()=>caches.match(key).then(m=>m||caches.match(r,{ignoreSearch:true})).then(m=>m||new Response('Offline',{status:503,headers:{'Content-Type':'text/plain'}}))))});
