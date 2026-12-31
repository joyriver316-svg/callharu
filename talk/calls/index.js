function showCalls(s){
  if(!available(s))return confirmCall(s,'call')
  popup(t('callOptions'),shopInfo(s)+['direct','callback','call'].map(k=>btn(k+':'+s.id,
    `${icon(k==='direct'?'wave':k==='callback'?'callback':'phone')}${k==='call'?staffLabel():t(k==='callback'&&queued(s.id)?'queued':k)}${icon('right',17)}`,'option')).join('')+reminder(),'shop:'+s.id)
}
function confirmCall(s,mode){
  if(mode!=='call'&&!available(s))return
  if(mode==='callback'&&queued(s.id))return showQueue(s)
  const back=state.book!=null?'booking:'+state.book:'dial:'+s.id
  popup(mode==='call'?staffLabel():t(mode),shopInfo(s)+(mode==='call'?'':context(s))+
    `<p>${t(({call:'callNote',direct:'aiNote',callback:'backNote'})[mode])}</p>`+
    (mode==='callback'?'<h3>010-••••-1234</h3>'+primary('request','askBack','callback'):primary('simulate:'+mode,'sim','phone'))+
    reminder(),s.ai?back:'shop:'+s.id)
}
function showQueue(s){
  popup(t('queued'),shopInfo(s)+`<p>010-••••-1234 · ${t('queued')}</p>`+
    primary('close','ok')+btn('revoke',t('revoke'),'outline wide')+reminder())
}
