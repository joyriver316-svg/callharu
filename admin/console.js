'use strict'
const $=id=>document.getElementById(id),page=$('page'),nav=document.querySelector('nav')
const base='/policy-auth/console/',auth='/policy-auth/'
const tabs=[
 ['home','대시보드','M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z'],
 ['shops','고객·매장','M4 10v11h16V10M2 10l3-7h14l3 7M2 10q3 5 7 0q3 5 6 0q4 5 7 0M9 21v-6h6v6'],
 ['materials','상담 자료','M5 3h10l4 4v14H5zM14 3v6h5M9 13h6M9 17h5'],
 ['answers','답변 학습','M3 4h18v13H9l-6 4zM8 10l3 3 5-6'],
 ['phone','전화 연결','M6 3H3c0 10 8 18 18 18v-5l-5-2-2 2a17 17 0 0 1-6-6l2-2-2-5z'],
 ['tasks','예약·업무','M3 5h18v16H3zM7 3v4M17 3v4M3 10h18M8 15l3 3 5-5'],
 ['reports','서비스 분석','M3 3v18h18M8 16v-5M13 16V6M18 16V9'],
 ['billing','요금·비용','M2 5h20v14H2zM2 10h20M6 15h4'],
 ['sales','영업 관리','M3 18l6-6 4 4 8-10M14 6h7v7'],
 ['accounts','계정·권한','M8 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8M2 21v-3q6-8 12 0v3M16 8h6M19 5v6'],
 ['masters','마스터 관리','M4 6c0-4 16-4 16 0v12c0 4-16 4-16 0zM4 6c0 4 16 4 16 0M4 12c0 4 16 4 16 0'],
 ['system','시스템 관리','M3 4h18v6H3zM3 14h18v6H3zM7 7h1M7 17h1']
]
const isolated=location.host==='127.0.0.1:8030'
const groups={
 live:[['operations','운영 대시보드','/operations'],['monitor','실시간 상담 관제','/monitor'],['calls','고객 통화 이력','/calls'],['pending','미처리 상담','/pending']],
 ai:[['policy','상담 AI 관리','/admin/policies'],['direct','내 목소리로 상담 테스트','/stream?mode=direct'],['simulate','AI 모의 통화','/stream'],['local','로컬 모의 통화','/admin/local']],
 reports:[['diagnosis','AI 상담 역량 진단','/diagnosis'],['quality','상담 품질 평가','/quality'],['training','협상 자동 훈련','/training'],['recordings','녹음 분석','/recordings'],['engines','AI 엔진 비교','/admin/engines']],
 billing:[['budget','운영 비용','/admin/engines#budget']],
 accounts:[['roles','계정 및 권한','/admin/policies#accounts']],
 system:[['settings','시스템 설정','/admin/policies#system']]
}
const production=location.hostname==='admin.callharu.kr'
if(production){
 groups.reports=groups.reports.filter(([id])=>id!=='quality')
 groups.ai=groups.ai.filter(([id])=>id!=='local')
}
const kinds={shops:'매장',materials:'매장',answers:'매장',phone:'운영',live:'운영',ai:'운영',tasks:'운영',reports:'분석·영업',billing:'분석·영업',sales:'분석·영업',accounts:'관리',masters:'관리',system:'관리'}
document.querySelector('.env').textContent=production?'운영 DB':isolated?'개발 DB':'공유 DB'
tabs.splice(5,0,['live','상담 관제','M2 12h4l3-8 5 16 3-8h5'],['ai','상담 AI','M4 4h16v13H9l-5 4zM8 9h8M8 13h5'])
function toolsBar(active){
 const items=groups[view]
 if(!items)return ''
 const defaults={reports:'서비스 요약',billing:'요금·손익',accounts:'담당자',system:'상태·백업'}
 const choices=defaults[view]?[['',defaults[view]],...items]:items
 return '<div class="tabs lab-tabs">'+choices.map(([key,label])=>'<a href="#'+view+(key?'/'+key:'')+'" '+(key===active?'class="active" aria-current="page"':'')+'>'+label+'</a>').join('')+'</div>'
}
function toolPage(raw){
 if(!groups[view])return false
 const items=groups[view]
 const item=items.find(([key])=>key===raw)||(['live','ai'].includes(view)&&items[0])
 if(!item)return false
 const [key,label,src]=item
 document.title=label+' · Callharu 관리'
 page.innerHTML='<div class="heading"><h1>'+label+'</h1><div class="actions"><small>'+(isolated?'개발 전용 · 실제 발신 없음':'공유 서버')+'</small><a class="btn" target="_blank" rel="noopener" href="'+src+'">크게 보기 ↗</a></div></div>'+toolsBar(key)+'<iframe class="lab-frame" title="'+label+'" allow="microphone \'self\'" src="'+src+'"></iframe>'
 return true
}
let user,data,view,uid,detail,seq=0,timer
// The shop the manager is looking at: menus that show one shop keep to it until 전체 보기.
const perShop=['shops','materials','answers','phone','tasks','reports']
let picked=Number(sessionStorage.getItem('cg-shop'))||0
function pick(id){picked=id;id?sessionStorage.setItem('cg-shop',id):sessionStorage.removeItem('cg-shop')}
const e=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const n=v=>Number(v||0).toLocaleString('ko-KR')
const date=t=>t?new Date(t*1000).toLocaleString('sv-SE',{timeZone:'Asia/Seoul'}).slice(0,16):'—'
const tag=(s,c='')=>'<span class="tag '+c+'">'+e(s)+'</span>'
const btn=(text,action,id='',cls='')=>'<button type="button" class="'+cls+'" data-act="'+action+'" data-id="'+e(id)+'">'+e(text)+'</button>'
const go=(text,path)=>'<a class="btn" href="'+e(path)+'">'+e(text)+'</a>'
const card=(title,body,act='')=>'<section><div class="line"><h2>'+e(title)+'</h2><div class="actions">'+act+'</div></div>'+body+'</section>'
const metrics=items=>'<div class="metrics">'+items.map(([k,v])=>'<div class="metric">'+e(k)+'<strong>'+e(v)+'</strong></div>').join('')+'</div>'
const empty=text=>'<p class="empty">'+e(text)+'</p>'
const note=text=>'<p class="notice">'+e(text)+'</p>'
const table=(headers,rows,msg='표시할 내역이 없습니다.')=>rows.length?'<div class="wrap"><table><thead><tr>'+headers.map(x=>'<th>'+e(x)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(row=>'<tr>'+row.map(v=>'<td>'+v+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>':empty(msg)
const text=v=>'<div class="text">'+e(v)+'</div>'
const field=(name,title,type='text',options='')=>'<label>'+e(title)+'<input name="'+name+'" type="'+type+'" '+options+'></label>'
const submit=t=>'<button class="primary" type="submit">'+e(t)+'</button>'
const sum=(list,k)=>list.reduce((s,r)=>s+(r[k]||0),0)
const shop=id=>data.shops.find(x=>x.uid===id)
const who=s=>s.phone?s.phone.replace(/^(\d{3})(\d{4})(\d{4})$/,'$1-$2-$3'):s.login
const name=s=>!s?tag('삭제된 매장','muted'):'<a href="#shops/'+s.uid+'">'+e(s.shop)+'</a><small>'+e(who(s))+'</small>'
const line=s=>!s.line?.active?tag('미연결','muted'):!s.line.linked?tag('연결 확인','warn'):s.stale?tag('변경 있음','warn'):tag('코드 연결','good')
function toast(msg,error=false){
 clearTimeout(timer);$('toast').className=error?'error':'';$('toast').textContent=msg;$('toast').hidden=false
 timer=setTimeout(()=>$('toast').hidden=true,error?6000:3200)
}
async function api(path,body){
 const r=await fetch(path,{cache:'no-store',method:body?'POST':'GET',headers:body?{'Content-Type':'application/json','X-CG-Policy':'1','X-Callharu':'1'}:{},body:body?JSON.stringify(body):undefined})
 const out=await r.json().catch(()=>({}))
 if(!r.ok){
  if(r.status===401&&user){user=null;void load()}
  throw Error(typeof out.detail==='string'?out.detail:'요청을 완료할 수 없습니다. ('+r.status+')')
 }
 return out
}
function login(setup){
 nav.hidden=true;$('user').innerHTML=''
 page.innerHTML='<div class="login">'+tag(production?'Callharu · 운영 DB':isolated?'Callharu · 개발 DB':'Callharu · 공유 DB')+'<h1>'+(setup?'첫 관리자 등록':'관리자 로그인')+'</h1><p>'+(setup?'서버에 직접 연결하여 첫 관리자 계정을 만드세요.':'고객 앱과 구분된 관리자 계정을 사용하세요.')+'</p><form class="stack" data-form="'+(setup?'setup':'login')+'">'+(setup?field('name','관리자 이름','text','required maxlength="50"'):'')+field('login','아이디','text','autocomplete="username" required minlength="3" maxlength="48"')+field('password',setup?'비밀번호 · 12자 이상':'비밀번호','password',setup?'autocomplete="new-password" minlength="12" required':'autocomplete="current-password" required')+submit(setup?'등록하고 시작하기':'로그인')+'</form><p id="error" class="error" role="alert"></p><div class="actions">'+go('신청 담당자','/leads')+go('정책 관리','/admin/policies')+'</div></div>'
}
function heading(title,sub,actions=''){
 return '<div class="heading"><div><h1>'+e(title)+'</h1><p>'+e(sub)+'</p></div><div class="actions">'+actions+btn('새로고침','reload')+'</div></div>'
}
function navigation(){
 $('user').innerHTML='<span>'+e(user.name)+'</span>'+btn('로그아웃','logout')
 nav.hidden=false
 const one=picked&&data?.shops.find(s=>s.uid===picked)
 nav.innerHTML=(picked?'<div class="pick"><span>선택한 매장</span><b>'+e(one?one.shop:'매장 #'+picked)+'</b><button type="button" data-all>전체 보기</button></div>':'')+tabs.map(([id,title,d],i)=>(kinds[id]&&kinds[id]!==kinds[tabs[i-1][0]]?'<small><b>'+kinds[id]+'</b></small>':'')+'<a href="#'+id+(picked&&perShop.includes(id)?'/'+picked:'')+'" '+(id===view?'aria-current="page"':'')+'><svg viewBox="0 0 24 24" aria-hidden="true"><path d="'+d+'"/></svg>'+title+'</a>').join('')
 // Its own address and program: it opens in a new tab, signed in from here (admin/quality_link.py).
 if(!production) nav.insertAdjacentHTML('beforeend','<small><b>품질</b></small><a '+(isolated?'href="http://127.0.0.1:8033/" target="_blank" rel="noopener"':'href="#quality-center" data-act="quality"')+'><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 4H5v17h14V4h-3M9 2h6v4H9zM8 13l3 3 5-6"/></svg><span>품질관리 센터 ↗</span></a>')
 if(['admin-dev.callharu.kr','admin.callharu.kr'].includes(location.hostname))
  nav.insertAdjacentHTML('beforeend','<a href="/admin/quality-releases">운영 반영 관리</a>')
 nav.querySelector('[aria-current]')?.scrollIntoView({block:'nearest',inline:'nearest'})
}
function shops(rows,mode){
 const head={shops:['업종','최근 방문','상담 자료','검토 대기','전화'],answers:['미답변','학습 완료','체험 검토'],materials:['가게 안내·답변','상담 자료','기존 문서','저장 버전'],phone:['서비스 코드','프로젝트','누적 통화','적용 상태']}[mode]
 return table(['매장 · 전화번호',...head,'관리'],rows.map(s=>{
  const cells={shops:[e(s.sector),date(s.visited),s.materials+s.sources,tag(s.pending,s.pending?'warn':'muted'),line(s)],answers:[tag(s.pending,s.pending?'warn':'muted'),s.learned,s.unresolved],materials:[s.rules,s.materials,s.sources,s.revision?'v'+s.revision:'기본 정보'],phone:[s.line?.active?e(s.line.code):'—',s.line?'#'+s.line.project:'—',s.line?.calls||0,line(s)]}
  return [name(s),...cells[mode],go({shops:'상세',answers:'검토',materials:'자료 보기',phone:'연결 관리'}[mode],'#'+mode+'/'+s.uid)]
 }))
}
function dashboard(){
 const all=data.shops,waiting=data.tasks.filter(t=>t.state==='대기')
 const focus=all.filter(s=>s.pending||s.stale||s.unresolved)
 return heading('운영 현황',date(data.now)+' 기준 · '+(production?'운영 DB':isolated?'개발 DB':'공유 DB'),go('고객 앱','/app'))+
 metrics([['등록 매장',n(all.length)],['검토할 질문',n(sum(all,'pending'))],['대기 업무',n(waiting.length)],['연결된 매장',n(all.filter(s=>s.line?.linked&&s.line.active).length)]])+
 '<div class="split">'+card('처리할 일',table(['항목','건수',''],[['답변 학습',sum(all,'pending'),go('검토','#answers')],['전화 정책 변경',all.filter(s=>s.stale&&s.line.active).length,go('확인','#phone')],['미처리 업무',waiting.length,go('일정','#tasks')]]))+
 card('시스템 상태',table(['항목','상태'],[[isolated?'모의 상담 모델':'고객 앱 모델',tag(data.models?'연결됨':'미연결',data.models?'good':'warn')],['전화 수신',tag(data.kat?'서명 키 설정됨':'키 없음',data.kat?'':'warn')],['최근 백업',e(data.backups[0]?.slice(0,15)||'백업 없음')]]),go('시스템 관리','#system'))+'</div>'+
 card('확인이 필요한 매장',focus.length?shops(focus,'shops'):empty('현재 검토할 질문이나 변경된 전화 정책이 없습니다.'),go('전체 매장','#shops'))+
 card('최근 활동',audit(data.audit.slice(0,5)),go('전체 기록','#system'))
}
function listView(){
 let all=data.shops.slice()
 if(view==='answers')all.sort((a,b)=>b.pending-a.pending)
 const intro={shops:'고객 계정과 매장별 설정을 함께 확인하세요.',materials:'가게 안내, 업로드 자료와 기존 문서를 매장별로 조회합니다.',answers:'미답변이 많은 매장부터 확인합니다. 학습 결과는 고객 앱에 반영됩니다.',phone:'KAT 서비스 코드를 관리합니다. 외부 전화번호 착신은 변경하지 않습니다.'}
 const links=view==='phone'?go('상담 정책','/admin/policies')+go('실시간 관제','/monitor')+go('통화 이력','/calls')+go('미처리 상담','/pending'):''
 return heading(tabs.find(t=>t[0]===view)[1],intro[view],links)+card('전체 '+all.length+'곳','<div id="results">'+shops(all,view)+'</div>','<input id="filter" type="search" aria-label="매장 검색" placeholder="매장명, 전화번호, 업종 검색">')
}
function testForm(){
 return '<form data-form="test" class="actions"><input name="question" required maxlength="160" placeholder="예) 주차할 수 있나요?" aria-label="테스트 질문">'+submit('답변 테스트')+'</form><div id="result" role="status"></div>'
}
function detailView(){
 const s=shop(uid),d=detail
 const top=heading(s.shop,who(s)+' · '+s.sector+' · 매장 #'+uid,go('전체 매장','#'+view))+
 '<div class="tabs">'+['shops','materials','answers','phone','tasks','reports'].map((v,i)=>'<a class="'+(view===v?'active':'')+'" href="#'+v+'/'+uid+'">'+['기본 정보','상담 자료','답변 학습','전화 연결','예약·업무','분석'][i]+'</a>').join('')+'</div>'
 const rules=()=>table(['안내 항목 · 질문','답변'],d.rules.map(([q,a])=>[text(q),text(a)]),'저장된 안내가 없습니다.')
 if(view==='shops')return top+metrics([['상담 자료',s.sources+s.materials],['학습 대기',s.pending],['체험 기록',s.tests],['누적 전화',s.line?.calls||0]])+
 card('기본 정보',table(['항목','내용'],[['가입',date(s.joined)],['최근 방문',date(s.visited)],['첫인사',text(d.greeting)],['마지막 인사',text(d.closing||'—')],['전화 연결',line(s)]]))+
 card('매장 답변 확인',s.revision?testForm():note('고객이 앱에서 가게 정보를 저장한 후 답변을 테스트할 수 있습니다.'))+card('등록 안내',rules())+card('변경·조회 기록',audit(data.audit.filter(r=>r.uid===uid)))
 if(view==='materials')return top+card('고객 앱 상담 자료',d.materials.map(m=>'<details><summary>'+e(m.title)+' · '+m.entries.length+'건 '+(m.paused?'중지':'')+'</summary>'+table(['질문','답변'],m.entries.map(r=>[text(r.question),text(r.answer)]))+'</details>').join('')||empty('업로드한 자료가 없습니다.'))+
 card('기존 문서',d.sources.map(r=>'<details><summary>'+e(r.name)+' · '+e(r.kind)+'</summary>'+text(facts(r.facts))+'</details>').join('')||empty('기존 문서가 없습니다.'))+card('전화 정책 적용 대상',rules())
 if(view==='answers')return top+card('답변 검토',d.inbox.map((r,i)=>'<details '+(i===0?'open':'')+'><summary>'+tag({pending:'검토 대기',learned:'학습 완료',ignored:'제외'}[r.state],r.state==='pending'?'warn':'good')+' '+e(r.question)+' · '+n(r.count)+'회</summary>'+
 note('이전 답변 · '+(r.preview||'기록 없음'))+(r.protected?note('직접 확인이 필요한 질문입니다.'): '<form data-form="learn" class="stack" data-row="'+i+'"><label>학습할 답변<textarea name="answer" required maxlength="350">'+e(r.answer||d.rules.find(x=>x[0]===r.topic)?.[1]||'')+'</textarea></label>'+submit('답변 저장')+'</form>')+
 '<div class="actions">'+(r.state==='pending'?btn('제외','ignore',i):btn('검토 대기로 되돌리기','undo',i))+(r.previous&&!r.protected?btn('이전 답변 복원','restore',i):'')+'</div></details>').join('')||empty('검토할 질문이 없습니다.'))+
 card('학습 결과 확인',s.revision?testForm():empty('가게 정보 저장 후 사용 가능합니다.'))+
 card('최근 체험 기록',table(['일시','질문','답변','상태'],d.history.map(r=>[date(r.created),text(r.question),text(r.answer),r.review&&!r.done?'검토 필요':'처리'])) )
 if(view==='phone')return top+card('전화 정책',line(s)+note('매장별 4자리 서비스 코드로 전화 프로젝트를 연결합니다. 가게 안내와 활성 자료, 직접 학습한 답변을 적용합니다. 외부 착신은 별도입니다.')+
 '<form class="actions" data-form="connect">'+field('code','서비스 코드','text','inputmode="numeric" pattern="[0-9]{4}" required value="'+e(s.line?.code)+'"')+submit(s.line?.active?'변경 사항 적용':'프로젝트 연결')+(s.line?.active?btn('연결 해제','disconnect','','danger'):'')+'</form>',go('정책 보기','/admin/policies'+(s.line?'?project='+s.line.project:'')))+
 card('적용할 안내 '+d.rules.length+'건',note('첫인사 · '+d.greeting)+rules())
 return top+(view==='tasks'?tasks():reports())
}
function facts(raw){
 try{return Object.entries(JSON.parse(raw)).map(([k,v])=>typeof v==='object'?Object.values(v).join(' · '):k+' · '+v).join(' / ')}catch{return raw}
}
function tasks(){
 const rows=data.tasks.filter(t=>!uid||t.uid===uid)
 const requests=data.requests.filter(t=>!uid||t.uid===uid)
 return card('예약·업무 '+rows.length+'건',table(['매장','종류','일정','내용','상태','처리'],rows.map(t=>[name(shop(t.uid)),e(t.kind),e(t.slot.replace('T',' ')||'미지정'),text(t.label+' · '+t.note),tag(t.state,t.state==='대기'?'warn':''),
 '<div class="actions">'+(t.state==='대기'?btn('승인','approve',t.id):t.state==='승인'?btn('완료','finish',t.id):'')+(['대기','승인'].includes(t.state)?btn('취소','cancel',t.id,'danger'):'')+'</div>'])))+
 card('최근 상담 요청',table(['매장','접수일','문의','응답'],requests.map(t=>[name(shop(t.uid)),date(t.created),text(t.question),text(t.reply||'미답변')])))
}
function reports(){
 const all=data.shops.filter(s=>!uid||uid===s.uid),tests=sum(all,'tests'),missing=sum(all,'unresolved')
 return metrics([['체험 질문',tests],['미처리 체험',missing],['학습 완료',sum(all,'learned')],['전화 누계',sum(all.map(s=>s.line||{}),'calls')]])+
 card('매장별 이용 현황',table(['매장','체험 질문','체험 검토 완료율','학습 대기','실제 통화 기록','최근 방문'],all.map(s=>[name(s),s.tests,s.tests?Math.round(100*(1-s.unresolved/s.tests))+'%':'—',s.pending,s.line?.calls||0,date(s.visited)]))+
 note('체험 검토 완료율은 전체 체험 질문 중 미처리 검토 건을 제외한 비율입니다. 답변 정확도와 별개입니다.'),go('상담 진단','/diagnosis'))
}
function billing(){
 const b=data.billing,rows=b.rows.filter(r=>!picked||r.uid===picked)
 return heading('요금·비용',(picked?shop(picked).shop+' · ':'')+b.period+' · 미입력 매출과 비용은 요금표 기준 추정치입니다.',go('요금표·손익 수정','/leads#billing'))+
 metrics([['예상 매출',n(sum(rows,'sales'))+'원'],['예상 비용',n(sum(rows,'expense'))+'원'],['예상 손익',n(sum(rows,'profit'))+'원'],['유료 매장',rows.filter(r=>r.tier>0).length]])+
 card('월별 사용량',table(['매장','요금제','상담','음성(분)','AI 응답','매출','비용','손익'],rows.map(r=>[name(shop(r.uid)),e(b.names[r.tier]),...r.usage.map(n),n(r.sales),n(r.expense),n(r.profit)])))
}
function sales(){
 return heading('영업 관리','신청부터 체험 전환과 유지까지 관리합니다.',go('사전 신청 관리','/leads'))+
 (picked?card('전체 기준',note('영업 관리는 매장별로 나뉘지 않아, 매장을 선택해도 전체 신청 현황을 보여 줍니다.')):'')+
 card('신청 현황 · '+sum(data.leads,'total')+'건',table(['진행 단계','건수'],data.leads.map(r=>[e(r.stage),r.total])))+
 card('영업 분석','<div class="actions">'+[['경영 대시보드','executive'],['무료 체험 전환','conversion'],['이탈 예방','retention'],['매출 예측','forecast'],['매출 목표','goals'],['목표 달성','progress'],['브리핑','briefing']].map(([k,v])=>go(k,'/leads#'+v)).join('')+'</div>')
}
function projectRoles(){
 const projects=data.shops.filter(s=>s.line)
 if(!projects.length)return note('전화 프로젝트를 연결한 후 담당자별 접근 권한을 지정할 수 있습니다.')
 return '<label>프로젝트 선택<select id="project"><option value="">매장을 선택하세요</option>'+projects.map(s=>'<option value="'+s.line.project+'">'+e(s.shop)+' · #'+s.line.project+'</option>').join('')+'</select></label><div id="roles"></div>'
}
document.addEventListener('change',async ev=>{
 if(ev.target.id!=='project')return
 const pid=ev.target.value,host=$('roles')
 host.replaceChildren()
 if(!pid)return
 try{
  const list=await api('/project-options/'+pid+'/members')
  if(ev.target.value!==pid)return
  host.innerHTML=table(['담당자','권한'],list.map(r=>[e(r.name)+' · '+e(r.login),
   '<form data-form="role" class="actions"><input type="hidden" name="project" value="'+pid+'"><input type="hidden" name="user" value="'+r.id+'"><select name="role" aria-label="프로젝트 권한">'+
   [['','없음'],['viewer','조회'],['editor','편집'],['approver','승인']].map(([k,v])=>'<option value="'+k+'" '+(k===r.role?'selected':'')+'>'+v+'</option>').join('')+'</select>'+submit('권한 저장')+'</form>']))
 }catch(err){toast(err.message,true)}
})
function accounts(list){
 return heading('계정·권한','고객 계정은 고객·매장에서 확인하세요. 담당자는 배정된 상담만 볼 수 있습니다.',go('신청 담당자 화면','/leads'))+
 card('관리자와 담당자',table(['이름','아이디','권한','최근 로그인','상태','접근 관리'],list.map(r=>[e(r.name),e(r.login),r.admin?'관리자':'담당자',e(r.last_login||'—'),tag(r.enabled?'사용 중':'중지',r.enabled?'good':'muted'),r.id===user.id?'본인':btn(r.enabled?'중지':'활성화',r.enabled?'disable':'enable',r.id)])))+
 card('담당자 추가','<form class="actions" data-form="staff">'+field('name','이름','text','required maxlength="50"')+field('login','아이디','text','required minlength="3" maxlength="48"')+field('password','비밀번호 · 12자 이상','password','required minlength="12" autocomplete="new-password"')+submit('계정 만들기')+'</form>')+
 card('프로젝트 권한',projectRoles()+note('프로젝트별로 담당자의 역할을 지정하세요.'))+
 card('내 비밀번호 변경','<form class="actions" data-form="password">'+field('old','현재 비밀번호','password','required')+field('password','새 비밀번호','password','required minlength="12" autocomplete="new-password"')+submit('변경')+'</form>')
}
function audit(list){
 return table(['시각','담당자','작업','매장','대상'],list.map(r=>[date(r.at),e(r.actor),e(r.action),e(shop(r.uid)?.shop||'—'),e(r.detail)]))
}
function masters(list,key){
 const item=list.find(m=>m.key===key)||list[0]
 return heading('마스터 관리','서비스 전체가 함께 쓰는 기준 값입니다.')+
 '<div class="tabs lab-tabs">'+list.map(m=>'<a href="#masters/'+m.key+'" '+(m===item?'class="active" aria-current="page"':'')+'>'+e(m.title)+'</a>').join('')+'</div>'+
 card(item.title,note(item.note)+note('지금은 조회만 할 수 있습니다. 값을 바꾸려면 개발자에게 요청해 주세요.'),tag(item.kind))+
 item.tables.map(t=>card(t.title,table(t.head,t.rows.map(r=>r.map(v=>e(v)))))).join('')
}
function system(){
 return heading('시스템 관리','관리 환경 · '+location.host,isolated?'':go('정책 시스템 설정','/admin/policies#system'))+
 metrics([[isolated?'모의 상담 모델':'고객 앱 모델',data.models?'연결됨':'미연결'],['전화 서명 키',data.kat?'설정됨':'없음'],['디스크 여유',(data.free/1073741824).toFixed(1)+' GB'],['검증된 백업',data.backups.length]])+
 card('연결 상태',table(['서비스','상태'],[[isolated?'모의 상담':'고객 앱 음성·답변',e(data.transport)],['데이터 저장소',production?'운영 MariaDB · callharu_prod':isolated?'개발 MariaDB · callharu_dev':'공유 MariaDB · callharu'],['KAT 수신 경로',production?'/phone/stream':isolated?'사용 안 함':'/phone/stream · /phone-dev/stream']])+note('서명 키 설정은 외부 전화 연결 여부를 의미하지 않습니다.'))+
 card(isolated?'개발 데이터 백업':'공유 데이터 백업',note('고객·관리자·매장 데이터를 '+(isolated?'data/development/backups':'data/backups')+'에 보관합니다. 로그인 세션은 제외됩니다. 계정과 상담 정보가 포함되어 있으니 외부 공유에 주의하세요.')+
 (data.backups.length?table(['최근 백업 폴더','생성 시 검사','현재 상태'],data.backups.slice(0,5).map(b=>[e(b),tag('무결성 확인','good'),btn('다시 검사','verify',b)])):''),btn('백업 만들기','backup','','primary'))+
 card('관리자 활동 · 최근 100건',audit(data.audit))
}
async function load(){
 const ticket=++seq
 try{
  const status=await api(auth+'status')
  if(ticket!==seq)return
  user=status.user
  if(!user){data=null;detail=null;return login(status.setup && !production)}
  if(!user.admin){
   nav.hidden=true;$('user').innerHTML=btn('로그아웃','logout')
   page.innerHTML=card('담당자 계정',note('통합 관리는 관리자 계정으로 이용할 수 있습니다.')+go('배정 상담 보기','/leads')+go('상담 정책','/admin/policies'))
   return
  }
  const [id,raw]=location.hash.slice(1).split('/')
  view=tabs.some(t=>t[0]===id)?id:'home'
  uid=perShop.includes(view)?Number(raw)||0:0
  if(perShop.includes(view))pick(uid)
  navigation()
  if(toolPage(raw))return
  page.innerHTML='<p role="status">불러오는 중입니다…</p>'
  const [overview,item,staff]=await Promise.all([api(base+'overview'),uid?api(base+'shops/'+uid):null,view==='accounts'?api(auth+'accounts'):view==='masters'?api(base+'masters'):null])
  if(ticket!==seq)return
  data=overview;detail=item
  if(picked&&!shop(picked))pick(0)
  navigation()
  if(isolated&&['home','system'].includes(view)){
   const status=await api('/admin/ready')
   if(ticket!==seq)return
   data.models=status.voice==='ready'&&status.model==='ready'
   data.transport=data.models?'로컬 음성·답변 준비 완료':'음성 '+status.voice+' · 답변 '+status.model
  }
  document.title=tabs.find(t=>t[0]===view)[1]+' · Callharu 관리'
  if(uid)page.innerHTML=detailView()
  else if(['shops','materials','answers','phone'].includes(view))page.innerHTML=listView()
  else page.innerHTML=({home:dashboard,tasks:()=>heading('예약·업무','예약과 업무의 처리 상태를 확인합니다.')+tasks(),reports:()=>heading('서비스 분석','체험 질문과 전화 기록을 구분해 집계합니다.')+reports(),billing,sales,accounts:()=>accounts(staff),masters:()=>masters(staff.items,raw),system})[view]()
  if(!uid)page.insertAdjacentHTML('afterbegin',toolsBar(''))
  page.querySelectorAll('a[href]').forEach(a=>{
    for(const [group,items] of Object.entries(groups)){
     const match=items.find(item=>item[2]===a.getAttribute('href'))
     if(match)a.href='#'+group+'/'+match[0]
    }
  })
 }catch(err){
  if(ticket===seq)page.innerHTML=card('화면을 열 수 없습니다.',text(err.message)+go('관리 홈','#home')+btn('다시 시도','reload'))
 }
}
document.addEventListener('input',ev=>{
 if(ev.target.id==='filter'){
  const q=ev.target.value.trim().toLowerCase()
  $('results').innerHTML=shops(data.shops.filter(s=>[who(s),s.phone||'',s.shop,s.sector].some(v=>v.toLowerCase().includes(q))),view)
 }
})
async function act(action,button,values={},id=''){
 if(button.disabled)return
 button.disabled=true
 const selected=uid,tab=view
 try{
  if(action==='reload')return await load()
  if(action==='quality'){
   const tab=window.open('about:blank')   // before the request: a tab opened after waiting is blocked
   try{
    const {url}=await api('/admin/quality-ticket',{})
    if(tab){tab.opener=null;tab.location.replace(url)}else location.href=url
   }catch(err){tab?.close();throw err}
   return
  }
  if(action==='logout'){await api(auth+'logout',{});location.replace('/admin');return}
  if(['login','setup','password'].includes(action))await api(auth+action,values)
  else if(action==='role'){
   if(!confirm('이 프로젝트의 접근 권한을 변경할까요?'))return
   await api('/project-options/'+values.project+'/members',{user:Number(values.user),role:values.role})
  }
  else if(action==='staff')await api(auth+'accounts',values)
  else if(['enable','disable'].includes(action)){
   if(!confirm('담당자의 접근 상태를 변경할까요?'))return
   await api(auth+'accounts',{id:Number(id),enabled:action==='enable'})
  }else if(action==='verify'){await api(base+'verify',{name:id})
  }else if(action==='backup'){
   if(!confirm('현재 데이터를 이 서버에 백업할까요?'))return
   await api(base+'backup',{})
  }else if(['approve','cancel','finish'].includes(action)){
   const t=data.tasks.find(r=>r.id===Number(id))
   if(!confirm(shop(t.uid).shop+' · '+t.label+' 업무를 '+button.textContent+' 처리할까요?'))return
   await api(base+'shops/'+t.uid,{action,id:t.id,revision:t.revision})
  }else{
   const body={...values,action,fingerprint:detail.fingerprint,previous:shop(uid).line?.fingerprint}
   if(action==='test'){
    const result=await api(base+'shops/'+uid,body)
    if(uid===selected&&view===tab&&$('result'))$('result').innerHTML=note(result.answer)+'<small>'+e(result.source||result.topic)+'</small>'
    return
   }
   if(['learn','ignore','undo','restore'].includes(action)){
    const row=detail.inbox[Number(id)]
    Object.assign(body,{id:row.id,version:row.version,aliases:row.aliases||[]})
   }
   if(!confirm(shop(uid).shop+' · '+button.textContent+' 작업을 진행할까요?'))return
   await api(base+'shops/'+uid,body)
  }
  await load()
  toast(action==='login'?'로그인했습니다.':'처리했습니다.')
 }catch(err){
  if($('error'))$('error').textContent=err.message
  else toast(err.message,true)
 }finally{button.disabled=false}
}
document.addEventListener('submit',ev=>{
 ev.preventDefault()
 const form=ev.target
 act(form.dataset.form,form.querySelector('[type=submit]'),Object.fromEntries(new FormData(form)),form.dataset.row)
})
document.addEventListener('click',ev=>{
 if(ev.target.closest('[data-all]')){pick(0);return uid?location.hash='#'+view:load()}
 const b=ev.target.closest('[data-act]')
 if(b){
  if(b.tagName==='A')ev.preventDefault()
  act(b.dataset.act,b,{},b.dataset.id)
 }
})
window.addEventListener('hashchange',()=>{window.scrollTo(0,0);load()})
load()
