function showBooking(id){
  state.book=id
  const b=bookings[id],s=shops[b.shop]
  state.current=b.shop
  state.topic='check'
  const active=['waiting','confirmed'].includes(b.status)
  popup(t('detail'),`${shopInfo(s)}<div class="facts">${badge(b.status)}<h3>${dateText(b)}</h3>${t(b.item)}</div>
   ${b.request?`<p>${t(b.request)} ${b.newTime||''} · ${t('requestPending')}</p><p class="sub">${t('review')}</p>`:''}
   ${active&&available(s)?channels(s):''}
   ${active&&!b.request?`<div class="actions">${['change','cancel'].map(k=>btn('edit:'+k,t(k),'outline')).join('')}</div>`:''}
   ${btn('shop:'+s.id,iconText('pin','view'),'text wide')}`)
}
function editBooking(action){
  const b=bookings[state.book]
  popup(t(action),shopInfo(shops[b.shop])+`<p>${dateText(b)}</p>`+
    (action==='change'?`<label>${t('newTime')} <select id="newTime">${['14:00','16:30','19:00'].map(h=>'<option>'+h+'</option>').join('')}</select></label>`:'')+
    `<p class="sub">${t('review')}</p>`+primary('submit:'+action,'submit')+reminder(),'booking:'+state.book)
}
