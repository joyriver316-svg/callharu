const when=v=>v.created?new Date(v.created*1000).toLocaleString('ko-KR',{dateStyle:'medium',timeStyle:'short'}):'시각 미기록'
const head=g=>g.versions.find(v=>v.number===g.head)||g.versions[0]
function desc(v){
 if(!v.rule)return v.text
 const r=v.rule
 return [r.disabled?'사용 중지':'',r.patch?'음성 교정 · '+r.patch:'',r.phrase?'동의어 · '+r.phrase+' → '+r.word:'','연결 · '+r.topic+' → '+r.aspect].filter(Boolean).join(' / ')
}
export async function timeline(body,state={filter:'all',text:'',page:0}){
 if(!body.isConnected)return
 const data=await api('history')
 if(!body.isConnected)return
 const items=data.items
 body.innerHTML=`<section class="card" id="learnLog"><div class="between"><h2>학습 이력</h2><button id="reloadLog">새로고침</button></div>
  <div class="logTools"><select aria-label="학습 종류"><option value="all">전체</option><option value="owner">사업자 답변</option><option value="ai">AI 자동 학습</option></select>
  <input type="search" aria-label="이력 검색" placeholder="질문, 답변, 학습 표현 검색"></div>
  <small id="logCount"></small><div id="logList"></div><div class="logPages"><button>이전</button><span></span><button>다음</button></div></section>`
 const root=$('learnLog'),list=$('logList'),search=root.querySelector('input'),kind=root.querySelector('select')
 const [prev,next]=root.querySelectorAll('.logPages button')
 kind.value=state.filter;search.value=state.text
 function render(){
  const needle=state.text.toLowerCase().replaceAll(' ','')
  const rows=items.filter(g=>(state.filter==='all'||g.kind===state.filter)&&[g.title,g.topic,...g.versions.map(desc)].join(' ').toLowerCase().replaceAll(' ','').includes(needle))
  const pages=Math.max(1,Math.ceil(rows.length/8))
  state.page=Math.min(pages-1,Math.max(state.page,0))
  prev.disabled=!state.page;next.disabled=state.page===pages-1
  root.querySelector('.logPages span').textContent=(state.page+1)+' / '+pages
  $('logCount').textContent=rows.length+'개 항목 · 변경 이력을 펼쳐 이전 버전을 비교하세요.'
  const slice=rows.slice(state.page*8,state.page*8+8)
  list.innerHTML=slice.map((g,i)=>{
   const v=head(g),ai=g.kind==='ai'
   return `<div class="logRow" data-entry="${i}"><div class="logMeta"><span class="${g.kind}">${ai?'AI 학습':'사업자 답변'}</span>
    <small>${!g.active?'이전 자료':v.rule?.disabled?'사용 중지':'적용 중'} · v${v.number} · ${esc(v.action)} · ${when(v)}</small></div>
    <div class="logMain"><div><strong>${esc(g.title)}</strong><p>${esc(desc(v))}</p></div>
    ${g.active?'<button data-edit>수정</button>':''}</div>
    ${g.versions.length>1?`<details><summary>변경 이력 ${g.versions.length}건</summary>
    ${g.versions.map(x=>`<div class="logMain"><div><small>v${x.number} · ${esc(x.action)} · ${when(x)}</small><p>${esc(desc(x))}</p></div>
    ${x!==v&&g.active?'<button data-restore="'+x.number+'">복원</button>':''}</div>`).join('')}</details>`:''}</div>`
  }).join('')||'<p>표시할 이력이 없습니다.</p>'
  list.querySelectorAll('button').forEach(b=>b.onclick=()=>{
   const g=slice[b.closest('.logRow').dataset.entry]
   change(g,g.versions.find(v=>v.number===Number(b.dataset.restore)))
  })
 }
 function change(g,target){
  const v=head(g),r=v.rule
  const field=(k,name)=>`<label>${name}<input name="${k}" maxlength="${k==='patch'?160:40}" value="${esc(r[k])}"></label>`
  show(target?'이전 버전 복원':'학습 내용 수정',`<form id="logForm" class="stack tight"><strong>${esc(g.title)}</strong>
   <div class="logCompare"><small>현재 v${v.number}</small><p>${esc(desc(v))}</p></div>
   ${target?`<div class="logCompare restore"><small>복원할 v${target.number}</small><p>${esc(desc(target))}</p></div><small>선택한 내용을 새 버전으로 적용합니다. 지금 내용도 다시 복원할 수 있습니다.</small>`:
    r?`${field('patch','음성 인식 교정 문장 (선택)')}<div class="grid2 tight">${field('phrase','인식 표현')}${field('word','표준 용어')}</div>
    <small>질문에 있는 표현과 같은 분류의 용어를 연결하세요. 두 칸을 비우면 이 문장에만 적용합니다.</small>
    <label class="check"><input name="disabled" type="checkbox" ${r.disabled?'checked':''}>이 규칙 사용 중지</label>`:
    `<label>고객에게 안내할 답변<textarea name="text" maxlength="250" rows="3" required>${esc(v.text)}</textarea></label><small>저장한 답변은 다음 상담부터 적용됩니다.</small>`}
    ${submit(target?'복원 적용':'수정 적용')}</form>`)
  form('logForm',async(d,fd)=>{
   await api('history',{...d,disabled:fd.has('disabled'),id:g.id,revision:data.revision,restore:target?.number})
   modal.close();toast(target?'이전 버전을 복원했습니다.':'수정한 내용을 적용했습니다.')
   await refreshMe()
   if(root.isConnected)await timeline(body,state)
  })
 }
 $('reloadLog').onclick=()=>timeline(body,state)
 kind.onchange=()=>{state.filter=kind.value;state.page=0;render()}
 search.oninput=()=>{state.text=search.value;state.page=0;render()}
 prev.onclick=()=>{state.page--;render()};next.onclick=()=>{state.page++;render()}
 render()
}
