'use strict'
window.qualityHosted=true
// Already signed in: a pass in the address is not needed and must not stay in the history.
if(location.hash.startsWith('#enter='))history.replaceState(null,'',location.pathname)
{
 const find=selector=>document.querySelector(selector)
 find('header .atEnv').textContent='개발 서버'
 find('header a').href='https://dev.callharu.kr/api-test'
 find('#micTarget [value=local]').remove()
 find('#accountTarget [value=local]').remove()
 find('#voiceMode [value=trial]').remove()
 find('#voiceMode [value=direct]').textContent='직접 합성 · 품질 서버'
 find('#micTarget [value=practice]').textContent='품질 서버 · 자체 모델'
 find('#voiceSettings').hidden=true
 find('#accountCancel').textContent='닫기'
 // Only translate the initial page, never user input or evaluation results.
 const walker=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT)
 while(walker.nextNode()){
  const node=walker.currentNode
  node.data=node.data.replaceAll('이 PC','품질 서버').replaceAll('다른 로컬 사용자','다른 테스트 계정')
   .replaceAll('PC에서만 인식 · 외부 전송 없음','품질 서버에서 인식').replaceAll('로컬에서','품질 서버에서')
   .replaceAll('외부 전송 및 운영 설정 변경은 없습니다.','외부 AI API를 호출하지 않으며 운영 설정 변경은 없습니다.')
 }
 const open=document.createElement('button')
 open.type='button'
 open.textContent='PC 녹음'
 open.id='pcAudioButton'
 find('.accountBar').prepend(open)
 const panel=document.createElement('dialog')
 panel.id='pcAudio'
 panel.setAttribute('aria-labelledby','pcAudioTitle')
 panel.innerHTML='<button type="button">닫기</button><h2 id="pcAudioTitle">PC에서 가져온 녹음</h2>'+
  '<p role="status"></p><label for="pcClip">녹음 선택</label><select id="pcClip"></select>'+
  '<audio controls preload="metadata"></audio><p>이전한 파일은 평가 이력과 별도로 보관합니다. 재생 시 외부 API를 호출하지 않습니다.</p>'
 document.body.append(panel)
 const audio=panel.querySelector('audio'), select=panel.querySelector('select'), status=panel.querySelector('[role=status]')
 panel.querySelector('button').onclick=()=>panel.close()
 panel.onclose=()=>{audio.pause();audio.removeAttribute('src');audio.load()}
 select.onchange=()=>{if(select.value)audio.src=select.value}
 open.onclick=async()=>{
  select.replaceChildren()
  select.disabled=true
  status.textContent='녹음을 불러오는 중…'
  panel.showModal()
  try{
   const res=await fetch('/quality/imported-audio')
   if(res.status===401){location.reload();return}
   if(!res.ok)throw Error()
   const rows=await res.json()
   if(!panel.open)return
   for(const [type,label] of [['callback','콜백 녹음'],['measure','측정용 음성']]){
    const group=document.createElement('optgroup')
    group.label=label
    for(const item of rows.filter(row=>row.group===type)){
     group.append(new Option(label+' · '+item.name,'/quality/imported-audio/'+type+'/'+encodeURIComponent(item.name)))
    }
    if(group.children.length)select.append(group)
   }
   status.textContent='총 '+rows.length+'개'
   select.disabled=!rows.length
   select.onchange()
  }catch{status.textContent='녹음을 불러오지 못했습니다. 다시 시도해 주세요.'}
 }
}
