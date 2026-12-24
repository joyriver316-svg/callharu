import {kind,inputs,wording,selection,info as industryInfo} from './store_industry.js'
// Store wall times always refer to Seoul, including on devices in another time zone.
const epoch = (date, time) => Date.parse(`${date}T${time}+09:00`) / 1000;
const dateOf = seconds => new Date((seconds + 9 * 3600) * 1000).toISOString().slice(0, 10);
const field = (title, input) => `<label class="sb-field">${title}${input}</label>`;
const dateField = date => field('날짜', `<input required type="date" name="date" value="${date}" min="1971-01-01" max="2999-12-31">`);
const timeField = (name, title, value = '') =>
  field(title, `<input required type="time" name="${name}" value="${value}">`);
const staffName = (ctx, id) => ctx.config.policy.staff?.find(s => s.id === id)?.name || (id ? '이전 담당자' : '미지정');
const options = (ctx, list = [], selected) => list.map(s =>
  `<option value="${ctx.esc(s.id)}"${s.id === selected ? ' selected' : ''}>${ctx.esc(s.name)}</option>`).join('');

function staffField(ctx, selected, empty = '미지정', serviceId) {
  const staff = (ctx.config.policy.staff || []).filter(s =>
    !serviceId || ctx.config.mode === 'naver_manual' || s.serviceIds.includes(serviceId));
  return field(wording(ctx.config).staff, `<select name="staffId"><option value="">${empty}</option>${options(ctx, staff, selected)}</select>`);
}

function manualNotice(ctx, url, check = false) {
  const link = url ? `<a href="${ctx.esc(url)}" target="_blank" rel="noopener noreferrer">네이버 예약 열기 ↗</a>` : '';
  return `<div class="sb-note">네이버와 자동 연동되지 않습니다. 네이버에서 예약 현황을 직접 확인하세요. ${link}</div>
    ${check ? '<label><input type="checkbox" name="externalChecked"> 네이버에서 해당 작업을 먼저 처리했습니다.</label>' : ''}`;
}

function showForm(ctx, title, content, submit, handle, action = '') {
  const panel = ctx.open(title, `<form class="sb-form" autocomplete="off">
    ${content}<button type="submit" class="${action === 'release' ? 'sb-danger' : 'sb-primary'}" data-action="${action}">${submit}</button>
  </form>`);
  const form = panel.querySelector('form');
  const button = form.querySelector('[type=submit]');
  form.onsubmit = event => {
    event.preventDefault();
    if (form.isConnected && !button.disabled) handle(form.elements, button);
  };
  return form;
}

export function openNew(ctx) {
  const { config } = ctx;
  const {service:serviceTitle,staff:resource,book}=wording(config);
  const dining=kind(config)==='음식점';
  const manual = config.mode === 'naver_manual';
  const form = showForm(ctx, book+' 등록', `
    ${manual ? manualNotice(ctx, config.naverUrl) : ''}
    ${dateField(ctx.date)}
    ${inputs(config.policy)}
    ${field(serviceTitle, `<select name="serviceId" ${manual ? '' : 'required'}>
      ${manual ? '<option value="">미지정</option>' : ''}${options(ctx, config.policy.services)}</select>`)}
    ${staffField(ctx, ctx.staffId,dining?'자동 배정':'미지정')}
    ${manual ? timeField('startAt', '희망 시간') :
      field('예약 가능 시간', '<select name="startAt" required></select>') +
      '<div role="status" class="sb-muted"></div><button type="button" hidden>시간 다시 조회</button>'}
    ${field('고객 이름 (선택)', '<input name="customerName" maxlength="80">')}
    ${field('전화번호 (선택)', '<input type="tel" name="phone" maxlength="32">')}
    <div class="sb-note">고객 정보는 두 항목을 함께 입력하거나 모두 비워 두세요. 접수 후 별도로 확정해야 합니다.</div>
  `, '예약 접수', (f, button) => {
    const data = { ...selection(f),startAt: manual ? epoch(f.date.value, f.startAt.value) : Number(f.startAt.value) };
    if (f.serviceId.value) data.serviceId = f.serviceId.value;
    if (f.staffId.value) data.staffId = f.staffId.value;
    if (f.customerName.value.trim() || f.phone.value.trim()) {
      if (!f.customerName.value.trim() || !/^\+?\d{8,15}$/.test(f.phone.value.replace(/[ -]/g, ''))) {
        return alert('고객 이름과 전화번호(숫자 8~15자리)를 함께 입력하세요.');
      }
      data.customerName = f.customerName.value.trim();
      data.phone = f.phone.value.trim();
    }
    ctx.save('bookings', data, button, '예약을 접수했습니다. 대기 목록에서 확정하세요.');
  });
  if (manual) return;
  const { date, staffId, serviceId, startAt } = form.elements;
  const status = form.querySelector('[role=status]');
  const retry = form.querySelector('[type=button]');
  const submit = form.querySelector('[type=submit]');
  let query = 0;
  async function loadSlots() {
    const current = ++query;
    submit.disabled = startAt.disabled = true;
    retry.hidden = true;
    startAt.replaceChildren();
    status.textContent = dining?'방문 인원과 날짜를 선택하세요.':'날짜와 '+serviceTitle+' 항목을 선택하세요.';
    if(form.elements.partySize?.matches(':invalid'))return;
    if (!date.value || !serviceId.value) return;
    status.textContent = '예약 가능한 시간을 찾고 있습니다.';
    const params = new URLSearchParams({ ...selection(form.elements),date: date.value, serviceId: serviceId.value });
    if (staffId.value) params.set('staffId', staffId.value);
    try {
      const { slots } = await ctx.get('slots?' + params);
      if (query !== current || !form.isConnected) return;
      const times = [...new Set(slots.map(s => s.startAt))];
      status.textContent = times.length ? '' : '가능한 시간이 없습니다. 날짜 또는 '+resource+' 항목을 바꿔 보세요.';
      if (!times.length) return;
      startAt.add(new Option('시간 선택', ''));
      for (const t of times) startAt.add(new Option(ctx.clock(t), String(t)));
      submit.disabled = startAt.disabled = false;
    } catch {
      if (query !== current || !form.isConnected) return;
      status.textContent = '시간을 불러오지 못했습니다.';
      retry.hidden = false;
    }
  }
  for(const control of [form.elements.partySize,form.elements.option])if(control)control.oninput=loadSlots;
  date.oninput = staffId.onchange = serviceId.onchange = retry.onclick = loadSlots;
  loadSlots();
}

function applyAction(ctx, item, data, button, message) {
  ctx.save(`bookings/${item.id}/actions`, { expectedVersion: item.version, ...data }, button, message);
}

export function openMove(ctx, item) {
  // /slots includes this booking as busy and uses today's service duration.
  // The move command excludes it and checks the original duration atomically.
  const manual = item.mode === 'naver_manual';
  const checked = manual && item.status === 'confirmed';
  const form = showForm(ctx, '예약 변경', `
    <div class="sb-note">현재 일정 · ${ctx.stamp(item.startAt)}<br>접수 당시 소요시간을 기준으로 저장할 때 일정을 확인합니다.</div>
    ${dateField(dateOf(item.startAt))}
    ${timeField('startAt', '시작 시간', ctx.clock(item.startAt))}
    ${staffField(ctx, item.staffId, item.staffId ? '기존 담당자 유지' : '미지정', item.serviceId)}
    ${manual ? manualNotice(ctx, item.naverUrl, checked) : ''}
  `, '변경 저장', (f, button) => {
    const startAt = epoch(f.date.value, f.startAt.value);
    const staffId = f.staffId.value || item.staffId;
    if (startAt === item.startAt && staffId === item.staffId) return alert('시간이나 담당자를 변경하세요.');
    if (checked && !f.externalChecked.checked) return alert('네이버에서 변경 후 확인란을 선택하세요.');
    if (!confirm(`${ctx.stamp(startAt)} · ${staffName(ctx, staffId)} 일정으로 변경할까요?`)) return;
    applyAction(ctx, item, { action: 'move', startAt, staffId, externalChecked: checked }, button, '예약을 변경했습니다.');
  });
  if (checked) form.oninput = event => {
    if (event.target !== form.elements.externalChecked) form.elements.externalChecked.checked = false;
  };
}

const states = { requested: '확정 대기', confirmed: '확정', cancelled: '취소', declined: '거절', completed: '방문 완료', no_show: '노쇼' };
const actionButton = (action, label, style = '') =>
  `<button type="button" class="${style}" data-action="${action}">${label}</button>`;

export function openDetail(ctx, item) {
  const { snapshot, status, change, startAt } = item;
  const requested = status === 'requested';
  const active = requested || status === 'confirmed';
  const manual = item.mode === 'naver_manual';
  const started = startAt <= Date.now() / 1000;
  const info = [
    industryInfo(snapshot),snapshot.name || '항목 미지정', snapshot.staffName || staffName(ctx, item.staffId),
    snapshot.durationMin && `${snapshot.durationMin}분`, snapshot.cleanupMin && `정리 ${snapshot.cleanupMin}분`,
    snapshot.price > 0 && snapshot.price.toLocaleString('ko-KR') + '원'
  ].filter(Boolean).map(value => ctx.esc(value)).join(' · ');
  let controls = '';
  if (change) {
    const proposal = change.kind === 'cancel' ? '예약 취소' :
      `일정 변경 · ${ctx.stamp(change.proposed.startAt)} · ${ctx.esc(staffName(ctx, change.proposed.staffId))}`;
    controls = `<div class="sb-note">고객 요청 · ${proposal}<br>승인 전까지 기존 일정이 유지됩니다.</div>
      ${actionButton('approve_change', '요청 승인', 'sb-primary')}
      ${actionButton('reject_change', '요청 거절', 'sb-danger')}`;
  } else if (active) {
    if (requested && !started) {
      controls = staffField(ctx, item.staffId, wording(ctx.config).staff+' 선택', item.serviceId) +
        (manual ? actionButton('confirm_external', '네이버 등록 완료', 'sb-primary') :
          actionButton('confirm', '예약 확정', 'sb-primary'));
    } else if (requested) {
      controls = '<div class="sb-warn">시작 시간이 지났습니다. 일정을 변경한 후 확정하세요.</div>';
    } else if (started) {
      const consent = item.feedbackEnabled && item.phone ?
        `<label><input type="checkbox" name="feedbackConsent">고객에게 직접 받은 번호로 만족도 설문 문자 1회 발송에 별도 동의를 받았습니다.</label>
        <small class="sb-muted">선택 사항 · 방문 완료 2시간 후 발송 · 마케팅에 사용하지 않습니다.</small>` : '';
      controls = consent + actionButton('complete', wording(ctx.config).done, 'sb-primary') + actionButton('no_show', '노쇼 처리', 'sb-danger');
    } else {
      controls = '<div class="sb-muted">예약 시작 시간부터 방문 결과를 기록할 수 있습니다.</div>';
    }
    controls += `<div class="sb-actions">${actionButton('move', '예약 변경')}
      ${requested ? actionButton('decline', '예약 거절', 'sb-danger') : ''}
      ${actionButton('cancel', '예약 취소', 'sb-danger')}</div>`;
  }
  const panel = ctx.open(wording(ctx.config).book+' · ' + (status==='completed'?wording(ctx.config).done:states[status]), `<div class="sb-form">
    <strong>${ctx.stamp(startAt)}${item.endAt > startAt ? ' ~ ' + ctx.clock(item.endAt) : ''}</strong>
    <div>${info}</div>
    <div>${item.customerName ? ctx.esc(item.customerName + ' · ' + item.phone) : '표시할 고객 정보 없음'}</div>
    ${item.needsReview ? '<div class="sb-warn">일정이 겹칩니다. 네이버 예약과 대조하세요.</div>' : ''}
    ${item.externalCheckedAt ? `<div class="sb-muted">네이버 수동 확인 · ${ctx.stamp(item.externalCheckedAt)}</div>` : ''}
    ${manual && active ? manualNotice(ctx, item.naverUrl, !requested || (!change && !started)) : ''}
    ${status==='completed' && item.feedbackConsented ? actionButton('withdraw','설문 동의 철회') : ''}
    ${controls}</div>`);
  const checkbox = panel.querySelector('[name=externalChecked]');
  const staff = panel.querySelector('[name=staffId]');
  if (staff && checkbox) staff.onchange = () => { checkbox.checked = false; };
  for (const button of panel.querySelectorAll('[data-action]')) button.onclick = () => {
    const action = button.dataset.action;
    if (action === 'move') return openMove(ctx, item);
    if (action === 'withdraw') {
      if (!confirm('대기 중인 설문 문자와 미응답 링크를 중지할까요?')) return;
      return ctx.save(`bookings/${item.id}/revoke-feedback`, {}, button, '설문 동의를 철회했습니다.');
    }
    const data = { action };
    if (action === 'complete' && panel.querySelector('[name=feedbackConsent]')?.checked)
      data.feedbackConsent = true;
    if (change) data.changeId = change.id;
    if (action === 'confirm' || action === 'confirm_external') {
      if (!staff.value) return alert(wording(ctx.config).staff+' 항목을 선택해 주세요.');
      data.staffId = staff.value;
    }
    if (manual && (action === 'confirm_external' || (!requested && ['approve_change', 'cancel'].includes(action)))) {
      if (!checkbox.checked) return alert('네이버에서 먼저 처리한 후 확인란을 선택하세요.');
      data.externalChecked = true;
    }
    const label = button.textContent;
    if (!confirm(`${ctx.stamp(startAt)} 예약에 ‘${label}’ 작업을 진행할까요?`)) return;
    applyAction(ctx, item, data, button, `${label} 처리가 완료되었습니다.`);
  };
}

export function openBlock(ctx, block = null) {
  if (block) {
    const target = block.staffId ? staffName(ctx, block.staffId) : '전체';
    showForm(ctx, '차단 상세', `
      <strong>${ctx.esc(target)}</strong>
      <div>${ctx.stamp(block.startAt)} ~ ${ctx.stamp(block.endAt)}</div>
      <div>${ctx.esc(block.reason || '사유 없음')}</div>
    `, '차단 해제', (_, button) => {
      if (confirm(`${target}의 시간 차단을 해제할까요?`)) {
        ctx.save('blocks/release', { blockId: block.id, expectedVersion: block.version }, button, '차단을 해제했습니다.');
      }
    }, 'release');
    return;
  }
  showForm(ctx, '시간 차단', `
    ${dateField(ctx.date)}
    ${staffField(ctx, ctx.staffId, '전체')}
    <div class="sb-pair">${timeField('startAt', '시작')}${timeField('endAt', '종료')}</div>
    ${field('사유 (선택)', '<input name="reason" maxlength="120" placeholder="예시 · 직원 교육">')}
    <div class="sb-note">사유에 개인정보를 입력하지 마세요.</div>
  `, '시간 차단', (f, button) => {
    const startAt = epoch(f.date.value, f.startAt.value);
    const endAt = epoch(f.date.value, f.endAt.value);
    if (endAt <= startAt) return alert('종료 시간을 시작 시간보다 늦게 선택하세요.');
    const staffId = f.staffId.value || null;
    const target = staffId ? staffName(ctx, staffId) : '전체';
    if (confirm(`${target} · ${ctx.stamp(startAt)} ~ ${ctx.clock(endAt)} 예약을 차단할까요?`)) {
      ctx.save('blocks', { startAt, endAt, staffId, reason: f.reason.value.trim() }, button, '시간을 차단했습니다.');
    }
  });
}
