const test=require('node:test'),assert=require('node:assert/strict'),q=require('./quality.js')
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