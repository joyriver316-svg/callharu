(() => {
 'use strict'
 const el = name => document.getElementById('pm-' + name)
 const names = {ko:'한국어', en:'영어', ja:'일본어', 'zh-Hans':'중국어 간체', 'zh-Hant':'중국어 번체', vi:'베트남어', th:'태국어'}
 const tracks = {current:el('current'), draft:el('draft'), original:el('original-audio')}
 let scope = 'common', language = 'ko', rows = [], selected, busy = false, media
 const status = (text, error=false) => {
  el('status').textContent = text
  el('status').classList.toggle('pm-error', error)
 }
 const target = () => scope === 'common' ? '전체 매장' : el('stores').selectedOptions[0]?.textContent
 const saved = () => selected?.draft?.text ?? selected?.text ?? ''
 const dirty = () => !!selected && el('text').value !== saved()
 const leave = () => !dirty() || confirm('아직 생성하지 않은 문구가 있습니다. 변경 내용을 버릴까요?')
 const date = value => new Date(value).toLocaleString('ko-KR',{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'})
 function lock(on) {
  busy = on
  el('controls').disabled = el('reload').disabled = on
  el('controls').setAttribute('aria-busy', String(on))
 }
 async function api(action, extra={}, signal) {
  const body = {scope, language, action, ...extra}
  if (action !== 'list') Object.assign(body, {line:selected.line, version:selected.version})
  const response = await fetch('/quality/prompts', {
   method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body), signal
  })
  if (!response.ok) {
   const result = await response.json().catch(() => ({}))
   throw Error(typeof result.detail==='string' ? result.detail : '품질센터 연결과 로그인 상태를 확인하세요.')
  }
  return action === 'listen' ? response.blob() : response.json()
 }
 function stop() {
  clearTimeout(poll)
  media?.abort()
  for (const player of Object.values(tracks)) {
   player.pause()
   if (player.src) URL.revokeObjectURL(player.src)
   player.removeAttribute('src')
   player.load()
  }
 }
 async function loadAudio(track) {
  const signal = media.signal
  try {
   const audio = await api('listen', {track}, signal)
   if (!signal.aborted) tracks[track].src = URL.createObjectURL(audio)
  } catch (error) {
   if (!signal.aborted) status(error.message, true)
  }
 }
 for (const player of Object.values(tracks)) {
  player.onplay = () => Object.values(tracks).forEach(other => { if(other!==player) other.pause() })
 }
 el('base').ontoggle = () => {
  if (el('base').open && !tracks.original.src) loadAudio('original')
  if (!el('base').open) tracks.original.pause()
 }
 let poll, supportsBatch = false
 const stateText = {working:'생성 중', ready:'검토 대기', applied:'적용 완료', failed:'생성 실패', removed:'미적용'}
 function progress(row) {
  clearTimeout(poll)
  const job = row.batch
  el('progress').hidden = !job
  if (!job) return
  const values = Object.values(job.states)
  const count = state => values.filter(v=>v===state).length
  el('summary').textContent = '생성 '+(count('ready')+count('applied'))+' / 7 · 적용 '+count('applied')+' / 7'
  el('states').replaceChildren(...Object.entries(names).map(([code, name]) => {
   const button = document.createElement('button')
   button.textContent = name
   button.setAttribute('aria-pressed',String(code===language))
   const info = document.createElement('small')
   info.className = 'pm-'+job.states[code]
   info.textContent = stateText[job.states[code]]
   button.append(info)
   button.onclick = () => { if(code!==language) load(scope,code) }
   return button
  }))
  el('retry').hidden = job.running || !count('failed')
  el('next').textContent = job.running ? '언어별로 음원을 준비하고 있습니다. 다른 화면으로 이동해도 작업은 계속됩니다.' :
   count('failed') ? '일부 언어의 생성에 실패했습니다. 해당 언어의 기존 음원은 유지됩니다.' :
   count('applied')===7 ? '이 멘트는 7개 언어 모두 개발 전화에 적용되었습니다.' :
   '언어를 선택하고 수정본을 들어 보세요. 확인한 언어만 개발 전화에 적용됩니다.'
  if (!job.running) return
  poll = setTimeout(async () => {
   if (selected!==row || location.hash!=='#prompts') return
   try {
    const update = await api('progress')
    if (selected!==row) return
    if (update.batch?.running && update.version===row.version) {
     row.batch = update.batch
     progress(row)
     return
    }
    rows[rows.indexOf(row)] = update
    details(update)
    list()
    status(update.batch?.running?'':'생성 작업을 마쳤습니다. 언어별 상태를 확인하세요.')
   } catch (error) {
    if (selected===row) status(error.message+' 새로고침으로 진행 상태를 확인하세요.',true)
   }
  }, 1200)
 }
 function edited() {
  const job = selected?.batch, draft = selected?.draft
  const running = !!job?.running
  const grouped = supportsBatch && language==='ko'
  const stale = !!draft && !!job && draft.batch!==job.id
  const review = !!draft?.batch && !stale
  el('length').textContent = el('text').value.length + ' / 500'
  el('text').disabled = running
  el('undo').disabled = running || !dirty()
  el('generate').hidden = grouped && dirty()
  el('generate').disabled = running || !el('text').value.trim()
  el('batch').hidden = !grouped
  el('batch').disabled = running || !el('text').value.trim() || !selected?.groupVersion
  el('apply').disabled = running || stale || dirty() || (review && !el('confirm').checked)
  el('discard').disabled = running
  el('retry').disabled = dirty()
  el('generate').textContent = grouped ? '한국어만 다시 생성' : dirty() ? '수정 음원 생성' : '음원 다시 생성'
  el('generate').classList.toggle('pm-primary', !grouped)
  el('restore').disabled = running || dirty() || !!draft
  el('review').hidden = !review
  el('check-label').textContent = names[language]+' 문구와 음원을 확인했습니다.'
  el('tip').textContent = (grouped ?
   '한국어 문구로 한국어 음원과 6개 언어의 번역·음원을 생성합니다.' :
   '입력한 '+names[language]+' 문구만 다시 합성합니다.')+' 생성 시 API 비용이 발생합니다. 적용 전에는 현재 음원이 유지됩니다.'
  if (stale) el('tip').textContent = '이전 한국어 문구의 수정본입니다. 최신 문구로 다시 생성한 후 적용하세요.'
 }
 function details(row) {
  stop()
  media = new AbortController()
  selected = row
  el('detail').hidden = !row
  el('empty').hidden = !!row
  if (!row) return
  el('title').textContent = row.category
  el('badge').textContent = names[language]
  el('context').textContent = target() + ' · ' + (row.custom ? date(row.applied)+' 수정 적용' : '기본 음원 사용 중')
  progress(row)
  el('source').hidden = language==='ko' && !row.custom && !row.batch
  el('source').querySelector('b').textContent = row.batch ? '번역에 사용한 한국어 문구' : '한국어 기준 문구'
  el('original').textContent = row.batch?.text ?? row.source
  el('current-text').textContent = row.text
  el('current-time').textContent = row.seconds + '초'
  el('base').hidden = !row.custom
  el('base').open = false
  el('base-text').textContent = row.original
  el('edit-label').textContent = names[language] + ' 문구 수정'
  el('text').value = saved()
  el('confirm').checked = false
  for (const id of ['text','current-text','base-text','draft-text']) el(id).lang = language
  edited()
  const working = row.batch?.states[language]==='working'
  if (!working) loadAudio('current')
  el('preview').hidden = !row.draft || working
  if (row.draft && !working) {
   el('draft-text').textContent = row.draft.text
   el('draft-time').textContent = date(row.draft.created) + ' · ' + row.draft.seconds + '초'
   loadAudio('draft')
  }
 }
 function matches() {
  const query = el('search').value.trim().toLowerCase()
  const mode = el('filter').value
  return rows.filter(r => (mode==='all' || r[mode]) &&
   [r.category,r.source,r.text,r.draft?.text,r.batch?.text].join(' ').toLowerCase().includes(query))
 }
 function list() {
  const visible = matches()
  el('items').replaceChildren()
  el('count').textContent = visible.length + ' / ' + rows.length
  for (const row of visible) {
   const btn = document.createElement('button')
   btn.setAttribute('aria-pressed',String(row===selected))
   const head = document.createElement('span')
   head.textContent = row.category
   if (row.custom || row.draft) {
    const info = document.createElement('small')
    info.textContent = row.draft ? '적용 대기' : '수정 적용'
    info.className = row.draft ? 'pm-wait' : 'pm-custom'
    head.append(info)
   }
   const summary = document.createElement('strong')
   summary.textContent = row.batch?.text ?? row.source
   btn.append(head, summary)
   btn.onclick = () => {
    if (busy || row===selected || !leave()) return
    status('')
    details(row)
    list()
    if (matchMedia('(max-width: 760px)').matches) el('detail').scrollIntoView({block:'start'})
   }
   el('items').append(btn)
  }
 }
 function filter() {
  const visible = matches()
  if (!dirty() && !visible.includes(selected)) details(visible[0])
  list()
 }
 el('search').oninput = el('filter').onchange = filter
 el('text').oninput = () => { el('confirm').checked=false; edited() }
 el('confirm').onchange = edited
 el('undo').onclick = () => { el('text').value=saved(); edited() }
 function clearFilters() {
  el('search').value = ''
  el('filter').value = 'all'
 }
 async function load(next=scope, locale=language) {
  if (busy || !leave()) {
   if (scope!=='common') el('stores').value = scope
   return
  }
  const source = next===scope ? selected?.source : null
  scope = next
  language = locale
  stop()
  selected = null
  el('columns').hidden = true
  lock(true)
  status('개발 전화 음원을 불러오는 중입니다…')
  try {
   const result = await api('list')
   supportsBatch = Object.keys(names).every(code=>result.languages.includes(code))
   const common = scope === 'common'
   el('stores').replaceChildren(...result.shops.map(shop=>new Option(shop.name+' · '+shop.code,shop.code)))
   if (!common) el('stores').value = scope
   el('stores').hidden = common
   el('shop').disabled = !result.shops.length
   el('common').setAttribute('aria-pressed',String(common))
   el('shop').setAttribute('aria-pressed',String(!common))
   el('range').textContent = common ? '모든 매장에서 함께 사용하는 안내입니다.' : '선택한 매장에만 적용됩니다.'
   el('langs').replaceChildren(...result.languages.map(code=>{
    const button = document.createElement('button')
    button.textContent = names[code]
    button.setAttribute('aria-pressed',String(code===language))
    button.onclick = () => { if (code!==language) load(scope,code) }
    return button
   }))
   rows = result.rows
   clearFilters()
   el('columns').hidden = false
   status('')
   details(rows.find(r=>r.source===source) || rows[0])
   list()
   const item = el('items').querySelector('[aria-pressed=true]')
   if (item) el('items').scrollTop = item.offsetTop - el('items').offsetTop
  } catch (error) {
   status(error.message,true)
   scope = 'common'
   el('common').setAttribute('aria-pressed','false')
   el('shop').setAttribute('aria-pressed','false')
   el('range').textContent = ''
   el('stores').hidden = true
  } finally { lock(false) }
 }
 async function change(action) {
  if (busy || !selected) return
  const label = target()+' · '+names[language]
  if (action==='apply' && (el('apply').disabled || !confirm(label+'의 개발 전화에 이 수정본을 적용할까요?'))) return
  if (action==='batch') {
   const pending = selected.pendingLanguages.map(l=>names[l]).join(', ')
   const notice = pending ? '\n기존 수정본을 교체할 언어는 '+pending+'입니다.' : ''
   if (!confirm(target()+'의 한국어 문구로 7개 언어의 음원을 생성할까요?'+notice+'\n적용 중인 음원은 바뀌지 않습니다.')) return
  }
  if (action==='restore' && !confirm(label+'의 이 멘트를 기본 음원으로 복원할까요?')) return
  if (action==='discard' && !confirm('적용 대기 중인 수정본을 삭제할까요?')) return
  if (action==='generate' && selected.draft && !confirm('기존 수정본을 새로 생성할 음원으로 교체할까요?')) return
  lock(true)
  status(action==='generate' ? '선택한 언어로 음원을 생성하고 있습니다…' : '변경 중입니다…')
  try {
   const extra = {}
   if (action==='generate' || action==='batch') extra.text = el('text').value
   if (action==='batch') extra.groupVersion = selected.groupVersion
   if (action==='retry') extra.batchId = selected.batch.id
   if (action==='apply' && el('confirm').checked) extra.reviewed = selected.version
   const update = await api(action, extra)
   rows[rows.indexOf(selected)] = update
   if (!matches().includes(update)) clearFilters()
   details(update)
   list()
   const messages = {generate:'수정본을 저장했습니다. 미리 듣고 개발 전화에 적용하세요.',
    apply:label+'에 적용했습니다.', discard:'수정본을 삭제했습니다.', restore:'기본 음원으로 복원했습니다.'}
   status(messages[action] || '')
   if (action==='batch' || action==='retry') el('progress').scrollIntoView({block:'nearest'})
   if (action==='generate') el('preview').scrollIntoView({block:'nearest'})
  } catch (error) { status(error.message,true) }
  finally { lock(false) }
 }
 for (const action of ['generate','apply','discard','restore','batch','retry']) el(action).onclick = () => change(action)
 el('reload').onclick = () => load()
 el('common').onclick = () => { if (scope!=='common' || el('columns').hidden) load('common') }
 el('shop').onclick = () => { if (scope==='common' && el('stores').value) load(el('stores').value) }
 el('stores').onchange = () => load(el('stores').value)
 window.addEventListener('beforeunload', e => {
  if (busy || dirty()) { e.preventDefault(); e.returnValue='' }
 })
 window.addEventListener('quality-page', e => {
  if (e.detail==='prompts' && !busy && !dirty()) load()
 })
 if (location.hash==='#prompts') load()
})()
