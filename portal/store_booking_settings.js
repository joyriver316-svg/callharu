import {types,kind,wording,outdated} from './store_industry.js'
// Keep edits in the dialog until the entire versioned configuration is accepted.
const days = [...'월화수목금토일'];
const all = (root, selector) => [...root.querySelectorAll(selector)];
const value = (root, name) => root.querySelector('[name="' + name + '"]').value;
const id = () => crypto.getRandomValues(new Uint32Array(4)).join('-');
const add = (key, label) => `<button type="button" data-add="${key}">+ ${label}</button>`;
const remove = label => `<button type="button" data-remove aria-label="${label} 삭제">삭제</button>`;

function interval(day, [start, end]) {
  return `<div class="sbs-range">
    <input type="time" aria-label="${day}요일 시작" value="${start}" required>
    <span>–</span>
    <input type="time" aria-label="${day}요일 종료" value="${end}" required>
    <button type="button" data-remove aria-label="${day}요일 시간대 삭제" title="시간대 삭제">−</button>
  </div>`;
}

function week(hours) {
  return `<div class="sbs-week">${days.map((day, index) => `
    <div data-day="${index}">
      <strong>${day}</strong><span class="sb-muted">휴무</span>
      <button type="button" data-add="range" aria-label="${day}요일 시간대 추가" title="시간대 추가">+</button>
      ${(hours[index] || []).map(pair => interval(day, pair)).join('')}
    </div>`).join('')}</div>`;
}

function readWeek(root) {
  const hours = {};
  for (const row of all(root, '[data-day]')) {
    const pairs = [];
    for (const range of all(row, '.sbs-range')) {
      const [start, end] = all(range, 'input');
      if (start.value >= end.value) end.setCustomValidity('종료 시간을 시작 시간보다 늦게 입력해 주세요.');
      if (pairs.length && pairs.at(-1)[1] > start.value)
        start.setCustomValidity('시간대가 겹치지 않도록 이른 시간부터 입력해 주세요.');
      pairs.push([start.value, end.value]);
    }
    if (pairs.length) hours[row.dataset.day] = pairs;
  }
  return hours;
}

const holiday = date => `<div class="sbs-date">
  <input name="holiday" type="date" aria-label="임시 휴무일" min="1971-01-01" max="2999-12-31" required value="${date}">
  ${remove('휴무일')}</div>`;

const modes = {
  off: ['예약 끄기', '설정만 저장하고 예약 접수는 중지합니다.'],
  owner: ['직접 승인 (추천)', '예약을 접수한 뒤 직접 승인하면 일정이 확정됩니다.'],
  auto: ['자동 예약', 'AI 상담에서 고객이 최종 확인하면 즉시 확정됩니다. 직접 등록한 예약은 별도로 승인해 주세요.'],
  naver_manual: ['네이버 수동 확인', '네이버에서 일정을 직접 확인하세요. 실시간으로 동기화되지 않습니다.'],
};

export function openSettings(ctx,selected) {
  const {config,esc,container,save}=ctx;
  const template=selected||kind(config);
  const initial = config.revision === 0 || !!selected;
  const extra=types[template][8];
  const {service:serviceTitle,staff:resource,person:personName,duration,cleanup,items}=wording({policy:{template},sector:config.sector});
  const fit=selected?'':outdated(config);
  const dining=template==='음식점', clinic=template==='병원';
  const policy=initial?{}:config.policy;
  const number=(label,key,n,min,max)=>`<label class="sb-field">${label}<input name="${key}" type="number" required value="${n}" min="${min}" max="${max}"></label>`;
  const {hours = {}, closedDates = [], staff = [], services = []} = config.policy;
  const defaults = Object.fromEntries(days.slice(0, 5).map((_, i) => [i, [['09:00', '18:00']]]));
  container.innerHTML = `<form class="sb-settings sb-form" novalidate>
    <div class="sbs-col" data-step="예약 방식">
    <h3>예약을 어떻게 받을까요?</h3>
    ${fit?`<p class="bk-change"><span>업종이 ${esc(fit)}(으)로 바뀌었습니다. 예약 항목도 새 업종에 맞게 바꿔 주세요.</span><button type="button" data-fit>${esc(fit)} 양식 쓰기</button></p>`:''}
      <label class="sb-field">예약 방식
        <select name="mode">${Object.entries(modes).map(([key, [title]]) =>
          `<option value="${key}" ${key === config.mode ? 'selected' : ''}>${title}</option>`).join('')}</select>
      </label>
    <small class="sb-muted" data-tip></small>
    <label class="sb-field" data-naver>네이버 예약 주소 (선택)
      <input name="naverUrl" type="url" maxlength="2048" placeholder="https://booking.naver.com/…" value="${esc(config.naverUrl)}">
    </label>
    ${initial ? '<small>아래 값은 예시입니다. 저장 전에 운영 시간과 예약 기준을 확인하세요.</small>' : ''}
    <details class="bk-advanced"><summary>고급 설정 · 예약 간격과 마감</summary>
    <label class="sb-field">예약 양식<select name="template">
      ${Object.keys(types).map(t=>`<option value="${t}" ${t===template?'selected':''}>${t==='일반'?'기타 업종':t}</option>`).join('')}
    </select></label>
    <div class="sb-pair">
      ${number('예약 간격 (분)','slotMin',config.slotMin,5,1440)}
      ${number('마감 (방문 몇 분 전)','leadMin',policy.leadMin??0,0,10080)}
    </div>
    ${extra?number(extra+' 추가 시간 (분)','extraMin',policy.extraMin??(clinic?10:20),0,360):''}
    </details>
    ${dining?`<div class="sb-pair">${number('최소 인원','minParty',policy.minParty??1,1,200)}${number('최대 인원','maxParty',policy.maxParty??6,1,200)}</div>
      <small>한 팀에 테이블 하나를 배정합니다. 유아 의자와 룸은 요청 사항으로 접수합니다.</small>`:''}
    </div>
    <div class="sbs-col" data-step="${serviceTitle}">
    <section><h3>${dining?'어떤 식사 기준을 쓸까요?':serviceTitle+' 항목은 무엇인가요?'} ${add('service',serviceTitle+' 추가')}</h3>
      <div data-services></div>
    </section>
    </div>
    <div class="sbs-col" data-step="${resource}">
    <section><h3>${dining?'테이블은 몇 개인가요?':'누가 담당하나요?'} ${add('staff',resource+' 추가')}</h3>
      <small class="sb-muted">${dining?'같은 크기의 테이블을 묶어 등록하세요.':resource+'별 시간과 '+serviceTitle+' 항목을 지정하세요.'}</small>
      ${dining?'<div class="sb-industry" data-total aria-live="polite"></div>':''}
      <div data-staff></div>
    </section>
    </div>
    <div class="sbs-col" data-step="예약 시간">
    <h3>언제 예약을 받을까요?</h3>
    ${ctx.links?.home?'<button type="button" data-hours>홈의 영업시간 불러오기</button><small role="status" data-hours-tip></small>':''}
    <details class="sbs-hours">
      <summary>${clinic?'진료 시간':dining?'영업시간 및 브레이크타임':'예약 가능 시간'} · 한국 시간</summary>
      <small class="sb-muted">＋ 시간대 추가 · − 삭제 · 시간대가 없으면 휴무</small>
      ${week(config.revision ? hours : dining ? Object.fromEntries(days.map((_,i)=>[i,[['11:00','15:00'],['17:00','21:00']]])) : defaults)}
    </details>
    <section><h3>임시 휴무일 ${add('date', '날짜 추가')}</h3>
      <div data-dates>${closedDates.map(holiday).join('')}</div>
    </section>
    </div>
    <div class="sbs-col" data-step="안내 문자">
     <h3>예약 안내 문자를 보낼까요?</h3>
     <small>${config.operations?.messagesPaused?'일시 중지':config.operations?.messagesEnabled?'사용 중':'사용 안 함'} · 예약 설정과 별도로 저장됩니다.</small>
     <button type="button" data-view="예약 알림">문자·리마인드 설정 →</button>
    </div>
    <div class="sbs-save"><div role="alert"></div><button type="button" data-prev>이전</button>
    <button type="submit">설정 저장</button><button type="button" class="sb-primary" data-next>다음</button></div>
  </form>`;
  const form = container.querySelector('.sb-settings');
  form.elements.template.onchange=e=>{
    if(confirm('업종을 바꾸면 현재 입력 내용을 새 양식으로 교체합니다. 저장 전에는 기존 설정이 유지됩니다. 계속할까요?'))
      openSettings(ctx,e.target.value);
    else e.target.value=template;
  };
  const steps=all(form,'[data-step]');
  const rail=document.createElement('nav');
  rail.className='suRail';
  rail.setAttribute('aria-label','예약 설정 단계');
  rail.innerHTML=steps.map((s,i)=>`<button type="button"><b></b>${esc(s.dataset.step)}</button>`).join('');
  form.prepend(rail);
  let current=0;
  const prev=form.querySelector('[data-prev]'), next=form.querySelector('[data-next]'), submitButton=form.querySelector('[type=submit]');
  function show(i){
    current=i;
    steps.forEach((s,n)=>{s.hidden=n!==i});
    [...rail.children].forEach((b,n)=>n===i?b.setAttribute('aria-current','step'):b.removeAttribute('aria-current'));
    prev.hidden=!i;
    next.hidden=i===steps.length-1;
    submitButton.classList.toggle('sb-primary',next.hidden);
    rail.children[i].scrollIntoView({block:'nearest',inline:'center'});
  }
  [...rail.children].forEach((b,i)=>{b.onclick=()=>show(i)});
  prev.onclick=()=>show(current-1);
  next.onclick=()=>{
    const wrong=all(steps[current],'input').find(input=>!input.disabled&&!input.checkValidity());
    if(wrong){reveal(wrong);wrong.reportValidity();return}
    show(current+1);
  };
  const fitButton=form.querySelector('[data-fit]');
  if(fitButton)fitButton.onclick=()=>{
    if(confirm('예약 항목과 담당 정보를 새 업종 예시로 바꿀까요? 저장하기 전에는 기존 설정이 유지됩니다.'))openSettings(ctx,fit);
  };
  show(0);
  const store = form.querySelector('.sbs-hours');
  const copy = form.querySelector('[data-hours]');
  if(copy)copy.onclick=async()=>{
    const note=form.querySelector('[data-hours-tip]');
    copy.disabled=true;
    try{
      const {values:v}=await ctx.links.home();
      if(!copy.isConnected)return;
      const valid=t=>/^(?:[01]\d|2[0-3]):[0-5]\d$/.test(t);
      if(!valid(v?.open)||!valid(v?.close)||v.open>=v.close){
        note.textContent='홈에 여는 시간과 닫는 시간을 입력하거나 아래에서 직접 설정하세요.';return
      }
      const rest=v.r_휴무일||'', pause=v.r_브레이크타임||'';
      const match=pause.match(/^(\d\d:\d\d)\s*~\s*(\d\d:\d\d)$/);
      if((!rest||rest!=='연중무휴'&&!/^[월화수목금토일, ·]+$/.test(rest))||
         (pause&&pause!=='없음'&&!(match&&valid(match[1])&&valid(match[2])&&v.open<match[1]&&match[1]<match[2]&&match[2]<v.close))){
        note.textContent='휴무일이나 휴게시간을 확인하기 어려워요. 아래에서 직접 설정하세요.';return
      }
      const ranges=match?[[v.open,match[1]],[match[2],v.close]]:[[v.open,v.close]];
      const schedule=Object.fromEntries(days.flatMap((day,i)=>rest.includes(day)?[]:[[i,ranges]]));
      if(!Object.keys(schedule).length){note.textContent='영업일을 직접 선택해 주세요.';return}
      if(!confirm(`${v.open} ~ ${v.close} · ${rest} · 휴게 ${pause||'없음'} 기준으로 매장 시간표를 바꿀까요? 별도 담당자 일정은 유지됩니다.`))return;
      store.querySelector('.sbs-week').outerHTML=week(schedule);
      store.open=true;
      copy.dispatchEvent(new Event('input',{bubbles:true}));
      note.textContent='불러온 시간표와 담당자별 일정을 확인한 뒤 저장하세요.';
    }catch{note.textContent='홈 정보를 불러오지 못했습니다. 직접 설정해 주세요.'}
    finally{copy.disabled=false}
  };
  const serviceList = form.querySelector('[data-services]');
  const staffList = form.querySelector('[data-staff]');
  const dates = form.querySelector('[data-dates]');
  const error = form.querySelector('[role=alert]');
  const mode = form.elements.mode;
  const tip = () => {
    form.querySelector('[data-naver]').hidden=mode.value!=='naver_manual'&&!config.naverUrl;
     form.querySelector('[data-tip]').textContent = modes[mode.value][1]; };
  mode.onchange = tip;
  tip();

  function assignment(service, checked) {
    return `<label><input type="checkbox" name="serviceIds" value="${service.dataset.service}" ${checked ? 'checked' : ''}>
      <span>${esc(value(service, 'serviceName') || '새 '+serviceTitle)}</span></label>`;
  }

  function addService(item, expanded) {
    const {id: key, name, price, durationMin, cleanupMin} = item;
    serviceList.insertAdjacentHTML('beforeend', `<details data-service="${key}" ${expanded ? 'open' : ''}>
      <summary>${esc(name || '새 '+serviceTitle)}</summary>
      <label class="sb-field">${dining?'식사 유형':serviceTitle+'명'}<input name="serviceName" required maxlength="100" value="${esc(name)}"></label>
      <label class="sb-field" ${dining||clinic?'hidden':''}>가격 (원)<input type="number" name="price" required min="0" max="1000000000" value="${price}"></label>
      <div class="sb-pair">
        <label class="sb-field">${dining?'식사 시간':clinic?'진료 시간':'소요 시간'} (분)<input type="number" name="durationMin" min="1" max="1440" required value="${durationMin}"></label>
        <label class="sb-field">정리 시간 (분)<input type="number" name="cleanupMin" min="0" max="1440" required value="${cleanupMin}"></label>
      </div>
      ${remove(serviceTitle)}
    </details>`);
    for (const list of all(staffList, '.sbs-assign'))
      list.insertAdjacentHTML('beforeend', assignment(serviceList.lastElementChild, false));
  }

  function addPerson(person, expanded) {
    const {id: key, name, serviceIds} = person;
    staffList.insertAdjacentHTML('beforeend', `<details data-person="${key}" ${expanded ? 'open' : ''}>
      <summary>${esc(name || '새 '+resource)}</summary>
      <label class="sb-field">${resource}명<input name="staffName" maxlength="100" required value="${esc(name)}"></label>
      ${dining?`<div class="sb-pair">${number('테이블당 좌석','seats',person.seats??4,1,200)}${number('테이블 수','units',person.units??1,1,100)}</div>`:clinic?number('동시 진료 정원','units',person.units??1,1,100):''}
      <div>${dining?'식사 유형':'가능한 '+serviceTitle}</div>
      <div class="sbs-assign">${all(serviceList, 'details').map(service =>
        assignment(service, serviceIds.includes(service.dataset.service))).join('')}</div>
      ${person.hours ? '' : '<label><input type="checkbox" name="same" checked> 영업시간과 동일하게 적용</label>'}
      <details class="sbs-shift" ${person.hours ? '' : 'hidden'}>
        <summary>${dining?'이용 가능 시간':'근무시간'} 편집</summary>
        ${person.hours ? week(person.hours) : ''}
      </details>
      ${remove(resource)}
    </details>`);
  }

  const newPerson = (name = '') => ({
    id: id(), name, serviceIds: all(serviceList, 'details').map(s => s.dataset.service),
  });
  if (initial) {
    for(const [name,minutes] of items)addService({id:id(),name,price:0,durationMin:minutes,cleanupMin:cleanup},false);
    if(dining) for(const seats of [2,4,6])
      addPerson({...newPerson(seats+'인 테이블'),seats,units:seats===6?1:2},false);
    else addPerson(newPerson(personName),false);
  } else {
    services.forEach(item => addService(item, false));
    staff.forEach(person => addPerson({...person,hours:dining&&JSON.stringify(person.hours)===JSON.stringify(hours)?null:person.hours}, false));
  }

  function updateSeats(){
    if(!dining)return;
    let total=0, count=0;
    for(const row of all(staffList,'[data-person]')){
      const seats=Number(value(row,'seats')),units=Number(value(row,'units'));
      total+=seats*units;count+=units;
      row.querySelector('summary').textContent=(value(row,'staffName')||'새 테이블')+' · '+units+'개';
    }
    form.querySelector('[data-total]').textContent='테이블 '+count+'개 · 총 '+total+'석';
  }
  updateSeats();
  form.oninput = ({target}) => {
    if(dining&&['seats','units','staffName'].includes(target.name)){
      const card=target.closest('[data-person]');
      const name=card.querySelector('[name=staffName]');
      if(target.name==='seats'&&/^\d+인 테이블$/.test(name.value)&&target.value)name.value=target.value+'인 테이블';
      updateSeats();return;
    }
    if (!['serviceName', 'staffName'].includes(target.name)) return;
    const card = target.closest('details');
    const title = target.value || (target.name === 'serviceName' ? '새 '+serviceTitle : '새 '+resource);
    card.querySelector('summary').textContent = title;
    if (target.name === 'serviceName') {
      for (const box of all(staffList, `[value="${card.dataset.service}"][name=serviceIds]`))
        box.nextElementSibling.textContent = title;
    }
  };

  form.onchange = ({target}) => {
    if (target.name !== 'same') return;
    const shift = target.closest('[data-person]').querySelector('.sbs-shift');
    shift.hidden = target.checked;
    if (!shift.querySelector('.sbs-week'))
      shift.insertAdjacentHTML('beforeend', week(readWeek(store)));
    shift.open = !target.checked;
    for (const field of all(shift, 'input')) field.disabled = target.checked;
  };

  function reveal(field) {
    const at=steps.indexOf(field.closest('[data-step]'));
    if(at>=0&&at!==current)show(at);
    for (let parent = field.parentElement; parent !== form; parent = parent.parentElement)
      if (parent.tagName === 'DETAILS') parent.open = true;
    field.focus();
    field.scrollIntoView({block: 'center'});
  }

  form.onclick = event => {
    const button = event.target.closest('button');
    if (!button || button.type === 'submit') return;
    error.textContent = '';
    switch (button.dataset.add) {
      case 'date':
        dates.insertAdjacentHTML('beforeend', holiday(''));
        reveal(dates.lastElementChild.querySelector('input'));
        break;
      case 'range': {
        const row = button.closest('[data-day]');
        const lastEnd = all(row, 'input').at(-1)?.value;
        row.insertAdjacentHTML('beforeend', interval(days[row.dataset.day], lastEnd ? ['', ''] : ['09:00', '18:00']));
        reveal(row.lastElementChild.querySelector('input'));
        break;
      }
      case 'service':
        addService({id: id(), name: '', price: 0, durationMin: duration, cleanupMin: cleanup}, true);
        reveal(serviceList.lastElementChild.querySelector('input'));
        break;
      case 'staff':
        addPerson(newPerson());
        updateSeats();
        reveal(staffList.lastElementChild.querySelector('input'));
        break;
      default: {
        if (!button.hasAttribute('data-remove')) return;
        const row = button.parentElement;
        if (row.dataset.service) {
          if (!confirm('이 항목을 삭제하고 연결된 예약 대상에서 제외할까요?')) return;
          for (const box of all(staffList, `[value="${row.dataset.service}"][name=serviceIds]`))
            box.parentElement.remove();
        }
        if (row.dataset.person && !confirm(resource+' 및 운영 시간을 삭제할까요?')) return;
        row.remove();
        updateSeats();
      }
    }
  };

  form.onsubmit = async event => {
    event.preventDefault();
    const submit = form.querySelector('[type=submit]');
    if (submit.disabled) return;
    error.textContent = '';
    for (const input of all(form, 'input')) input.setCustomValidity('');
    for (const field of all(form, '[name=serviceName],[name=staffName]'))
      if (!field.value.trim()) field.setCustomValidity('이름을 입력해 주세요.');
    const naverUrl = value(form, 'naverUrl').trim();
    if (naverUrl && !/^https:\/\/(?:booking|m\.place|place)\.naver\.com(?:[/?#][^\s\\]*)?$/.test(naverUrl))
      form.elements.naverUrl.setCustomValidity('https:// 로 시작하는 네이버 예약 또는 플레이스 주소를 입력해 주세요.');

    const hours = readWeek(store);
    const policy = {
      hours,template,leadMin:Number(value(form,'leadMin')),
      ...(extra?{extraMin:Number(value(form,'extraMin'))}:{}),
      ...(dining?{minParty:Number(value(form,'minParty')),maxParty:Number(value(form,'maxParty'))}:{}),
      closedDates: all(dates, 'input').map(input => input.value),
      services: all(serviceList, '[data-service]').map(card => ({
        id: card.dataset.service, name: value(card, 'serviceName'), price: Number(value(card, 'price')),
        durationMin: Number(value(card, 'durationMin')), cleanupMin: Number(value(card, 'cleanupMin')),
      })),
      staff: all(staffList, '[data-person]').map(card => ({
        ...(dining?{seats:Number(value(card,'seats'))}:{}),
        ...(dining||clinic?{units:Number(value(card,'units'))}:{}),
        id: card.dataset.person, name: value(card, 'staffName'),
        serviceIds: all(card, '[name=serviceIds]:checked').map(box => box.value),
        hours: card.querySelector('[name=same]:checked') ? hours : readWeek(card),
      })),
    };
    const invalid = form.querySelector('input:invalid');
    if(invalid?.name==='naverUrl')form.querySelector('[data-naver]').hidden=false;
    if (invalid) {
      reveal(invalid);
      invalid.reportValidity();
      return;
    }
    if(dining&&(policy.minParty>policy.maxParty||policy.maxParty>Math.max(0,...policy.staff.map(s=>s.seats)))){
      error.textContent='최소·최대 인원과 가장 큰 테이블의 좌석 수를 확인하세요.';return;
    }
    if (policy.services.length > 200 || policy.staff.length > 50) {
      error.textContent = serviceTitle+' 항목은 최대 200개, '+resource+' 항목은 최대 50개까지 등록할 수 있어요.';
      return;
    }
    if (['owner', 'auto'].includes(mode.value) &&
        (!Object.keys(hours).length || !policy.staff.some(p => p.serviceIds.length && Object.keys(p.hours).length))) {
      error.textContent = '운영 시간과 '+resource+'별 '+serviceTitle+' 항목을 지정해 주세요.';
      return;
    }
    await save('config', {
      expectedVersion: config.revision, mode: mode.value, timezone: config.timezone,
      slotMin: Number(value(form, 'slotMin')), naverUrl, policy,
    }, submit, '예약 설정을 저장했어요.');
  };
}
