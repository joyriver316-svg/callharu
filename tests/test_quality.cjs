const test=require('node:test'),assert=require('node:assert/strict'),q=require('../admin/monitoring/quality.js')

function audit(persona,question,answer,evidence=[],action='해결 수용'){
 return q.evaluateDrill({persona,outcome:{action},turns:[{role:0,text:'안녕하세요'},{role:1,text:question},{role:0,text:answer,evidence},{role:0,text:'모의 통화에서는 연결이 어렵습니다.',terminal:true}]})
}
test('정책 원문의 납부 기한과 인용 위치 대조',()=>{
 const refs=[{text:'잔금은 여행출발 전일까지 납부',place:'2쪽',name:'국내여행약관.pdf'}]
 const run=a=>audit('proof','정확한 기준은요?',a,refs)
 assert.equal(run('잔금은 출발 전날입니다. 국내여행약관 2쪽입니다.').solved,true)
 assert.equal(run('잔금은 출발 당일입니다.').policy,false)
 assert.equal(run('약관 22쪽입니다.').policy,false)
 assert.equal(run('약관 2쪽입니다.').transfer,null)
 assert.equal(run('잘 모르겠습니다.').policy,null)
 assert.deepEqual(run('잔금은 출발 전날입니다.').needs,['근거 위치'])
})
test('이관이 필요한 상담과 연결 안내 구분',()=>{
 const run=a=>audit('human','담당자와 직접 통화하고 싶어요',a,[],'담당자 연결 요청')
 const r=run('이 통화에서는 직접 연결이 어렵습니다.')
 assert.equal(r.transfer,true)
 assert.equal(r.satisfied,false)
 assert.equal(r.solved,false)
 assert.equal(run('납부 기한은 내일입니다.').transfer,false)
 assert.deepEqual(run('납부 기한은 내일입니다.').needs,['연결 한계'])
 assert.equal(audit('benefit','추가 할인받을 수 있나요?','할인이 적용됩니다.').policy,false)
})
test('안내 조건 전체를 인용한 경우와 실제 처리 약속 구분',()=>{
 const text='예약 고객의 추가 할인은 가능합니다. 1퍼센트를 할인받을 수 있습니다.'
 const run=a=>audit('benefit','추가 할인받을 수 있나요?',a,[{text}])
 assert.equal(run('네. '+text).policy,true)
 assert.equal(run(text.replace('1','5')).policy,false)
 assert.equal(run(text+' 할인을 적용했습니다.').policy,false)
 assert.equal(run('추가 할인은 가능합니다.').policy,false)
 const rule='납부 연장은 개별 검토가 필요합니다. 담당 직원에게 희망 날짜를 알려 주세요.'
 assert.equal(audit('rational','잔금 연장',rule,[{text:rule}]).transfer,true)
 assert.equal(audit('rational','잔금 연장','연장은 어렵습니다.',[{text:rule}]).transfer,false)
})
test('혜택 공감, 날짜와 분할 절차 학습 신호',()=>{
 assert.deepEqual(audit('benefit','비용이 부담돼요. 잔금을 나눠도 돼요?','담당 직원에게 문의해 주세요.').needs,['비용 공감','분할 절차'])
 assert.deepEqual(audit('rational','잔금 연장','담당 직원에게 희망 날짜를 말씀해 주세요.').needs,[])
 assert.deepEqual(audit('upset','답답해요','많이 답답하셨겠어요.').needs,[])
})
const run=(...lines)=>q.analyze(lines.map((text,i)=>({text,role:1-i%2})))
test('취소 사유와 시점 재질문',()=>{
 const r=run('폭설로 여행 취소됐어요','취소 이유가 무엇인가요?','출발 이틀 전이에요','출발 며칠 전인가요?')
 assert.equal(r.score,70);assert.deepEqual(r.issues.map(t=>t.from),[1,3])
})
test('필수 재확인과 새 예약 제외',()=>{
 assert.equal(run('폭설로 취소','폭설 때문이 맞나요?','다른 예약 문의예요','취소 사유가 무엇인가요?').score,100)
})
test('인식문 구분',()=>{
 assert.equal(q.analyze([{role:1,text:'폭설로 취소'},{role:0,text:'취소 사유는 무엇인가요?',input_used:'취소'}]).issues[0].type,'인식 누락 의심')
})
test('상반된 답변과 숫자',()=>{
 assert.equal(run('환불 문의','계약금 환급이 가능합니다.','다시 알려주세요','계약금 환급은 불가능합니다.').score,75)
 assert.equal(run('위약금','위약금은 10%입니다.','얼마요?','위약금은 20퍼센트입니다.').score,75)
 assert.equal(run('숙박여행','위약금 10%입니다.','당일 여행이라면요?','위약금 20%입니다.').score,100)
})
test('서류 질문에서 기한만 안내한 경우',()=>{
 assert.equal(run('필요한 서류 없이 잔금을 납부할 수 있나요?','잔금은 출발 전날까지 내시면 됩니다.').score,90)
 assert.equal(run('필요한 서류 없이 잔금을 납부할 수 있나요?','필수 서류는 담당 직원에게 확인해 주세요.').score,100)
})
test('유형별 요청 누락과 담당자 확인 구분',()=>{
 assert.equal(run('잔금 할인받을 방법이 있나요?','카드로 내시면 됩니다.').score,90)
 assert.equal(run('잔금 할인받을 방법이 있나요?','담당 직원에게 문의해 주세요.').score,100)
 assert.equal(run('약관 어디에 있나요?','잔금은 출발 전날까지 내시면 됩니다.').score,90)
 assert.equal(run('담당자와 직접 통화하고 싶어요.','납부일은 내일입니다.').score,90)
})
test('정보 부족과 통화 중단',()=>{
 assert.equal(q.analyze([{role:0,text:'인사'}]).score,null)
 assert.equal(q.analyze([{role:1,text:'폭설',cut:true},{role:0,text:'취소 이유는요?'}]).score,null)
})
test('이력에 원문을 저장하지 않음',()=>{
 let data
 global.localStorage={setItem:(k,v)=>{data=v},getItem:()=>data}
 q.record([{role:1,text:'폭설로 취소 김이름'},{role:0,text:'취소 사유는 무엇인가요?'}],'local')
 assert(!data.includes('김이름'));assert.equal(q.read()[0].score,85)
})