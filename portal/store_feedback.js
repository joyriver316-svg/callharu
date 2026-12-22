const form=document.querySelector('form')
const result=document.querySelector('[role=status]')
const token=location.hash.slice(1)
history.replaceState(null,'',location.pathname)
const demo=token==='demo'&&['127.0.0.1','localhost'].includes(location.hostname)
if(demo){
 document.querySelector('header').textContent='설문 체험 · 응답은 저장되지 않습니다'
 form.querySelector('small').textContent='테스트 화면입니다. 실제 고객 정보를 입력하지 마세요.'
 form.querySelector('[type=button]').hidden=true
 form.querySelector('[type=submit]').textContent='체험 완료'
}else if(!/^[a-zA-Z0-9_-]{43}$/.test(token)){
 form.hidden=true
 result.textContent='문자에 포함된 설문 링크를 다시 열어 주세요.'
}
async function submitSurvey(revoke){
 if(demo){
  form.hidden=true
  result.textContent='설문 체험이 끝났습니다. 응답은 저장되지 않았습니다.'
  return
 }
 const buttons=form.querySelectorAll('button')
 if(buttons[0].disabled)return
 buttons.forEach(b=>b.disabled=true)
 result.textContent='처리 중입니다.'
 const data=revoke?{token,revoke}:{token,score:Number(form.elements.score.value),comment:form.querySelector('textarea').value}
 try{
  const response=await fetch('/api/store-feedback',{method:'POST',credentials:'omit',
   headers:{'Content-Type':'application/json','X-Answerly':'1'},body:JSON.stringify(data)})
  if(response.status===410){
   form.hidden=true
   result.textContent='이미 응답했거나 사용할 수 없는 설문입니다.'
   return
  }
  if(!response.ok)throw new Error()
  form.hidden=true
  result.textContent=revoke?'설문 참여 동의를 철회했습니다.':'소중한 의견 감사합니다.'
 }catch{
  result.textContent='처리하지 못했습니다. 잠시 후 다시 시도해 주세요.'
 }finally{buttons.forEach(b=>b.disabled=false)}
}
form.onsubmit=e=>{e.preventDefault();submitSurvey(false)}
form.querySelector('[type=button]').onclick=()=>{
 if(confirm('이번 방문의 설문 참여 동의를 철회할까요?'))submitSurvey(true)
}
