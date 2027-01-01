// Only a public offline page is cached. Account data, phone requests and shop pages stay on the network.
const version = 'callharu-public-v1'
const offline = '/pwa/offline.html'
const routes = new Set(['/','/index.html','/talk.html','/app','/login','/connect','/business','/features','/demo','/faq'])
self.addEventListener('install',event=>{
  event.waitUntil(caches.open(version).then(cache=>cache.add(offline)).then(()=>self.skipWaiting()))
})
self.addEventListener('activate',event=>{
  event.waitUntil((async()=>{
    for(const key of await caches.keys()) {
      if(key.startsWith('callharu-public-') && key!==version)await caches.delete(key)
    }
    await self.clients.claim()
  })())
})
self.addEventListener('fetch',event=>{
  const request=event.request
  if(request.method!=='GET' || request.mode!=='navigate')return
  const url=new URL(request.url)
  if(url.origin!==self.location.origin || !routes.has(url.pathname))return
  event.respondWith(fetch(request).catch(async()=>{
    const cache=await caches.open(version)
    return await cache.match(offline) || Response.error()
  }))
})
