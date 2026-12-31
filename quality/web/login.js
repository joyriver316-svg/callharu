'use strict'
{
 const form=document.querySelector('form')
 const button=form.querySelector('button')
 const error=form.querySelector('[role=alert]')
 const password=form.querySelector('#password')
 button.disabled=false
 form.onsubmit=async event=>{
  event.preventDefault()
  if(button.disabled)return
  error.textContent=''
  button.disabled=true
  button.textContent='로그인 중…'
  try{
   const response=await fetch('/quality/login',{
    method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({target:'dev',login:form.querySelector('#login').value.trim(),password:password.value})
   })
   if(response.ok){location.reload();return}
   const detail=(await response.json().catch(()=>({}))).detail
   error.textContent=response.status===429?'잠시 후 다시 로그인해 주세요.':
    typeof detail==='string'?detail:'로그인 정보를 확인해 주세요.'
  }catch{
   error.textContent='개발 서버에 연결할 수 없습니다. 잠시 후 다시 시도하세요.'
  }finally{
   password.value=''
   button.textContent='로그인'
   button.disabled=false
  }
 }
}
