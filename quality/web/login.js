'use strict'
{
 const form=document.querySelector('form')
 const button=form.querySelector('button')
 const error=form.querySelector('[role=alert]')
 const password=form.querySelector('#password')
 button.disabled=false
 // Opened from the management pages: the address carries a one-time pass instead of a password.
 const pass=location.hash.startsWith('#enter=')?location.hash.slice(7):''
 if(pass){
  history.replaceState(null,'',location.pathname)
  button.disabled=true
  button.textContent='관리자 화면에서 들어오는 중…'
  fetch('/quality/enter',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({ticket:pass})})
   .then(async response=>{
    if(response.ok){location.reload();return}
    const detail=(await response.json().catch(()=>({}))).detail
    error.textContent=typeof detail==='string'?detail:'관리자 화면에서 다시 열어 주세요.'
   })
   .catch(()=>{error.textContent='개발 서버에 연결할 수 없습니다. 잠시 후 다시 시도하세요.'})
   .finally(()=>{button.textContent='로그인';button.disabled=false})
 }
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
