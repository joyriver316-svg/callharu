// Loaded only by labs/mockup/server.py --preview. Both apps retain their own navigation.
'use strict'
window.haruPreview = (() => {
  const prefix = 'callharu.journey.'
  const stage = document.documentElement.dataset.stage
  window.addEventListener('pageshow', e => { if (e.persisted) location.reload() })
  function read(key, tab = false) {
    try { return JSON.parse((tab ? sessionStorage : localStorage).getItem(prefix + key)) }
    catch { return null }
  }
  function write(key, value, tab = false) {
    try { (tab ? sessionStorage : localStorage).setItem(prefix + key, JSON.stringify(value)) }
    catch { return false }
    return true
  }
  if (location.pathname === '/first') {
    fetch('/api/member', {method:'POST', headers:{'Content-Type':'application/json','X-Callharu':'1'},
      body:JSON.stringify({action:'reset'})}).then(res => {
        if (!res.ok) throw Error()
        write('start', null)
        write('last', null)
        write('ownerPage', null, true)
        write('connected', null, true)
        write('talk', null, true)
        location.replace('/talk/')
      }).catch(() => { document.body.textContent = '체험을 초기화하지 못했습니다. 새로고침해 주세요.' })
    return
  }
  if (location.pathname === '/') {
    const start = read('start')
    const owner = start === 'owner' || (start !== 'talk' && read('last') === 'owner')
    location.replace(owner && stage === 'owner' ? '/app' : '/talk/')
    return
  }

  // Preserve the customer's working context only in this tab. Do not persist dialog or chat text.
  function restoreTalk() {
    const saved = read('talk', true)
    if (!saved) return
    if (['home','mine','log','map'].includes(saved.page))
      state.page = saved.page === 'map' && !qMobile.matches ? 'home' : saved.page
    if (['upcoming','done','cancelled'].includes(saved.tab)) state.tab = saved.tab
    if (saved.area === 1) state.area = 1
    if (categories.includes(saved.cat)) state.cat = saved.cat
    if (typeof saved.query === 'string') state.query = saved.query
    for (const key of ['onlyAI','onlyOpen','sort']) state[key] = Boolean(saved[key])
    if (saved.view && ['x','y','z'].every(k => Number.isFinite(saved.view[k]))) view = saved.view
    for (const [i,b] of bookings.entries()) {
      const item = saved.requests?.[i]
      if (item && ['change','cancel'].includes(item.request)) {
        b.request = item.request
        if (['14:00','16:30','19:00'].includes(item.newTime)) b.newTime = item.newTime
      }
    }
    if (Array.isArray(saved.activity)) {
      for (const row of saved.activity) {
        if (Number.isInteger(row?.shop) && shops[row.shop] && Object.hasOwn(copy,row.mode) &&
            ['done','queued','cancelled'].includes(row.status) && typeof row.time === 'string' &&
            /^[\p{L}\p{M}\p{N}:\.\s]+$/u.test(row.time))
          activity.push(row)
      }
    }
  }
  function talkHeader() {
    const button = document.createElement('button')
    button.type = 'button'
    button.className = 'roleSwitch'
    button.lang = 'ko'
    button.textContent = {new:'사장님', returning:'점주 로그인', pending:'매장 연결', owner:'매장 관리'}[stage]
    if (stage === 'new') {
      button.classList.add('ownerEntry')
      button.setAttribute('aria-haspopup','dialog')
    }
    button.onclick = () => {
      if (sheet.open || session) return
      const requests = bookings.map(({request,newTime}) => ({request,newTime}))
      write('talk', {...state, view, requests, activity}, true)
      if (stage === 'new') {
        popup('콜하루 사장님', `<div class="ownerChoices" lang="ko">
          <a href="/business"><span>가입 전 체험하기<small>우리 업종에 맞는 AI 전화 상담 듣기</small></span>›</a>
          <a href="/login"><span>사장님 로그인<small>내 매장을 연결하거나 관리하기</small></span>›</a>
        </div>`)
        return
      }
      if (stage !== 'owner') return location.assign(stage === 'pending' ? '/connect' : '/login')
      write('last', 'owner')
      const hash = read('ownerPage', true)
      location.assign('/app' + (/^#[a-z-]+$/.test(hash) ? hash : ''))
    }
    header.querySelector('.tools').append(button)
  }

  function leave(action) {
    if (!guardSettings(action)) action()
  }
  function ownerHeader() {
    const brand = document.querySelector('header .brand')
    if (!brand.querySelector('.ownerLabel'))
      brand.insertAdjacentHTML('beforeend','<b class="ownerLabel">사장님</b>')
    brand.href = '/app'
    brand.onclick = e => {
      if (e.ctrlKey || e.metaKey) return
      e.preventDefault()
      business('내 홈')
    }
    const account = $('ownerAccount')
    account.title = account.textContent
    if (read('connected', true)) {
      write('connected', null, true)
      toast(account.textContent + ' 매장을 연결했습니다.')
    }
    account.setAttribute('aria-haspopup','dialog')
    account.onclick = () => accountMenu().catch(e => toast(e.message))
    const button = $('logout')
    button.id = 'toCustomer'
    button.className = 'roleSwitch'
    button.textContent = '고객으로 이용'
    button.onclick = () => leave(() => {
      write('ownerPage', location.hash, true)
      write('last', 'talk')
      location.assign('/talk/')
    })
  }
  async function accountMenu() {
    const {current, shops} = await api('member', {action:'shops'})
    const start = read('start') || 'last'
    const modes = [['last','마지막으로 선택한 화면'],['talk','고객 화면 · TALK'],['owner','매장 관리']]
    show('매장 및 계정', `<div class="previewMenu">
      <h3>내 매장</h3>
      ${shops.map((s,i) => `<button data-shop-index="${i}" aria-pressed="${s.id === current}">
        <span>${esc(s.shop)}</span><small>${esc(s.sector)}</small>${s.id === current ? '✓' : '›'}</button>`).join('')}
      ${shops.length < 2 ? '<button id="linkAnother">＋ 다른 매장 연결</button>' : ''}
      <fieldset><legend>이 브라우저의 시작 화면</legend>
        ${modes.map(([key,label]) => `<label><input type="radio" name="start" value="${key}" ${key === start ? 'checked' : ''}>${label}</label>`).join('')}
      </fieldset>
      <div class="previewActions"><button id="demoSettings">계정 설정</button>
      <button id="demoExit">로그아웃</button></div>
      <button id="startOver">목업 처음부터 체험</button>
    </div>`)
    const menu = modal.querySelector('.previewMenu')
    if ($('linkAnother')) $('linkAnother').onclick = () => { modal.close(); leave(() => location.assign('/connect')) }
    $('startOver').onclick = () => { modal.close(); leave(() => location.assign('/first')) }
    menu.onchange = e => {
      if (!write('start', e.target.value)) toast('이 브라우저에서 설정을 저장할 수 없습니다.')
    }
    menu.querySelectorAll('[data-shop-index]').forEach(button => {
      button.onclick = () => {
        modal.close()
        const shop = shops[button.dataset.shopIndex].id
        if (shop === current) return
        leave(async () => {
          try {
            await api('member', {action:'switch', shop})
            notifyOwnerSessionChange()
            location.replace('/app')
          } catch (e) { toast(e.message) }
        })
      }
    })
    $('demoSettings').onclick = () => { modal.close(); business('계정과 알림') }
    $('demoExit').onclick = () => {
      modal.close()
      leave(async () => {
        try {
          await api('logout', {})
          notifyOwnerSessionChange()
          write('last', 'talk')
          write('ownerPage', '', true)
          write('talk', null, true)
          location.replace('/talk/')
        } catch (e) { toast(e.message) }
      })
    }
  }

  async function today(body, profile) {
    body.innerHTML = '<p role="status">오늘의 매장 현황을 불러오고 있습니다.</p>'
    const date = new Date()
    const day = date.toLocaleDateString('sv-SE',{timeZone:'Asia/Seoul'})
    const label = date.toLocaleDateString('ko-KR',{timeZone:'Asia/Seoul',month:'long',day:'numeric',weekday:'short'})
    try {
      const [schedule, requests, service] = await Promise.all([
        api('store-booking/day?date=' + day), api('store-booking/pending'), api('service')
      ])
      if (!body.isConnected) return
      const rows = schedule.bookings.filter(b => !['cancelled','declined'].includes(b.status))
      const statuses = {confirmed:'예약 확정', requested:'승인 대기', completed:'방문 완료', no_show:'미방문'}
      const time = stamp => new Date(stamp*1000).toLocaleTimeString('ko-KR',{timeZone:'Asia/Seoul',hour:'2-digit',minute:'2-digit',hourCycle:'h23'})
      body.innerHTML = `<section class="previewToday">
        <div class="dayTitle"><div><small>${label} · 목업</small><h1>${esc(profile.shop)}</h1></div>
          <button data-view="기본정보">매장 정보</button></div>
        <div class="dayLinks">
          <button data-view="매장 예약"><span>승인할 예약</span><strong>${requests.pending.length}건</strong></button>
          <button data-view="고객 문의함"><span>고객 요청</span><strong>${service.pending.length}건</strong></button>
          <button data-view="운영 대시보드"><span>전화 현황</span><strong>리포트 ›</strong></button>
        </div>
        <div class="daySchedule"><div class="dayTitle"><h2>오늘 예약 ${rows.length}건</h2>
          <button data-view="매장 예약">예약 관리 ›</button></div>
          ${rows.map(b => `<div class="dayRow"><time>${time(b.startAt)}</time>
          <div><b>${esc(b.customerName)}</b><small>${esc(b.snapshot.name)} · ${esc(b.snapshot.staffName)}</small></div>
          <span>${statuses[b.status] || '확인 필요'}</span></div>`).join('') || '<p>오늘 예약이 없습니다.</p>'}
        </div>
        <small>예시 데이터로 체험 중입니다. 실제 예약이나 전화는 발생하지 않습니다.</small>
      </section>`
    } catch (e) {
      body.innerHTML = '<p role="alert">오늘 현황을 불러오지 못했습니다.</p><button data-view="내 홈">다시 시도</button>'
    }
  }
  return {restoreTalk, talkHeader, ownerHeader, today}
})()
