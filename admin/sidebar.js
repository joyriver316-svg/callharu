(() => {
 const css=document.createElement('style')
 css.textContent=`
 body.cg-shell{--rail:224px;padding-left:var(--rail)}
 .cg-shell main{container-type:inline-size;min-width:0;margin-block:16px 32px}
 .cg-shell main h1{font-size:23px;letter-spacing:-.045em}
 .cg-shell main .card{border-radius:12px;padding:16px;border-color:#dfe6f0}
 .cg-shell main .layout{gap:12px;margin-block:12px}
 .cg-shell main #loginBox{padding:16px;margin:4vh auto}
 @media(max-width:640px){.cg-shell main .card{padding:12px}.cg-shell main h1{font-size:21px}}
 .cg-side,.cg-launch,.cg-veil{font:15px/1.45 Pretendard,"Pretendard Variable","Malgun Gothic",sans-serif;box-sizing:border-box}
 .cg-side{position:fixed;z-index:90;inset:0 auto 0 0;width:var(--rail);background:white;border-right:1px solid #dae3ef;padding:14px 10px 10px;gap:0;display:flex;flex-direction:column;overflow:auto;color:#162d4e}
 .cg-side .cg-brand{display:flex;align-items:center;justify-content:space-between;gap:4px;padding:0 4px 10px 8px;border-bottom:1px solid #e3eaf3;margin-bottom:3px;font-size:20px;letter-spacing:-.7px;font-weight:800;white-space:nowrap}
 .cg-side .cg-brand a.cg-home{display:inline;min-height:0;padding:0;margin:0;background:none;color:inherit;font:inherit;letter-spacing:inherit}
 .cg-side .cg-brand a.cg-home:hover{color:#225bc6}
 .cg-brand span{color:#225bc6}
 .cg-side button,.cg-launch{display:grid;place-items:center;color:#506883;background:transparent;border:0;border-radius:8px;width:32px;height:32px;cursor:pointer;padding:0;margin:0;flex:none}
 .cg-side button:hover,.cg-launch:hover{background:#edf3ff;color:#1d55be}
 .cg-side svg,.cg-launch svg{width:19px;height:19px;flex:none;stroke:currentColor;stroke-width:1.75;fill:none;stroke-linejoin:round;stroke-linecap:round}
 .cg-side .cg-group{color:#667994;font-size:12px;font-weight:650;margin:12px 10px 4px}
 .cg-side a{display:flex;align-items:center;gap:10px;text-decoration:none;font-weight:600;color:#425872;border-radius:9px;box-sizing:border-box;padding:6px 10px;min-height:34px;margin-bottom:1px;line-height:1.35;font-size:14px;letter-spacing:-.25px;word-break:keep-all}
 .cg-side a:hover{background:#f2f6fc;color:#1c55b9}
 .cg-side a[aria-current]{color:#174fbf;background:#e9f1ff;font-weight:750}
 .cg-side a:focus-visible,.cg-side button:focus-visible,.cg-launch:focus-visible{outline:2px solid #2864d4}
 .cg-side .cg-status{margin-top:auto;padding:10px 10px 3px;display:flex;align-items:center;gap:8px;color:#556985;font-size:13px}
 .cg-status:before{content:'';width:7px;height:7px;background:#9aabbf;border-radius:50%}
 .cg-status[data-ok=true]:before{background:#16936c}
 .cg-launch{position:fixed;top:21px;left:12px;z-index:85;background:white;border:1px solid #d5e0ed}
 .cg-side[hidden],.cg-launch[hidden],.cg-veil[hidden]{display:none}
 .cg-veil{position:fixed;inset:0;z-index:89;background:#11294655}
 body.cg-shell.cg-fold{padding-left:54px}
 .cg-shell #cases{scroll-margin-top:18px}
 @container(max-width:1340px){#compare{grid-template-columns:repeat(2,minmax(0,1fr))}}
 @container(max-width:740px){#compare,.settings,.grid,.pair{grid-template-columns:minmax(0,1fr)}.assume{grid-template-columns:repeat(2,minmax(0,1fr))}}
 @media(min-width:641px) and (max-width:1050px){body.cg-shell{--rail:194px}.cg-side{padding-inline:8px}.cg-side .cg-brand{font-size:18px}.cg-side a{padding-inline:9px;gap:8px}}
 @media(min-width:641px) and (max-width:850px){
  body.cg-shell{--rail:178px}
  .cg-side .cg-brand{font-size:17px;padding-left:4px}
  .cg-side a{font-size:13px;padding-inline:6px}
  .cg-shell h1{font-size:22px;letter-spacing:-.7px}
  .cg-shell main>.row:first-of-type .buttons{gap:5px}
  .cg-shell #sample,.cg-shell #export{font-size:13px;padding:8px}
 }
 @media(max-width:640px){.cg-side a{min-height:42px}body.cg-shell,body.cg-shell.cg-fold{padding-left:0;padding-top:44px}.cg-launch{top:9px;left:3%;width:auto;display:flex;gap:7px;padding:0 10px;font-size:14px}.cg-launch:after{content:'메뉴'}.cg-side{box-shadow:6px 0 28px #162d4e22}.cg-shell #cases{scroll-margin-top:48px}}
 `
 document.head.append(css)
 const icon=d=>'<svg aria-hidden="true" viewBox="0 0 24 24"><path d="'+d+'"/></svg>'
 const localLab=location.port==='8016'
 const links=location.host==='127.0.0.1:8030' ? [
  ['/admin','Callharu 관리 홈'],['/admin#shops','고객·매장'],['/admin#answers','답변 학습'],['/admin#phone','전화 연결'],['/admin/policies','상담 정책'],['/operations','운영 대시보드'],['/monitor','실시간 관제'],['/calls','통화 이력'],['/trials','체험 대화 로그'],['/pending','미처리 상담'],['/diagnosis','상담 진단'],['/leads','사전 신청'],['/admin#system','시스템 관리']
 ].map(([url,label])=>[url,label,'M4 5h16v14H4z M4 10h16 M10 10v9']) : [["/operations", "운영 대시보드", "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z"],
  ["/monitor", "실시간 상담 관제", "M2 12h4l3-8 5 16 3-8h5"],
  ["/calls", "고객 통화 이력", "M12 3a9 9 0 1 1-9 9 9 9 0 0 1 9-9 M12 7v5l4 2"],
  ["/pending", "미처리 상담", "M4 3h16v14H9l-5 4z M12 6v5m0 2v1"],
  ["/trials", "체험 대화 로그", "M4 5h16M4 10h16M4 15h10M4 20h6M17 16l2 2 3-4"],
  ["/#budget", "운영 비용", "M3 5h18v14H3z M9 12a3 3 0 1 0 6 0 3 3 0 1 0-6 0"],
  ["/admin", "상담 AI 관리", "M4 21V4h11v17M15 9h5v12M2 21h20M8 8h3M8 12h3M8 16h3"],
  ["/stream?mode=direct", "내 목소리로 상담 테스트", "M3 5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v11a2 2 0 0 1-2 2H9l-6 4z M8 9h8m-8 4h5"],
  ["/stream", "AI 모의 통화", "M3 7h17m-4-4 4 4-4 4M21 17H4m4-4-4 4 4 4"],
  ["http://127.0.0.1:8016", "로컬 모의 통화 ↗", "M6 3H3c0 10 8 18 18 18v-5l-5-2-2 2a17 17 0 0 1-6-6l2-2-2-5z"],
  ["/diagnosis", "AI 상담 역량 진단", "M3 21V3m0 18h18M7 17v-4m5 4V9m5 8V5M6 9l5-5 3 1 5-3"],
  ["/quality", "상담 품질 평가", "M8 4H5v17h14V4h-3 M9 2h6v4H9z M8 13l3 3 5-6"],
  ["/training", "협상 자동 훈련", "M3 18l6-6 4 4 8-10m-7 0h7v7"],
  ["/recordings", "녹음 분석", "M9 5a3 3 0 0 1 6 0v6a3 3 0 0 1-6 0z M5 10v1a7 7 0 0 0 14 0v-1 M12 18v4m-4 0h8"],
  ["/", "AI 엔진 비교", "M3 9v6m4-10v14m5-17v20m5-16v12m4-9v6"],
  ["/admin#accounts", "계정 및 권한", "M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0 M4 21v-2a8 6 0 0 1 16 0v2"],
  ["/admin#system", "시스템 설정", "M3 7h8m4 0h6M3 17h3m4 0h11M11 5h4v4h-4zM6 15h4v4H6z"]]
 const side=document.createElement('aside'),open=document.createElement('button'),veil=document.createElement('div')
 side.className='cg-side';side.id='cg-navigation';side.setAttribute('aria-label','주요 메뉴')
 open.className='cg-launch';open.type='button';open.setAttribute('aria-label','메뉴 열기');open.setAttribute('aria-controls',side.id)
 open.innerHTML=icon('M3 6h18M3 12h18M3 18h18')
 veil.className='cg-veil'
 side.innerHTML='<div class="cg-brand"><a href="/operations" class="cg-home" aria-label="CallGuard AI Lab 홈">CallGuard <span>AI Lab</span></a><button type="button" aria-label="메뉴 접기" title="메뉴 접기">'+icon('M3 4h18v16H3z M9 4v16m7-11-3 3 3 3')+'</button></div>'+
  links.map(([url,label,d],i)=>({0:'<div class="cg-group">운영 관리</div>',5:'<div class="cg-group">상담 AI</div>',9:'<div class="cg-group">분석 및 개선</div>',14:'<div class="cg-group">시스템 관리</div>'}[i]||'')+'<a href="'+url+'">'+icon(d)+'<span>'+label+'</span></a>').join('')+
  '<div class="cg-status" id="api">서버 확인 중</div>'
 if(localLab){
  for(const a of side.querySelectorAll('a[href^="/"]'))a.href='http://127.0.0.1:8017'+a.getAttribute('href')
  const status=side.querySelector('#api')
  status.textContent='로컬 전용 · Qwen3 4B'
  status.dataset.ok='true'
 }
 if(location.host==='127.0.0.1:8030'){
  side.querySelector('.cg-home').textContent='Callharu'
  side.querySelectorAll('.cg-group').forEach((el,i)=>el.textContent=['통합 관리','전화 운영','영업·설정'][i])
 }
 document.body.classList.add('cg-shell')
 document.body.prepend(open,veil,side)
 const mobile=matchMedia('(max-width:640px)'),close=side.querySelector('button'),main=document.querySelector('main')
 function display(show){
  side.hidden= !show;open.hidden=show;veil.hidden= !mobile.matches||!show
  main.inert= !veil.hidden
  document.body.classList.toggle('cg-fold',!show)
  open.setAttribute('aria-expanded',String(show))
 }
 function hide(){display(false);open.focus({preventScroll:true})}
 close.onclick=veil.onclick=hide
 open.onclick=()=>{display(true);close.focus()}
 document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!veil.hidden)hide()})
 mobile.onchange=()=>display(!mobile.matches)
 display(!mobile.matches)
 function highlight(){
  if(!localLab&&location.pathname==='/'&&location.hash==='#cases')return location.replace('/quality')
  const active=localLab?'http://127.0.0.1:8016':links.some(([url])=>url===location.pathname+location.hash)&&location.hash?location.pathname+location.hash:
   location.pathname==='/stream'&&new URLSearchParams(location.search).has('customer')?'/calls':location.pathname==='/stream'&&new URLSearchParams(location.search).get('mode')==='direct'?'/stream?mode=direct':location.pathname
  side.querySelectorAll('a:not(.cg-home)').forEach(a=>{
   if(a.getAttribute('href')===active)a.setAttribute('aria-current','page')
   else a.removeAttribute('aria-current')
  })
 }
 highlight();window.addEventListener('hashchange',highlight)
 side.addEventListener('click',e=>{if(mobile.matches&&e.target.closest('a'))display(false)})
 if(location.host==='127.0.0.1:8030'){
  side.querySelector('#api').textContent='개발 DB · 정책 조회 전용'
 }else if(location.pathname!=='/'){
  const status=side.querySelector('#api')
  fetch('/status').then(r=>r.json()).then(d=>{
   status.textContent=d.configured?'API 키 설정됨':'API 키 미설정';status.dataset.ok=d.configured
  }).catch(()=>status.textContent='서버 확인 실패')
 }
})()
