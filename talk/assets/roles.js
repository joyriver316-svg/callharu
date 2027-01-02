'use strict'
// Only the shared Callharu website loads this file. The standalone TALK preview stays independent.
window.callharuRoles=(()=>{
 let role='',sequence=0
 const savedKey='callharu.caller.return'
 const labels={
  login:['로그인','Sign in','ログイン','登录','登入','Đăng nhập','เข้าสู่ระบบ'],
  account:['내 계정','Account','アカウント','我的账号','我的帳戶','Tài khoản','บัญชี'],
  owner:['사장님','For business','店舗の方','商家','商家','Chủ tiệm','เจ้าของร้าน'],
  manage:['매장 관리','Manage shop','店舗管理','管理店铺','管理店鋪','Quản lý','จัดการร้าน'],
  link:['매장 연결','Link shop','店舗を連携','关联店铺','連結店鋪','Kết nối','เชื่อมร้าน'],
  logout:['로그아웃','Sign out','ログアウト','退出登录','登出','Đăng xuất','ออกจากระบบ']
 }
 const label=k=>labels[k][lang]||labels[k][1]
 function remember(){
  const {query,cat,onlyAI,onlyOpen,sort,area,page,tab}=state
  try{sessionStorage.setItem(savedKey,JSON.stringify({query,cat,onlyAI,onlyOpen,sort,area,page,tab,at:Date.now()}))}catch{}
 }
 function restore(){
  let s
  try{s=JSON.parse(sessionStorage.getItem(savedKey));sessionStorage.removeItem(savedKey)}catch{}
  if(!s||Date.now()-s.at>1800000)return
  if(typeof s.query==='string')state.query=s.query.slice(0,160)
  if(categories.includes(s.cat))state.cat=s.cat
  if(s.area===1)state.area=1
  for(const k of ['onlyAI','onlyOpen','sort'])state[k]=Boolean(s[k])
  if(['mine','log','map'].includes(s.page))state.page=s.page==='map'&&!qMobile.matches?'home':s.page
  if(['upcoming','done','cancelled'].includes(s.tab))state.tab=s.tab
 }
 function go(path){remember();location.assign(path)}
 function entry(){
  if(role==='owner'||role==='trial')return go('/app')
  if(role==='member')return go('/connect')
  popup('콜하루 사장님',`<div class="roleOptions">
   <a href="/business"><strong>가입 전 체험하기</strong><span>우리 업종의 AI 전화 상담을 직접 들어보세요.</span></a>
   <a href="/login"><strong>사장님 로그인</strong><span>가입한 계정으로 매장을 관리하세요.</span></a>
   <a href="/connect"><strong>매장 찾기·등록</strong><span>기존 매장을 연결하거나 새로 등록하세요.</span></a>
  </div>`)
  sheet.querySelectorAll('a').forEach(a=>a.addEventListener('click',remember))
 }
 async function logout(){
  const res=await fetch('/api/logout',{method:'POST',headers:{'X-Callharu':'1','Content-Type':'application/json'},body:'{}'}).catch(()=>null)
  if(!res?.ok)return note('로그아웃하지 못했습니다. 다시 시도해 주세요.')
  try{
   sessionStorage.removeItem(savedKey)
   sessionStorage.removeItem('callharu.talk.lastPhone')
   localStorage.setItem('callharu-owner-change','1');localStorage.removeItem('callharu-owner-change')
  }catch{}
  location.replace('/')
 }
 function account(){
  if(role==='guest')return go('/login?next=caller')
  popup(label('account'),`<div class="roleOptions">
    ${foreign()?'':`<p>${role==='trial'?'매장 체험 중':role==='owner'?'매장 관리 권한이 있는 계정입니다.':'콜하루에 로그인했습니다.'}</p>
    <button type="button" id="accountOwner">${label(role==='member'?'link':'manage')}</button>`}
    <button type="button" id="callerLogout">${label('logout')}</button>
   </div>`)
  if(!foreign())$('accountOwner').onclick=entry
  $('callerLogout').onclick=logout
 }
 function render(){
  const tools=header.querySelector('.tools')
  if(!tools||!role)return
  tools.querySelector('.roleTools')?.remove()
  const row=document.createElement('div')
  row.className='roleTools'
  const user=document.createElement('button'),owner=document.createElement('button')
  user.id='callerAccount';owner.id='ownerEntry'
  user.textContent=label(role==='guest'?'login':'account')
  owner.textContent=label(({guest:'owner',member:'link',owner:'manage',trial:'manage'})[role])
  if(role==='guest')owner.setAttribute('aria-haspopup','dialog')
  else user.setAttribute('aria-haspopup','dialog')
  user.onclick=account;owner.onclick=entry
  if(role!=='guest'||!window.guestBookings)row.append(user)
  if(!foreign())row.append(owner)
  tools.append(row)
 }
 async function refresh(){
  const key=++sequence
  let next='guest'
  try{
   const res=await fetch('/api/member',{method:'POST',headers:{'Content-Type':'application/json','X-Callharu':'1'},body:JSON.stringify({action:'access'})})
   if(res.ok)next=(await res.json()).role
  }catch{}
  if(key!==sequence)return
  if(role&&role!==next&&sheet.open&&!session)closePopup()
  role=next
  render()
 }
 window.addEventListener('pageshow',refresh)
 window.addEventListener('storage',e=>{if(e.key==='callharu-owner-change'&&e.newValue)refresh()})
 document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh()})
 return {restore,render}
})()
