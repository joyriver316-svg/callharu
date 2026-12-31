function records(){
  const mine=state.page==='mine'
  main.className='records'
  const tabs=['upcoming','done','cancelled']
  const tab=b=>tabs.includes(b.status)?b.status:'upcoming'
  const rows=mine?bookings.map((b,i)=>tab(b)===state.tab?btn('booking:'+i,
    `${storefront(shops[b.shop])}<span class="info">${badge(b.status)}<strong>${namePair(shops[b.shop])}</strong><span>${dateText(b)}</span><span>${t(b.item)}</span>${b.request?badge('requestPending'):''}</span>${icon('right')}`,'record'):'').join(''):
    activity.map(e=>btn(e.status==='queued'?'queued:'+e.shop:'shop:'+e.shop,
      `${storefront(shops[e.shop])}<span class="info">${badge(e.status)}<strong>${namePair(shops[e.shop])}</strong><span>${t(e.mode)} · ${e.time}</span></span>${icon('right')}`,'record')).join('')
  main.innerHTML=`<section><h1>${t(state.page)}</h1><p class="sub">${t(mine?'sampleBookings':'recent')}</p>
    ${mine?'<div class="tabs">'+tabs.map(k=>toggle('tab:'+k,t(k)+' '+bookings.filter(b=>tab(b)===k).length,state.tab===k)).join('')+'</div>':''}
    ${rows||empty(mine?'noBooking':'noHistory','page:home','home')}</section>`
}
