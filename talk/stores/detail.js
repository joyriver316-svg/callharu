function detail(s){
  const ai=available(s)
  popup(t('shopDetails'),`${shopInfo(s,false)}
    <div class="facts"><div>${icon('log',17)} ${status(s)} <span>${timeRange(s)}</span></div>
    <div>${icon('pin',17)} ${streetPair(s)} <span>· ${s.dist}m</span></div>
    ${ai?`<div>${icon('world',17)} <span>${languageNames.join(' · ')}</span></div>`:''}</div>
    ${ai?`<h4>${t('topic')}</h4><div class="topics">${['hours','address','check'].map(k=>pressed('topic:'+k,t(k),state.topic===k)).join('')}</div>
    ${channels(s)}
    ${chatOnly()?'':btn('callback:'+s.id,iconText('callback',queued(s.id)?'queued':'callback'),'outline wide')}`:chatOnly()?'':btn('call:'+s.id,icon('phone',18)+(foreign()?staffLabel():t('phone')),'primary')}
    ${reminder()}`)
}
