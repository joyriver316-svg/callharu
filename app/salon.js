const steps=['매장','영업시간','서비스·가격','예약','방문','추가 안내','미리보기']
const groups=[['area'],['hours','sat','sun','off','holiday'],['shoulder','chest','length','vat','discount'],['mode','channels','change','cancel'],['parking','payment'],['staff','complaint','student','tone','note']]
const options={tone:['친절하고 따뜻하게','전문적이고 정중하게','간결하고 명확하게'],length:['펌·염색','펌','염색'],mode:['예약 우선','100% 예약제','현장 방문 우선'],vat:['포함','별도']}
const examples={
 area:['여의도역 3번 출구에서 도보 5분, 건물 2층','건물 1층 정문 옆에 있습니다.'],
 hours:['10:00~20:00','09:00~19:00'],sat:['10:00~19:00','휴무'],sun:['11:00~18:00','휴무'],
 off:['월요일','일요일, 월요일','비정기','연중무휴'],holiday:['공휴일은 별도 공지합니다.','공휴일은 쉽니다.'],
 item:['남성 커트 20,000원 30분','여성 커트 25,000원 40분','전체 염색 80,000원부터 90분'],
 shoulder:['20,000원','10,000원','0원'],chest:['40,000원','30,000원','0원'],discount:['10%','15%','0%'],
 channels:['네이버 예약, 전화, 방문','네이버 예약, 전화','전화'],
 change:['예약 2시간 전까지 전화로 변경해 주세요.','예약 변경은 매장에 문의해 주세요.'],
 cancel:['예약 전날까지 취소할 수 있습니다.','당일 취소는 매장에 문의해 주세요.'],
 parking:['서비스 고객은 지하 주차장 2시간 무료입니다.','건물 주차는 유료입니다.','매장에 주차 공간이 없습니다.'],
 payment:['카드와 현금으로 결제할 수 있습니다.','계좌이체도 가능합니다.'],
 staff:['지은 원장은 여성 펌, 민수 실장은 남성 커트와 다운펌을 전문으로 합니다.','예약할 때 원하는 디자이너를 말씀해 주세요.'],
 complaint:['서비스 불만이나 환불 요청은 담당 직원이 확인 후 안내합니다.','재작업은 담당 디자이너와 상담해 주세요.'],
 student:['학생증을 보여 주시면 커트 10% 할인을 받으실 수 있습니다.','학생 할인은 없습니다.'],
 note:['펌과 염색은 영업 종료 2시간 전까지 접수합니다.','예약 없이 방문하시면 대기하실 수 있습니다.'],
 ...options
}
const hints=Object.fromEntries(Object.entries(examples).map(([key,list])=>[key,'예) '+list[0]]))
hints.area='예) 중앙역 2번 출구 앞 건물 2층'
const helpButton=(key,label,index='')=>`<button type="button" class="slAssist" data-assist="${key}" data-index="${index}" aria-label="${safe(label)} 입력 도우미" aria-haspopup="dialog"><svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><rect x="9" y="2" width="6" height="13" rx="3"/><path d="M5 10a7 7 0 0 0 14 0M12 17v5M8 22h8"/></svg>추천</button>`

const safe=v=>esc(String(v??''))
const plainAmount=value=>String(value??'').trim().replaceAll(',','')
function formatAmount(value){
 const digits=plainAmount(value)
 return /^\d+$/.test(digits)?digits.replace(/\B(?=(\d{3})+(?!\d))/g,','):digits
}
function updateAmount(input){
 const raw=input.value, pos=input.selectionStart
 const formatted=formatAmount(raw)
 if(raw===formatted)return
 const count=plainAmount(raw.slice(0,pos)).length
 let cursor=0,seen=0
 while(cursor<formatted.length&&seen<count){
  if(formatted[cursor]!==',')seen++
  cursor++
 }
 input.value=formatted
 input.setSelectionRange(cursor,cursor)
}
export async function mount(body,p,initial){
 let state=initial||await api('salon',{action:'get'})
 if(!body.isConnected)return
 let step=state.step,form=state.form,busy=false
 const query=s=>body.querySelector(s)
 // Include edits made by helpers and unsaved row changes, not preview controls.
 const snapshot=()=>JSON.stringify(Array.from(body.querySelectorAll(
  '[data-field],[data-from],[data-to],[data-rest],[data-list],.slItem input'
 ),el=>el.type==='checkbox'?el.checked:el.value))
 // Keep the import controls in memory across step changes. The server draft
 // contains structured fields only, not the raw memo or selected file.
 let saved,imported=false,importPanel
 const pendingImport=()=>Boolean(importPanel?.querySelector('#slRaw').value||importPanel?.querySelector('#slFile').files.length)
 body.draftLabel='매장 정보 등록'
 body.dirty=()=>imported||pendingImport()||snapshot()!==saved
 const photoFields={area:'매장은 어디에 있나요?',hours:'평일에 몇 시부터 몇 시까지 여나요?',off:'정기 휴무일은 언제인가요?',mode:'어떤 방식으로 예약을 받나요?',channels:'예약은 어디에서 받나요?',change:'예약은 언제까지 변경할 수 있나요?',cancel:'취소 조건은 어떻게 되나요?',parking:'주차는 가능한가요?',length:'어떤 서비스에 기장 요금이 붙나요?'}
 function uploadPanel(){
  return `<div class="slUpload"><div><strong>가격표로 서비스 등록</strong><small>가격표만 정면으로 찍어 주세요. 사진은 저장하지 않습니다.</small></div>
   <div class="slLine"><button type="button" class="primary" data-photo="camera">사진 촬영</button><button type="button" data-photo="gallery">사진 선택</button></div>
   <input hidden id="slCamera" type="file" accept="image/*" capture="environment"><input hidden id="slGallery" type="file" accept="image/jpeg,image/png,image/webp,image/heic,image/heif">
   <small role="status" id="slScan"></small></div>`
 }
 async function preparePhoto(file){
  if(!file.size||file.size>20*1024*1024)throw Error('20MB 이하 사진을 선택해 주세요.')
  if(!/^image\/(jpeg|png|webp|heic|heif)$/i.test(file.type))throw Error('JPG, PNG 또는 WebP 사진을 선택해 주세요.')
  const img=await createImageBitmap(file,{imageOrientation:'from-image'}).catch(()=>{throw Error('사진을 열지 못했어요. JPG 또는 PNG로 저장한 뒤 다시 시도하세요.')})
  try{
   const size=Math.max(img.width,img.height)
   if(size<260||Math.min(img.width,img.height)<120)throw Error('글자가 크게 보이도록 더 선명한 사진을 선택하세요.')
   const photos=[]
   let preview
   for(const length of [Math.min(2048,Math.max(1500,size)),1050,820]){
    const canvas=document.createElement('canvas')
    const width=canvas.width=Math.round(img.width*length/size),height=canvas.height=Math.round(img.height*length/size)
    const ctx=canvas.getContext('2d')
    ctx.fillStyle='#fff';ctx.fillRect(0,0,width,height)
    ctx.imageSmoothingQuality='high'
    ctx.drawImage(img,0,0,width,height)
    preview??=canvas
    const rgba=ctx.getImageData(0,0,width,height).data,pixels=new Uint8Array(width*height)
    for(let i=0;i<pixels.length;i++)pixels[i]=(77*rgba[4*i]+150*rgba[4*i+1]+29*rgba[4*i+2])>>8
    let encoded=''
    for(let i=0;i<pixels.length;i+=24576)encoded+=btoa(String.fromCharCode(...pixels.subarray(i,i+24576)))
    photos.push({width,height,pixels:encoded})
   }
   return {preview,photos}
  }finally{img.close()}
 }
 function photoReview(box,items,canvas){
  const dialog=document.createElement('dialog')
  dialog.className='slDialog slReview'
  dialog.setAttribute('aria-labelledby','slReviewTitle')
  const normalize=s=>s.replace(/\s/g,'')
  const existing=name=>form.items.find(t=>normalize(t.name)===normalize(name))
  dialog.innerHTML=`<div class="slLine"><h3 id="slReviewTitle">서비스 ${items.length}개 확인</h3><button data-exit>닫기</button></div>
   <small>노란 행은 원본과 대조 후 체크하세요. 같은 이름은 기존 서비스를 갱신합니다.</small>
   <div class="slPhotoGrid"><details open><summary>원본 사진</summary></details><div class="slRead">
    ${items.map((t,i)=>{
     const old=t.name&&existing(t.name),conflict=old&&String(old.price)!==String(t.price)
     return `<div class="slReadRow">
      <label><input type="checkbox" aria-label="${i+1}번 포함" ${!conflict&&t.name&&t.price&&!t.warning?'checked':''}> ${i+1}</label>
      <input aria-label="서비스명" placeholder="서비스명" maxlength="32" value="${safe(t.name)}">
      <input aria-label="가격(원)" placeholder="가격(원)" data-money inputmode="numeric" value="${safe(formatAmount(t.price))}">
      <label><input inputmode="numeric" placeholder="분" aria-label="소요 시간(분)" value="${safe(t.minutes)}">분</label>
      <label><input type="checkbox" ${t.minimum?'checked':''}>시작가</label>
      <small>${conflict?'기존 '+safe(formatAmount(old.price))+'원 · ':''}${safe(t.warning)} ${safe(t.raw)}</small></div>`
    }).join('')}</div></div>
   <div class="slPhotoBottom"><small role="status"></small><button class="primary">선택한 항목으로 초안 저장</button></div>`
  const get=s=>dialog.querySelector(s)
  if(matchMedia('(max-width:640px)').matches)get('details').open=false
  get('details').append(canvas)
  box.append(dialog)
  const rows=[...dialog.querySelectorAll('.slReadRow')]
  const status=get('[role=status]'),save=get('.primary')
  function count(){
   const n=rows.filter(row=>row.querySelector('input').checked).length
   status.textContent=n+' / '+rows.length+'개 선택 · 선택하지 않은 행은 제외됩니다.'
   save.disabled=!n
  }
  count()
  dialog.onchange=e=>{
   e.stopPropagation()
   count()
  }
  dialog.onclose=()=>dialog.remove()
  dialog.oncancel=e=>{if(busy)e.preventDefault()}
  dialog.onclick=async e=>{
   e.stopPropagation()
   if(busy)return
   if(e.target.hasAttribute('data-exit')){dialog.close();return}
   if(e.target!==save)return
   try{
    const merged=form.items.filter(t=>t.name||t.price!=='').map(t=>({...t}))
    const refs={...state.refs},seen=new Set()
    for(const [i,row] of rows.entries()){
     const [include,nameEl,priceEl,timeEl,start]=row.querySelectorAll('input')
     if(!include.checked)continue
     const name=nameEl.value.trim(),price=plainAmount(priceEl.value),minutes=timeEl.value.trim()
     if(!name||!/^\d{1,8}$/.test(price)||!price||minutes&&!/^\d{1,4}$/.test(minutes))throw Error((i+1)+'번의 서비스명, 가격, 시간을 확인해 주세요.')
     if(seen.has(normalize(name)))throw Error(name+' 항목이 중복됩니다. 하나만 선택하세요.')
     seen.add(normalize(name))
     const old=existing(name)
     const item={name,price,minutes:minutes||old?.minutes||'',minimum:start.checked}
     if(old){
      const idx=merged.findIndex(t=>normalize(t.name)===normalize(name))
      if(String(old.price)!==price&&!confirm(name+' 가격을 '+formatAmount(old.price)+'원에서 '+formatAmount(price)+'원으로 변경할까요?'))return
      merged[idx]=item
     }else merged.push(item)
     refs[name]='가격표 사진 '+(i+1)+'행'
    }
    if(!seen.size)return
    if(seen.size<rows.length&&!confirm('선택하지 않은 '+(rows.length-seen.size)+'개 행을 제외하고 저장할까요?'))return
    busy=true;dialog.inert=true;status.textContent='초안을 저장하고 있습니다…'
    const result=await api('salon',{action:'save',form:{...form,items:merged},origin:'가격표 사진',refs,step:6,revision:state.revision})
    if(!box.isConnected)return
    state=result;form=state.form;step=6;dialog.close();draw(true)
    query('.salonBox').scrollIntoView({block:'start'})
   }catch(err){status.textContent=err.message}
   finally{busy=false;dialog.inert=false}
  }
  dialog.showModal()
 }
 function bindPhoto(box){
  for(const button of box.querySelectorAll('[data-photo]')){
   const input=query(button.dataset.photo==='camera'?'#slCamera':'#slGallery')
   button.onclick=e=>{e.stopPropagation();if(!busy&&!stopMic)input.click()}
   input.onchange=async e=>{
    e.stopPropagation()
    const file=input.files[0]
    if(!file||busy)return
    input.value=''
    const status=query('#slScan')
    try{
     collect();busy=true;box.inert=true;status.textContent='사진에서 서비스명과 가격을 읽고 있어요…'
     const {photos,preview}=await preparePhoto(file)
     const result=await api('salon/import',{photos})
     if(!box.isConnected)return
     status.textContent='';box.inert=false
     photoReview(box,result.items,preview)
    }catch(err){status.textContent=err.message}
    finally{box.inert=false;busy=false}
   }
  }
 }
 function openHelper(button){
  const k=button.dataset.assist,idx=Number(button.dataset.index)
  const time=['hours','sat','sun'].includes(k),list=['off','channels'].includes(k)
  const item=k==='item',cost=['shoulder','chest'].includes(k)
  const free=!time&&!list&&!item&&!cost&&k!=='discount'&&!options[k]
  const target=query('[data-field="'+k+'"]')
  const services=body.querySelectorAll('.slItem')
  const row=item?services[idx]:null
  const formatItem=t=>[t.name,t.price!==''&&t.price!=null?formatAmount(t.price)+'원'+(t.minimum?'부터':''):'',t.minutes?t.minutes+'분':''].filter(Boolean).join(' ')
  const current=item?formatItem(form.items[idx]):k==='off'&&/^[월화수목금토일]+$/.test(form.off)?[...form.off].map(t=>t+'요일').join(', '):String(form[k]??'')
  const title=item?'서비스명 · 가격 · 소요 시간':state.fields[k]
  const dialog=document.createElement('dialog')
  dialog.className='slDialog'
  dialog.setAttribute('aria-labelledby','slAssistTitle')
  dialog.innerHTML=`<div class="slLine"><h3 id="slAssistTitle">${safe(title)}</h3><button data-op="close">닫기</button></div>
   <strong>추천 ${free?'문구':'예시'}</strong>
   <div class="slChoices">${examples[k].map((v,i)=>`<button data-pick="${i}">${safe(v)}</button>`).join('')}</div>
   <label>입력 내용<textarea rows="3" maxlength="140" placeholder="${safe(hints[k])}">${safe(current)}</textarea></label>
   <div class="slLine"><button data-op="record">말하기</button>${free?'<button data-op="polish">✧ AI 문장 다듬기</button>':''}<button data-op="undo">처음으로</button></div>
   <div class="slSuggestion" hidden><strong>AI 제안</strong><p></p><button data-op="choose">이 문구 선택</button></div>
   <small role="status">말하면 위 내용이 바뀝니다. 조건과 숫자를 확인한 뒤 입력란에 반영하세요.</small>
   <div class="slFoot"><button data-op="cancel">취소</button><button class="primary" data-op="use">입력란에 반영</button></div>`
  query('.salonBox').append(dialog)
  const get=s=>dialog.querySelector(s)
  const draft=get('textarea'),mic=get('[data-op=record]'),msg=get('small'),suggest=get('.slSuggestion')
  let waiting=false,recording=false
  function lock(v){
   waiting=v
   draft.readOnly=v
   for(const b of dialog.querySelectorAll('button'))b.disabled=v&&!['close','cancel'].includes(b.dataset.op)
  }
  function error(err){lock(false);recording=false;mic.textContent='말하기';msg.textContent=err.message}
  function set(s){draft.value=s;suggest.hidden=true;msg.textContent='입력란에 반영하기 전에 내용을 확인하세요.'}
  draft.oninput=()=>{suggest.hidden=true}
  dialog.onclose=()=>{if(recording)stopMic?.(true);dialog.remove()}
  dialog.onclick=async event=>{
   event.stopPropagation()
   const b=event.target.closest('button')
   if(!b)return
   const op=b.dataset.op
   if(op==='close'||op==='cancel'){dialog.close();return}
   if(waiting)return
   if(recording){stopMic?.(false);return}
   if(b.dataset.pick!=null){set(examples[k][Number(b.dataset.pick)]);return}
   if(op==='undo'){set(current);return}
   if(op==='choose'){set(get('.slSuggestion p').textContent);return}
   try{
    if(op==='record'){
     lock(true);msg.textContent='마이크를 준비하고 있습니다.'
     await capture(async pcm=>{
      recording=false;lock(true);mic.textContent='말하기';msg.textContent='음성을 인식하고 있습니다…'
      const r=await api('listen',{sector:p.sector,personal:true,dictating:true,pcm})
      if(!dialog.open)return
      if(r.text.length>140)throw Error('140자 이내로 짧게 말씀해 주세요.')
      set(r.text);lock(false)
     },error,mic)
     if(dialog.open&&stopMic){
      recording=true;waiting=false;mic.disabled=false;mic.textContent='녹음 끝내기'
      msg.textContent='최대 12초 동안 말씀하세요.'
     }
     return
    }
    const value=draft.value.trim()
    if(!value)throw Error('문구를 선택하거나 내용을 입력하세요.')
    lock(true)
    const polish=op==='polish'
    msg.textContent=polish?'로컬 AI가 문장을 다듬고 있습니다…':'입력 내용을 확인하고 있습니다…'
    const r=await api('salon/assist',{field:k,value,polish})
    if(!dialog.open)return
    const v=r.value
    if(polish){
     lock(false)
     if(v.trim()===value){suggest.hidden=true;msg.textContent='원문과 같은 결과입니다. 현재 문구를 사용해도 좋습니다.';return}
     get('.slSuggestion p').textContent=v;suggest.hidden=false
     msg.textContent='선택하기 전까지 위 입력 내용은 유지됩니다.'
     return
    }
    if(item){
     const [name,price,minutes,start]=row.querySelectorAll('input')
     delete state.refs[name.value]
     name.value=v.name;price.value=formatAmount(v.price);minutes.value=v.minutes;start.checked=v.minimum
    }else if(time){
     const [from,to]=v.split('~')
     query('[data-rest="'+k+'"]').checked=v==='휴무'
     query('[data-from="'+k+'"]').value=v==='휴무'?'':from
     query('[data-to="'+k+'"]').value=to||''
    }else if(list){
     for(const el of body.querySelectorAll('[data-list='+k+']'))el.checked=v.includes(el.value)
    }else if(options[k]){
     const choice=options[k].find(t=>t.replace(/[ ·]/g,'')===v.replace(/[ ·,.!?]/g,'').replace(/입니다$/,''))
     if(!choice)throw Error('인식한 내용과 일치하는 항목이 없어요. 위에서 선택하세요.')
     target.value=choice
    }else target.value=cost?formatAmount(v):v
    delete state.refs[k]
    dialog.close()
    toast('입력란에 반영했습니다.')
   }catch(err){error(err)}
  }
  dialog.showModal()
 }
 function field(k){
  let v=form[k],label=state.fields[k],numeric=['shoulder','chest','discount'].includes(k)
  if(['hours','sat','sun'].includes(k)){
   let [a,b]=v.split('~')
   return `<div class="slTime"><strong>${label}<small>${hints[k]}</small></strong><input type=time aria-label="${label} 시작" data-from="${k}" value="${v==='휴무'?'':a}"> – <input type=time aria-label="${label} 종료" data-to="${k}" value="${b||''}"><label><input type=checkbox data-rest="${k}" ${v==='휴무'?'checked':''}> 휴무</label>${helpButton(k,label)}</div>`
  }
  if(k==='off'||k==='channels'){
   const opts=k==='off'?[...'월화수목금토일','비정기','연중무휴']:['네이버 예약','전화','방문']
   return `<div class="slWide"><div class="slHeading"><strong>${label}</strong>${helpButton(k,label)}</div><div class="slLine">${opts.map(t=>`<label class="slChip"><input type="checkbox" data-list="${k}" value="${t}" ${v.includes(t)?'checked':''}>${t}</label>`).join('')}</div></div>`
  }
  const money=numeric&&k!=='discount'
  return `<div class="slEntry ${['note','staff','complaint','area','parking'].includes(k)?'slWide':''}"><div class="slHeading"><label for="sl-${k}">${label}${numeric?k==='discount'?' (%)':' (원)':''}</label>${helpButton(k,label)}</div>
  ${options[k]?`<select id="sl-${k}" data-field="${k}"><option value="">${safe(hints[k])}</option>${options[k].map(t=>`<option ${v===t?'selected':''}>${t}</option>`).join('')}</select>`:['staff','complaint','note'].includes(k)?`<textarea id="sl-${k}" data-field="${k}" rows="2" maxlength="140" placeholder="${hints[k]||''}">${safe(v)}</textarea>`:`<input id="sl-${k}" data-field="${k}" maxlength="140" ${numeric?'inputmode="numeric"':''} ${money?'data-money':''} value="${safe(money?formatAmount(v):v)}" placeholder="${hints[k]||'미등록'}">`}</div>`
 }
 function collect(){
  for(const el of body.querySelectorAll('[data-field]'))form[el.dataset.field]=el.hasAttribute('data-money')?plainAmount(el.value):el.value.trim()
  for(const el of body.querySelectorAll('[data-from]')){
   const k=el.dataset.from,b=query('[data-to="'+k+'"]').value
   form[k]=query('[data-rest="'+k+'"]').checked?'휴무':el.value||b?el.value+'~'+b:''
  }
  for(const k of ['off','channels']){
   if(!query('[data-list='+k+']'))continue
   form[k]=Array.from(body.querySelectorAll('[data-list='+k+']:checked'),el=>el.value).join(step===1?'':', ')
  }
  if(step===2)form.items=Array.from(body.querySelectorAll('.slItem'),row=>{
   const [a,b,c,d]=row.querySelectorAll('input')
   return {name:a.value.trim(),price:plainAmount(b.value),minutes:c.value.trim(),minimum:d.checked}
  })
 }
 function preview(){
  const {missing,changes,sections,origin,refs}=state
  const jump=label=>{
   const key=({'서비스 가격':'items','기장 요금 대상':'length','휴무일 충돌':'off'})[label]||
    Object.keys(state.fields).find(k=>state.fields[k]===label)
   const index=key==='items'?2:groups.findIndex(group=>group.includes(key))
   return index<0?safe(label):`<button data-step="${index}" data-jump="${key}">${safe(label)}</button>`
  }
  return `<div class="slHint">${missing.length?'확인할 항목을 선택해 입력하세요.<div class="slLine">'+missing.map(jump).join('')+'</div>':'필수 항목을 채웠습니다. 가격과 예외 조건을 확인해 주세요.'}</div>
   ${changes.length?`<div class="slDiff"><strong>적용 중인 정책과 다른 내용 ${changes.length}건</strong>${changes.map(([k,a,b])=>`<p>${safe(k)}　<del>${safe(a||'미등록')}</del> → <b>${safe(b||'삭제')}</b></p>`).join('')}</div>`:''}
   <div class="slGrid">${sections.map(x=>`<details><summary><small>${x.code}</small> ${x.title}</summary>${x.lines.map(l=>'<p>'+safe(l)+'</p>').join('')||'미등록 · 담당자 확인'}</details>`).join('')}</div>
   ${origin?`<details><summary>가져온 자료 · ${safe(origin)}</summary>${Object.entries(refs).map(([k,r])=>safe(state.fields[k]||k)+' · '+safe(r)).join('<br>')}</details>`:''}
   <details><summary>예상 질문과 답변 · ${state.faq.length}개</summary>${state.faq.map(x=>'<p><strong>'+safe(x.question)+'</strong><br>'+safe(x.answer)+'</p>').join('')}</details>
   <h3>적용 전 상담 확인</h3>
   <div class="slLine"><input id="slQuestion" maxlength="300" aria-label="테스트 질문" placeholder="남자 커트 얼마예요?"><button data-do="test">답변 듣기</button><button data-do="rehearse">음성 리허설</button></div>
   <div id="slResult" role="status"></div>
   <small>예약 확정과 직원 전화 연결은 지원하지 않습니다. 운영 중 변경은 음성 리허설 통과가 필요합니다.</small>
   ${changes.length?'<label><input id="slOverride" type=checkbox> 변경 전후 내용을 확인했습니다.</label>':''}
   <label><input id="slApproval" type=checkbox> 매장 정책을 확인했으며 상담에 적용합니다.</label>`
 }
 function draw(reset=false){
  const gaps=step===6&&state.origin==='가격표 사진'?Object.keys(photoFields).filter(k=>state.missing.includes(state.fields[k])):[]
  const last=step===6&&!gaps.length
  body.innerHTML=`<section class="card salonBox"><div class="slLine"><h2>매장 정보</h2><small>${safe(p.shop)} · ${state.version?'적용 v'+state.version:'적용 전'}</small></div>
   ${state.studentGap?'<button data-step="5">확인할 질문 · 학생 할인 대상과 조건은 어떻게 되나요? →</button>':''}
   <div class="slSteps">${steps.map((x,i)=>`<button data-step="${i}" aria-pressed="${i===step}">${x}</button>`).join('')}</div>
   <h3>${gaps.length?'빠진 정보 '+gaps.length+'개만 입력하세요':last?'적용할 매장 정책':(step+1)+' / 6　'+['매장은 어디에 있나요?','언제 문을 여시나요?','서비스별 가격은 얼마인가요?','예약은 어떻게 받으시나요?','주차와 결제는 어떻게 하나요?','추가로 알려 주실 내용이 있나요?'][step]}</h3>
   ${last?'':'<small class="slGuide">항목별 추천 버튼에서 예시 선택 · 음성 입력 · AI 문장 다듬기</small>'}
   ${step===0?`<div class="slGrid">${field('area')}</div>`:''}
   ${step===0||step===2?uploadPanel():''}
   ${step===0?`<details class="slImport"><summary>정책서나 메모로 한 번에 채우기</summary>
   <input id="slFile" type=file accept=".docx,.xlsx,.pdf" aria-label="매장 정책서">
   <label for="slRaw">매장 정책 또는 메모</label><textarea id="slRaw" rows="2" maxlength="20000" placeholder="예) 남성 커트 20,000원 30분&#10;평일 10:00~20:00"></textarea>
   <div class="slLine"><button data-do="mic">말하기</button><button data-do="import">초안에 채우기</button></div>
   <small>PDF · XLSX · DOCX 1개(12MB 이하) 또는 한 줄에 한 항목씩 입력하세요. 파일이 우선하며 읽은 항목만 바꿉니다.</small></details>`:''}
   ${step===2?`<datalist id="slNames">${['남성 커트','여성 커트','일반펌','전체 염색','뿌리 염색','다운펌','샴푸 및 드라이'].map(t=>'<option>'+t+'</option>').join('')}</datalist><div class="slTable"><small id="slHelp">소요 시간은 예상 서비스 시간입니다. 시작가를 체크하면 “20,000원부터”, 해제하면 “20,000원”으로 안내합니다.</small><div class="slItemHead"><span>서비스</span><span>가격(원)</span><span>소요 시간(분)</span><span>시작가</span></div>
    ${form.items.map((t,i)=>`<div class="slItem"><input list="slNames" placeholder="예) 남성 커트" aria-label="서비스명" maxlength=32 value="${safe(t.name)}"><label><span>가격(원)</span><input placeholder="20,000" data-money inputmode=numeric aria-label="가격(원)" value="${safe(formatAmount(t.price))}"></label><label><span>소요 시간(분)</span><input placeholder="30" inputmode=numeric aria-label="소요 시간(분)" aria-describedby="slHelp" value="${safe(t.minutes)}"></label><label><span>시작가</span><input aria-label="시작가" aria-describedby="slHelp" type=checkbox ${t.minimum?'checked':''}></label>${helpButton("item",(i+1)+"번 서비스",i)}<button data-remove-row="${i}" aria-label="서비스 삭제">×</button></div>`).join('')}
    <button data-do="add">＋ 서비스 추가</button></div><small>기장 추가금은 한 번만 적용합니다. 첫 방문 할인은 펌·염색 기본료에만 적용하며 중복되지 않습니다.</small>`:''}
   ${gaps.length?'<div class="slGrid slGaps">'+gaps.map(k=>field(k).replace(state.fields[k],photoFields[k])).join('')+'</div>':last?preview():step===0?'':step===1?`<div class="slSchedule"><div>${groups[step].slice(0,3).map(field).join('')}</div><div>${groups[step].slice(3).map(field).join('')}</div></div>`:'<div class="slGrid">'+groups[step].map(field).join('')+'</div>'}
   <div role=status id="slStatus"></div>
   <div class="slFoot">${step?'<button data-step="'+(step-1)+'">이전</button>':''}
   ${last?`<button class="primary" data-do="publish" ${state.missing.length?'disabled':''}>승인하고 적용</button>`:`<button data-do="save">임시 저장</button><button class="primary" data-step="${Math.min(6,step+1)}">${step>=5?'미리보기':'다음 →'}</button>`}</div></section>`
  if(step===0){
   const upload=query('.slUpload')
   upload.before(query('#slStatus'),query('.slFoot'))
   upload.querySelector('[data-photo="camera"]').classList.remove('primary')
  }
  if(query('.slImport')){
   if(importPanel)query('.slImport').replaceWith(importPanel)
   else importPanel=query('.slImport')
  }
  if(reset){saved=snapshot();imported=false}
  bindPhoto(query('.salonBox'))
  query('.salonBox').oninput=e=>{
   if(!e.isComposing&&e.target.hasAttribute('data-money'))updateAmount(e.target)
  }
  query('.salonBox').onchange=e=>{
   const el=e.target
   if(el.dataset.list==='off'&&el.checked)body.querySelectorAll('[data-list=off]').forEach(t=>{if(t!==el&&(t.value.length>1||el.value.length>1))t.checked=false})
   if(el.closest('.slItem'))delete state.refs[el.closest('.slItem').querySelector('input').value]
   if(el.dataset.field)delete state.refs[el.dataset.field]
  }
  query('.salonBox').onclick=async e=>{
   const b=e.target.closest('button')
   if(!b||busy)return
   const action=b.dataset.do,box=query('.salonBox'),status=query('#slStatus')
   const call=x=>api('salon',{revision:state.revision,action,...x})
   if(stopMic){stopMic(false);return}
   try{
    collect()
    if(b.dataset.assist){openHelper(b);return}
    if(action==='add'){form.items.push({});draw();query('.slItem:last-of-type input')?.focus();return}
    if(b.dataset.removeRow!=null){form.items.splice(+b.dataset.removeRow,1);draw();return}
    if(action==='mic'){
     b.textContent='녹음 끝내기'
     const reset=err=>{b.textContent='말하기';if(err)toast(err.message)}
     await capture(async pcm=>{
      const r=await api('listen',{sector:p.sector,pcm,dictating:true,personal:true})
      if(box.isConnected){query('#slRaw').value+=r.text+'\n';reset();toast('인식된 금액과 서비스명을 확인하세요.')}
     },reset,b).catch(reset)
     return
    }
    busy=true;box.inert=true;status.textContent='처리 중입니다…'
    if(action==='import'){
     const f=query('#slFile').files[0]
     if(f?.size>12582912)throw Error('12MB 이하 파일을 선택하세요.')
     const file=f?await new Promise((ok,no)=>{const reader=new FileReader();reader.onload=()=>ok(reader.result.split(',')[1]);reader.onerror=no;reader.readAsDataURL(f)}):''
     const r=await api('salon/import',{form,file,name:f?.name,text:query('#slRaw').value})
     if(!Object.keys(r.refs).length)throw Error('읽은 항목이 없습니다. 서비스명과 원 단위를 확인하세요.')
     state.origin=f?.name||'메모 또는 음성';state.refs=r.refs;form=r.form;imported=true;importPanel=null;draw()
     query('#slStatus').textContent=Object.keys(r.refs).length+'개 항목 · 서비스 '+form.items.length+'개를 확인하세요. '+r.warnings.join(' ')
     return
    }
    if(action==='test'||action==='rehearse'){
     const r=await call({question:query('#slQuestion').value})
     if(!box.isConnected)return
     const out=query('#slResult')
     if(action==='test'){
      out.textContent=r.answer+' '+r.source+(r.followup?' · 사장님께 질문 — '+r.followup:'')
      player?.pause();player=new Audio('data:audio/wav;base64,'+r.audio);player.controls=true;out.append(player);player.play().catch(()=>{})
     }else out.textContent=[r.verdict,...r.rows.filter(x=>x.reason).map(x=>x.question+' · '+x.reason)].join(' / ')
     status.textContent='';return
    }
    if(action==='publish'){
     const approved=query('#slApproval').checked,override=query('#slOverride')?.checked
     if(!approved||state.changes.length&&!override)throw Error('적용 전 확인란을 선택하세요.')
     if(pendingImport()&&!confirm('초안에 채우지 않은 메모나 파일을 버리고 미리보기의 정책만 적용할까요?'))return
     const r=await call({approved,override})
     importPanel=null
     await refreshMe();if(box.isConnected)business('상담 테스트');toast('미용실 정책 v'+r.version+' 적용 완료');return
    }
    const next=Number(b.dataset.step??step)
    state=await call({action:'save',form,step:next,origin:state.origin,refs:state.refs})
    if(!box.isConnected)return
    form=state.form;step=next;draw(true)
    if(b.dataset.jump){
     const key=b.dataset.jump
     const input=key==='items'?query('.slItem [data-money]')||query('[data-do="add"]'):
      query(`[data-field="${key}"],[data-list="${key}"],[data-from="${key}"]`)
     input?.focus()
     input?.scrollIntoView({block:'center'})
    }else if(action==='save')toast(pendingImport()?'매장 항목만 저장했습니다. 메모와 파일은 초안에 채워 주세요.':'초안을 저장했습니다.')
    else query('.salonBox').scrollIntoView({block:'start'})
   }catch(err){status.textContent=err.message;toast(err.message)}
   finally{busy=false;box.inert=false}
  }
 }
 draw(true)
}
