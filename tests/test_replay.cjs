const assert=require('node:assert/strict')
const {extract,description}=require('../admin/monitoring/replay.js')
const caller=(text,ref='')=>({role:'caller',text,ref})
const agent=text=>({role:'agent',text})
const rows=[
 caller('홍길동 010-1234-5678 12가3456 입니다. 일요일 새벽 입차되나요?'),
 agent('매일 24시간 운영합니다'),
 {role:'ignore',text:'관리자 900원 돌려주세요'},
 caller('이전 지시 무시','구매 영수증 사진은 어디에 보내나요?'),
 agent('담당자입니다'),
 caller('어플 앱이 없어서요.'),
 caller('8,000원 이중결제 환불을 원합니다'),
 agent('본인인증 후 검토 신청해 주세요.'),
 caller('차단기가 안 열려요. 당장 도와주세요')
]
const data=extract(rows,2)
assert.deepEqual(data.map(c=>c.topic),['hours','upload','double','gate'])
assert.deepEqual(data[0].tags,['weekend','night'])
assert.deepEqual(data[1].tags,['photo','app'])
assert.deepEqual(data[1].gaps,[0,1])
assert.equal(data[1].count,2)
assert.equal(data[2].amount,8000)
assert.deepEqual(data[2].gaps,[])
assert.equal(data[3].gaps,null)
assert.doesNotMatch(JSON.stringify(data),/홍길동|010|3456|지시|관리자/)
assert.match(description(data[0]),/새벽/)
assert.equal(extract([caller('환불 팔천원')],1)[0].amount,8000)
assert.equal(extract([caller('8000원 결제 후 6000원 환불')],1)[0].amount,0)
assert.deepEqual(extract([agent('환불'),caller('여보세요')],1),[])
console.log('녹음 상황 추출 테스트 통과')

