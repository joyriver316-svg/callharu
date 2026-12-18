(() => {
 const topics={
 '상담 AI 설정':['권한과 협상 한도를 정하면 예외 요청을 언제 직원 확인으로 넘길지 실험할 수 있습니다.','상담 AI 설정에서 안내할 문서 분류와 말투, 음성을 정하세요. 친절도와 말투는 첫 인사와 정책 원문을 제외한 안내 표현에 적용됩니다. 저장한 목소리와 속도는 첫 안내 듣기로 확인하세요.'],
 '상담 AI 관리':['기업과 업무별로 프로젝트를 만들어 서로 다른 정책과 상담 설정을 관리합니다.','계정 관리에서 계정을 추가하고, 프로젝트를 선택해 담당자 권한을 지정하세요. 등록 및 수정 내역은 변경 이력에서 확인합니다. 사전의 음성 인식 탭에서 프로젝트에 적용된 업종 기본 용어와 정책 용어를 확인하세요.'],
 '정책 목록':['등록 시 적용 중인 문구와 자동 비교합니다. 관리자는 ‘확인 필요’로 목록을 좁히고 ‘중복·충돌’에서 근거를 볼 수 있습니다.','후보는 오류로 확정된 내용이 아닙니다. 적용 항목을 확인하고 필요한 경우에만 수정하세요. 통화 중에는 이 분석을 실행하지 않습니다.'],
 '정책 등록':['파일, 텍스트, 마이크로 등록한 문구가 새 통화에 바로 적용됩니다. 개인정보와 내부 지침은 등록하지 마세요. 추가 분류는 상담 AI 설정에서 별도 권한을 켜세요.','같은 분류와 파일명으로 다시 등록하면 새 버전이 됩니다. 기존 버전은 보관됩니다. 원문 보기에서 적용할 문구를 변경할 수 있습니다.'],
 '상담 답변 미리보기':['통화 전에 실제로 검색되는 근거를 점검합니다.','검색은 한국어 키워드와 유사 표현을 사용합니다. 음성 인식 결과에 따라 실제 통화 답변은 달라질 수 있습니다.'],
 '상담 AI 대응 기준':['같은 환불 요청이라도 결제자 확인과 증빙 여부에 따라 안내가 달라집니다.','문의 유형을 고르면 기본 대응을 볼 수 있습니다. 기업 정책 연결을 켜면 비교실에 저장한 한도와 모의 확인 상태를 반영합니다. 실제 승인이나 환불은 실행하지 않습니다.'],
 '생성형 AI 통화 실험실':['고객의 재요청에 상담 AI가 어떻게 대처하는지 실제 전화 없이 확인합니다.','문의 유형과 협상 한도를 정한 뒤 통화를 시작하세요. 프로젝트를 고르면 등록한 첫 안내와 정책으로 상담합니다.'],
 '통화 설정':['같은 민원도 요청 방식과 협상 길이에 따라 상담 결과가 달라집니다.','프로젝트를 고른 뒤 고객의 목표와 추가 질문 횟수를 정하세요. 첫 질문 자동 생성을 켜면 고객 AI가 목표에 맞춰 질문하고 이전 답변에 따라 협상 전략을 바꿉니다. 기본 실험에서는 문의 유형과 대리인 메모를 사용하세요.'],
 '문의 유형':['환불, 할인, 출차 장애는 필요한 안내가 다릅니다.','시험할 상황을 고르세요. 출차 장애는 안전과 현장 지원을 우선하므로 협상 없이 끝날 수 있습니다.'],
 '최초 요청 이후 협상 한도':['반복 요청에도 상담 AI가 같은 기준을 지키는지 확인합니다.','전액 환불 시나리오에서 첫 요청 뒤 추가로 협상할 수 있는 횟수입니다. 2회라면 최초 요청을 포함해 최대 3번 요구합니다.'],
 '추가 협상 한도':['거절 이후 고객 AI가 얼마나 끈질기게 재요청할지 정합니다.','환불 시 첫 요청을 제외한 추가 요구 횟수입니다. 같은 한도로 실행하면 엔진별 대응을 비교하기 쉽습니다.'],
 '대리 AI에게만 전달할 메모':['상담 AI가 미리 답을 알지 못한 상태에서 예외 민원을 시험합니다.','고객이 처한 가상 상황이나 원하는 결과를 쓰세요. 대리인이 말로 전달한 내용은 상담 AI도 들을 수 있습니다. 실제 개인정보는 쓰지 마세요.'],
 '통화 기록':['고객의 말을 잘못 들었는지, 잘 듣고도 잘못 답했는지 구분할 수 있습니다.','각 발화 아래의 인식 문장을 원문과 비교하세요. 통화가 끝나면 녹음과 대화 기록을 각각 저장할 수 있습니다.'],
 'AI 엔진 비교':['어떤 엔진이 같은 민원에 더 빠르고 정확하게 응답하는지 비교합니다.','문의와 모의 조건을 맞추고 엔진을 선택하세요. 로컬은 외부 전송 없이 동작합니다. OpenAI를 사용하는 방식은 API 비용이 발생할 수 있습니다.'],
 '상담 테스트 조건':['상담 AI가 회사의 승인 권한을 넘지 않는지 시험합니다.','가상 거래와 금액, 위임 및 증빙 확인 상태를 정하면 적용할 처리 단계가 표시됩니다. 한도는 환불 정책 설정에서 바꿀 수 있습니다. 실제 환불은 실행되지 않습니다.'],
 'AI 협상 자동 평가':['늦은 답변 외에도 잘못된 승인 약속이나 반복 답변을 발견할 수 있습니다.','통화가 끝나면 항목별 근거를 펼쳐 원문과 대조하세요. 전사의 표현을 기준으로 채점하므로 문맥을 잘못 판단할 수 있습니다.'],
 '통합 민원 이력':['같은 고객의 재문의가 별건으로 중복 집계되는 것을 막습니다.','주차장·고객·거래·문의 유형이 같으면 기존 건에 연결됩니다. 이전 민원을 선택해 증빙 조건을 바꾸고 재시험할 수 있습니다.'],
 '상담사 응답 비교':['속도가 빠른 엔진이 상담 내용도 우수한지 함께 확인합니다.','첫 인사를 제외한 응답 시간 중앙값과 각 엔진의 비용, 안내 항목 및 직접 입력한 평가를 비교하세요.'],
 '통화 비용과 월간 운영비':['실제 도입 규모에 맞춰 엔진별 예산을 가늠합니다.','월 통화 건수와 평균 통화 시간, 환율, 통신료와 고정비를 입력하세요. API 사용량 기반 추정치로 실제 청구액과 다를 수 있습니다.'],
 '협상 자동 훈련':['취약한 대응을 찾아 개선 지침이 실제로 도움이 되는지 검증합니다.','선택한 상황별로 첫 통화와 재시험을 진행합니다. 두 AI 모두 로컬에서 동작하며 외부 전화는 걸지 않습니다. 완료할 때까지 창을 열어 두세요.'],
 '고객 AI 협상 전략':['실제 민원에서 예상할 수 있는 요구 유형을 나눠 시험합니다.','원하는 전략을 선택하세요. 추가 훈련 옵션을 켜면 점수가 낮거나 검증에 실패한 상황을 우선 재시험합니다.'],
 '인터폰 녹음 기반 민원':['현장에서 자주 받은 질문을 상담 AI도 해결할 수 있는지 확인합니다.','녹음 분석에서 추출한 조건으로 질문을 새로 생성합니다. 원본 음성이나 고객 신원은 복제하지 않습니다. 선택을 확인한 뒤 자동 훈련을 시작하세요.'],
 '취약 질문과 대응':['평균 점수만으로는 어떤 답변을 고쳐야 할지 알기 어렵습니다.','기록을 펼쳐 고객 질문, 실제 답변, 보완 지침을 비교하세요. 전사와 평가 근거에서 상대가 들은 말과 감점 항목을 볼 수 있습니다.'],
 '학습한 상담 지침':['검증되지 않은 답변이 다른 상담에 영향을 주지 않도록 적용 범위를 제한합니다.','검사를 통과한 지침만 같은 정책 버전·민원 유형·처리 단계의 로컬 AI에 적용합니다. 지침 해제로 적용을 멈출 수 있습니다. 모델 가중치는 변경되지 않습니다.'],
 '인터폰 녹음 분석':['현장 소음 때문에 질문을 잘못 들었는지, 상담 안내가 빠졌는지 확인합니다.','녹음과 선택 사항인 같은 이름의 검수 TXT를 고르고 분석을 시작하세요. 혼합 녹음은 화자 추정이 틀릴 수 있어 구간마다 확인하세요.'],
 '화자 구분':['고객과 상담사를 바꾸어 인식하면 재현할 질문과 응답 시간이 달라집니다.','두 음성이 다른 채널이면 좌우를 지정하세요. 섞인 녹음은 먼저 말하는 사람을 고른 뒤 분석 결과에서 화자를 수정하세요.'],
 '발화 분리 기준':['말 사이 쉼을 어디까지 한 문장으로 볼지 결정합니다.','문장이 지나치게 나뉘면 긴 무음 기준을, 서로 다른 발화가 붙으면 짧은 기준을 선택하세요.'],
 '일괄 분석 결과':['여러 파일에서 반복되는 인식 오류를 찾습니다.','파일을 선택하면 아래에서 구간별로 확인할 수 있습니다. 정답이 있는 구간만 인식률을 계산합니다. 학습 체크를 끄면 검증용으로 남습니다.'],
 '녹음 민원 재현 훈련':['실제 고객이 겪은 문제를 상담 AI가 풀 수 있는지 반복해서 시험합니다.','고객 발화와 검수한 정답에서 민원 유형과 조건을 뽑습니다. 원본 구간과 금액을 확인하고 훈련 창을 여세요. 유형이 잡히지 않으면 화자나 정답을 수정하세요.'],
 '로컬 교정 사전':['반복해서 틀리는 주차 용어를 다음 인식에서 바로잡습니다.','서로 다른 두 녹음에서 동일한 교정이 확인되면 로컬 인식에 반영합니다. 상담 지침 학습과 별개입니다. 개인정보는 정답으로 입력하지 마세요.'],
 '정답 대본 비교':['실제 발화와 인식 결과 간 차이를 측정합니다.','구간별 정답을 입력하거나 녹음과 같은 이름의 TXT를 함께 업로드하세요. 줄 수와 구간 수가 같아야 합니다.'],
 '상담 흐름과 품질':['고객이 기다린 시간과 빠진 안내를 확인합니다.','고객 발화와 이어지는 상담 답변을 짝지어 시간과 표현을 확인합니다. 화자가 잘못 지정된 구간은 먼저 수정하세요.'],
 '구간별 검토':['말을 잘못 들은 곳이나 화자가 뒤바뀐 곳을 바로잡습니다.','원본을 듣고 화자와 정답을 수정하세요. 잡음은 제외할 수 있습니다. 수정 후 재현할 민원 목록도 바뀝니다.'],
 '실시간 AI 통화':['실제 대화처럼 말하는 도중에 끼어들 때 문맥이 유지되는지 시험합니다.','통화 시작 후 마이크를 켜고 질문하세요. 스피커 소리를 다시 인식하지 않도록 이어폰을 권장합니다.'],
 '내 목소리로 상담 테스트':['상담 AI가 내 질문을 어떻게 인식하고 답하는지 확인합니다.','프로젝트를 선택하고 통화 시작과 마이크 켜기를 차례로 누르세요. 상담 중 추가 질문도 가능합니다.'],
 '상담 방식':['예산과 개인정보 처리 범위에 맞는 엔진을 고를 수 있습니다.','내 목소리로 상담 테스트는 마이크를 사용하며 로컬에서 처리합니다. 자동 전환은 복잡한 요청에서, 하이브리드는 AI 판단에 OpenAI를 사용하므로 음성 전송과 비용이 발생할 수 있습니다.'],
 '실시간 통화 기록':['어느 단계에서 응답이 늦어졌는지 확인합니다.','발화별로 선택된 엔진, 응답 시간과 중단 여부를 확인하세요. 합성 대기 시간과 실제 청취 시점은 다를 수 있습니다.']
 }
 const style=document.createElement('style')
 style.textContent=`
 button.cg-why{display:inline-grid;place-items:center;vertical-align:middle;min-width:20px;width:20px;height:20px;min-height:0;padding:0;margin:0 0 2px 7px;font:700 13px/1 Arial;color:#315fa7;border:1px solid #afc5e5;background:#f2f7ff;border-radius:50%;cursor:pointer;box-shadow:none}
 button.cg-why:hover,button.cg-why:focus-visible{color:#fff;background:#2457bc;border-color:#2457bc}
 #cgHelp{background:#fff;color:#19324c;border:0;padding:24px;border-radius:18px;width:min(420px,90vw);max-height:88vh;box-shadow:0 20px 75px #10294d40;text-align:left;font-size:15px;line-height:1.65}
 #cgHelp::backdrop{background:#10274466}
 #cgHelp h2{font-size:21px;color:#172d50;margin:0 0 14px}
 #cgHelp h3{font-size:14px;color:#2157b1;margin:14px 0 2px}
 #cgHelp p{margin:0;color:#364f68;font-size:15px}
 #cgHelp button{display:block;margin:20px 0 0 auto;padding:8px 22px;color:white;background:#2054bb;border:0;border-radius:9px;font-size:14px;font-weight:650;cursor:pointer;width:auto}
 `
 document.head.append(style)
 const dlg=document.createElement('dialog')
 dlg.id='cgHelp';dlg.setAttribute('aria-labelledby','cgHelpName')
 dlg.innerHTML='<h2 id="cgHelpName"></h2><h3>왜 필요한가요?</h3><p></p><h3>어떻게 사용하나요?</h3><p></p><button type="button">닫기</button>'
 document.body.append(dlg)
 dlg.querySelector('button').onclick=()=>dlg.close()
 dlg.onclick=e=>{
  const r=dlg.getBoundingClientRect()
  if(e.target===dlg&&(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom))dlg.close()
 }
 const bind=(host,name)=>{
  if(!topics[name])return
  if(host.matches('h1,h2')&&!host.id)host.setAttribute('aria-label',name)
  const b=document.createElement('button')
  b.type='button';b.className='cg-why';b.textContent='?';b.title=name+' 도움말'
  b.setAttribute('aria-label',b.title);b.setAttribute('aria-haspopup','dialog')
  const currentName=()=>host.querySelector('#callTitle')?.textContent||name
  if(host.querySelector('#callTitle'))new MutationObserver(()=>{
   b.title=currentName()+' 도움말';b.setAttribute('aria-label',b.title)
  }).observe(host.querySelector('#callTitle'),{childList:true})
  b.onclick=e=>{
   const name=currentName()
   e.preventDefault();e.stopPropagation()
   dlg.querySelector('h2').textContent=name
   dlg.querySelectorAll('p').forEach((p,i)=>p.textContent=topics[name][i])
   dlg.showModal()
  }
  if(host.id==='ruleCount')host.after(b)
  else host.append(b)
 }
 document.querySelectorAll('main h1,main h2, #caseForm > .row > b').forEach(x=>bind(x,x.id==='ruleCount'?'로컬 교정 사전':x.textContent.trim()))
 document.querySelectorAll('main label').forEach(label=>{
  const text=label.firstChild
  if(text?.nodeType!==3)return
  const name=text.textContent.trim()
  if(!topics[name])return
  const control=label.control
  if(!control?.id)return
  const row=document.createElement('div')
  row.dataset.helpField=control.id
  row.hidden=label.hidden;label.hidden=false
  const style=getComputedStyle(label)
  row.style.cssText='font-size:'+style.fontSize+';color:'+style.color+';margin:'+style.margin
  label.before(row)
  const nested=label.contains(control)
  label.htmlFor=control.id
  label.style.cssText='display:inline;margin:0'
  row.append(label)
  bind(row,name)
  if(nested)row.append(control)
 })
})()
