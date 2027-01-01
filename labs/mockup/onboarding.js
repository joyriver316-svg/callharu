'use strict'
const $ = id => document.getElementById(id)
const stage = document.documentElement.dataset.stage
const path = location.pathname
const panel = $('panel')
const back = stage === 'owner' ? '/app' : '/talk/'
window.addEventListener('pageshow', e => { if (e.persisted) location.reload() })

async function request(action, fields = {}) {
  const response = await fetch('/api/member', {
    method:'POST', headers:{'Content-Type':'application/json','X-Callharu':'1'},
    body:JSON.stringify({action,...fields})
  })
  const data = await response.json()
  if (!response.ok) throw Error(data.detail || '다시 시도해 주세요.')
  return data
}

function finish(connected) {
  try {
    localStorage.setItem('callharu.journey.last', JSON.stringify('owner'))
    sessionStorage.removeItem('callharu.journey.ownerPage')
    if (connected) sessionStorage.setItem('callharu.journey.connected','true')
  } catch {}
  location.replace('/app' + location.hash)
}

async function demo() {
  $('intro').hidden = false
  document.title = '가입 전 상담 체험 · 콜하루 사장님'
  const industry = $('industry'), question = $('question'), audio = $('sample')
  const examples = (await (await fetch('/api/haru-options')).json()).examples
  for (const name of Object.keys(examples)) industry.add(new Option(name,name))
  function selectQuestion() {
    audio.pause()
    $('reply').hidden = true
    $('listen').hidden = false
    $('listen').disabled = false
    const [, , answer, clip] = examples[industry.value][1][question.selectedIndex]
    $('answer').textContent = answer
    audio.src = clip
  }
  function selectSector() {
    question.replaceChildren()
    for (const [,text] of examples[industry.value][1]) question.add(new Option(text))
    selectQuestion()
  }
  industry.onchange = selectSector
  question.onchange = selectQuestion
  selectSector()
  $('listen').onclick = async () => {
    $('listen').hidden = true
    $('reply').hidden = false
    try { await audio.play() }
    catch (error) {
      if (error.name !== 'AbortError') $('sampleHint').textContent = '음성을 재생할 수 없어요. 위 답변을 글로 확인해 주세요.'
    }
  }
}

function render(step, title, hint, html) {
  document.title = title + ' · 콜하루 사장님'
  panel.innerHTML = `<div class="eyebrow">${step}</div><h1>${title}</h1>
    <p class="hint">${hint}</p>${html}<div id="error" role="alert"></div>`
}

// Demonstration codes are shown in the browser. No real number or password is collected.
function verify({number, action, submit, shop, code, channel}) {
  const form = $('verify')
  form.innerHTML = `<label>${shop ? '매장 대표번호' : '예시 휴대폰 번호'}</label>
    <div class="phone">${number}<button type="button" id="send">${channel}</button></div>
    <div class="codeBox" hidden>
      <button type="button" id="fill">예시 인증번호 <b>${code}</b> 입력하기</button>
      <label>인증번호<input id="code" inputmode="numeric" autocomplete="off" required
        maxlength="${code.length}" placeholder="인증번호 ${code.length}자리"></label>
    </div>
    <button class="primary wide" type="submit" disabled>${submit}</button>`
  const input = $('code'), go = form.querySelector('[type=submit]')
  const check = () => { go.disabled = input.value.length !== code.length; $('error').textContent = '' }
  $('send').onclick = () => {
    form.querySelector('.codeBox').hidden = false
    $('send').textContent = '다시 받기'
    input.value = ''
    check()
    $('fill').focus()
  }
  input.oninput = check
  $('fill').onclick = () => { input.value = code; check(); go.focus() }
  form.onsubmit = async event => {
    event.preventDefault()
    if (go.disabled) return
    go.disabled = true
    try {
      const result = await request(action, {shop, code:input.value})
      if (result.stage === 'owner') finish(action === 'connect')
      else location.replace('/connect' + location.hash)
    } catch (error) {
      $('error').textContent = error.message
      go.disabled = false
    }
  }
}

function login() {
  const join = path === '/join'
  const title = join ? '사장님 회원가입' : '사장님 로그인'
  const caption = stage === 'returning' ? '가입한 계정으로 계속하기' : '01　계정 확인'
  render(caption, title, '예시 계정으로 체험합니다. 실제 문자 발송이나 회원가입은 없어요.',
    `<form id="verify"></form>${stage === 'new' ? (join ?
      '<a class="alternate" href="/login">이미 가입하셨나요? 로그인</a>' :
      '<a class="alternate" href="/business">처음이신가요? 가입 전 상담 체험</a>') : ''}`)
  verify({number:'010-0000-0000',action:join?'join':'login',submit:join?'가입하고 매장 찾기':'로그인',code:'123456',channel:'인증번호 받기'})
}

function confirmShop(shop) {
  render('03　관리 권한 확인','내 매장이 맞나요?', '매장 대표번호로 받은 인증번호를 확인하는 단계입니다. 실제 전화는 걸리지 않아요.',
    `<div class="selectedShop"><strong></strong><small></small></div>
     <form id="verify"></form><button class="alternate" id="again">다른 매장 찾기</button>`)
  panel.querySelector('.selectedShop strong').textContent = shop.shop
  panel.querySelector('.selectedShop small').textContent = shop.address
  $('again').onclick = () => findShop().catch(failed)
  verify({number:shop.sector === '음식점' ? '02-0000-0002' : '02-0000-0001', action:'connect',
    submit:'인증하고 매장 연결',code:'4821',shop:shop.id,channel:'인증 전화 체험'})
}

async function findShop() {
  const {shops} = await request('search')
  render(stage === 'owner' ? '추가 매장 연결' : '02　매장 찾기', '내 매장을 선택하세요',
    '매장명이나 주소로 검색할 수 있어요. 목업에서는 아래 두 매장만 제공해요.',
    `<input type="search" id="find" placeholder="매장명 또는 주소" aria-label="매장명 또는 주소">
     <div id="results"></div><a class="alternate" href="${back}">${stage === 'owner' ? '매장 관리로 돌아가기' : '나중에 연결하기'}</a>`)
  function filter() {
    const normalize = text => text.replace(/\s/g,'').toLowerCase()
    const list = $('results')
    list.replaceChildren()
    for (const shop of shops) {
      if (!normalize(shop.shop + shop.address).includes(normalize($('find').value))) continue
      const row = document.createElement('button')
      row.innerHTML = '<span><strong></strong><small></small></span><b></b>'
      row.querySelector('strong').textContent = shop.shop
      row.querySelector('small').textContent = shop.sector + ' · ' + shop.address
      row.querySelector('b').textContent = shop.linked ? '연결됨' : '선택 ›'
      row.disabled = shop.linked
      row.onclick = () => confirmShop(shop)
      list.append(row)
    }
    if (!list.childElementCount) list.textContent = '일치하는 매장이 없어요. 하루헤어 또는 소담을 검색해 보세요.'
  }
  $('find').oninput = filter
  filter()
}

function failed(error) {
  if (path === '/business') $('sampleHint').textContent = '예시를 불러올 수 없어요. 새로고침해 주세요.'
  else panel.textContent = error.message
}

if (path === '/business') demo().catch(failed)
else {
  $('steps').hidden = false
  if (path === '/connect') findShop().catch(failed)
  else login()
}
