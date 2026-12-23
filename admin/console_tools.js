// Keep the native controls and scripts inside the Answerly navigation.
;(() => {
 const style=document.createElement('style')
 style.textContent=`
 @font-face{font-family:Answerly;src:url(/PretendardVariable.woff2)}
 html body{margin:0;padding:0;background:#f6f8fd;color:#142847;font:14px/1.48 Answerly,"Malgun Gothic",sans-serif}
 body main{margin:0 auto;padding:10px;width:100%;max-width:100%;box-sizing:border-box}
 body h1{font-size:20px;margin:0 0 6px;letter-spacing:-.04em}
 body h2{font-size:16px;margin:0 0 6px}
 body section,body .card,body .panel{border-radius:12px;border-color:#dae5f6;padding:12px;box-shadow:none}
 body button,body input,body select,body textarea{font-family:inherit;font-size:13px;border-radius:8px}
 body button{padding:6px 10px}
 body th,body td{padding:7px 9px}
 body .grid,body .row{gap:8px}
 .lab-return{display:block;background:white;color:#2453cf;padding:10px 16px;text-decoration:none;font-weight:700}
 `
 if(window!==parent){
  style.textContent+='main>header h1#title,main>header>h1:only-of-type{display:none}'
  if(location.pathname==='/admin/engines'&&location.hash==='#budget'){
   style.textContent+='main:has(>#budget)>:not(#budget){display:none!important}'
  }
 }
 document.head.append(style)
 document.addEventListener('DOMContentLoaded',()=>{
  if(!['/operations','/calls','/pending','/monitor'].includes(location.pathname))return
  const message=document.getElementById(location.pathname==='/monitor'?'status':'msg')
  if(!message)return
  const notice=()=>{
   if(!message.textContent.includes('프로젝트')||!message.textContent.includes('권한'))return
   const login=document.getElementById('login')
   if(login)login.hidden=true
   message.style.color='#435675'
   message.textContent='관제할 수 있는 개발 프로젝트가 없습니다. '
   const link=document.createElement('a')
   link.textContent='상담 AI 관리에서 프로젝트 등록·권한 확인 →'
   link.href='/admin#ai/policy';link.target='_top'
   message.append(link)
   observer.disconnect()
  }
  const observer=new MutationObserver(notice)
  observer.observe(message,{subtree:true,childList:true})
  notice()
 })

 if(!document.getElementById('api')){
  const status=document.createElement('span')
  status.id='api';status.hidden=true;document.body.append(status)
 }
 if(window===parent){
  const home=document.createElement('a')
  home.href='/admin';home.className='lab-return';home.textContent='← Answerly 통합 관리 · 개발 DB'
  document.body.prepend(home)
 }
 document.addEventListener('click',ev=>{
  const a=ev.target.closest('a[href]')
  if(a&&a.origin===location.origin&&a.pathname==='/')a.pathname='/admin/engines'
  if(!a||a.origin!==location.origin||a.pathname!=='/admin')return
  if(a.hash==='#ai/policy')return
  a.pathname='/admin/policies'
 },true)
})()
