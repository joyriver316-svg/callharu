const el = id => document.getElementById(id);
const dialog = el("settings");
const documentKey = "nolrun.document";
const voiceKey = "nolrun.audio";
const voiceNames = { reference: "참조 목소리", F1: "여성 음색 1", F2: "여성 음색 2", M1: "남성 음색 1" };
let docs = [], selected = null, dict = null, type = "concepts", dirty = false, loadNumber = 0, preview = "";
let voice = { profile: "", speed: 1.05, tts: "local", stt: "local" };
try { voice = { ...voice, ...JSON.parse(localStorage.getItem(voiceKey) || "{}") }; } catch { /* Default settings. */ }
export const selectedDocument = () => selected;
export const selectedVoice = () => ({ ...voice });
export function naverSttConnected() { status("naver-stt-state", "네이버 STT 인식 확인됨"); }
export const pdfURL = id => "/api/documents/" + encodeURIComponent(id) + "/pdf";
const dictURL = id => "/api/documents/" + encodeURIComponent(id) + "/dictionary";
const status = (id, message) => { el(id).textContent = message; };

async function json(url, options) {
  const response = await fetch(url, { cache: "no-store", ...options });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(typeof error.detail === "string" ? error.detail : "서버에서 요청을 처리하지 못했어요.");
  }
  return response.json();
}

function choose(item) {
  selected = item;
  if (item) localStorage.setItem(documentKey, item.id);
  window.dispatchEvent(new Event("consulting-document-changed"));
}

function linkTo(id, title, page) {
  const link = document.createElement("a");
  link.href = pdfURL(id) + (page ? "#page=" + page : "");
  link.target = "_blank";
  link.rel = "noopener";
  link.textContent = title;
  return link;
}

export async function loadDocuments() {
  docs = await json("/api/documents");
  choose(docs.find(item => item.id === localStorage.getItem(documentKey)) || docs[0] || null);
  const list = el("document-list");
  list.querySelectorAll(".document-row, .empty-documents").forEach(node => node.remove());
  if (!docs.length) {
    const row = document.createElement("p");
    row.className = "empty-documents";
    row.textContent = "등록된 문서가 없어요.";
    list.append(row);
  }
  for (const item of docs) {
    const row = document.createElement("div");
    row.className = "document-row";
    const label = document.createElement("label");
    const radio = document.createElement("input");
    radio.type = "radio";
    radio.name = "consulting-pdf";
    radio.value = item.id;
    radio.checked = selected?.id === item.id;
    radio.addEventListener("change", () => choose(item));
    const link = linkTo(item.id, "PDF 열기");
    link.setAttribute("aria-label", item.name + " PDF 열기");
    label.append(radio, item.name);
    row.append(label, link);
    list.append(row);
  }
  const picker = el("dictionary-document");
  const previous = picker.value;
  picker.replaceChildren(...docs.map(item => new Option(item.name, item.id)));
  picker.value = docs.some(item => item.id === previous) ? previous : selected?.id || "";
}

for (const button of dialog.querySelectorAll("[data-setting]")) {
  button.addEventListener("click", () => {
    for (const tab of dialog.querySelectorAll("[data-setting]")) {
      tab.setAttribute("aria-pressed", String(tab === button));
      el("setting-" + tab.dataset.setting).hidden = tab !== button;
    }
    if (button.dataset.setting === "logs") void loadLogs();
    if (button.dataset.setting === "dictionary" && !dirty) {
      el("dictionary-document").value = selected?.id || "";
      void loadDictionary();
    }
  });
}
el("settings-open").addEventListener("click", () => {
  logType = el("salon-mode").getAttribute("aria-pressed") === "true" ? "salon" : "travel";
  updateLogTabs();
  dialog.showModal();
  if (!el("setting-logs").hidden) void loadLogs();
  void loadDocuments().catch(error => status("upload-status", error.message));
});
el("settings-close").addEventListener("click", () => dialog.close());
dialog.addEventListener("close", () => el("voice-audio").pause());

el("pdf-upload").addEventListener("submit", async event => {
  event.preventDefault();
  const field = el("pdf-file");
  const file = field.files?.[0];
  if (!file) return;
  const submit = event.currentTarget.querySelector("button");
  submit.disabled = field.disabled = true;
  status("upload-status", file.name + " 분석 중…");
  try {
    const item = await json("/api/documents?name=" + encodeURIComponent(file.name), {
      method: "POST", headers: { "Content-Type": "application/pdf" }, body: file,
    });
    await loadDocuments();
    status("upload-status", item.name + " 등록 완료");
    field.value = "";
  } catch (error) {
    status("upload-status", error.message);
  } finally {
    submit.disabled = field.disabled = false;
  }
});

function changed(value) {
  dirty = value;
  el("dictionary-save").disabled = !value;
}
async function loadDictionary() {
  const id = el("dictionary-document").value;
  const request = ++loadNumber;
  dict = null;
  changed(false);
  el("dictionary-tools").hidden = true;
  status("dictionary-status", id ? "사전을 불러오는 중…" : "편집할 문서를 먼저 등록해 주세요.");
  if (!id) return;
  try {
    const result = await json(dictURL(id));
    if (request !== loadNumber) return;
    dict = { id, ...result };
    status("dictionary-status", "");
    el("dictionary-filter").value = "";
    el("dictionary-tools").hidden = false;
    renderDictionary();
  } catch (error) {
    if (request === loadNumber) status("dictionary-status", error.message);
  }
}
el("dictionary-document").addEventListener("change", event => {
  if (dirty && !window.confirm("저장하지 않은 수정 내용이 있어요. 다른 문서를 열까요?")) {
    event.currentTarget.value = dict.id;
    return;
  }
  void loadDictionary();
});

function field(label, value, update, inputType = "text") {
  const wrapper = document.createElement("label");
  wrapper.textContent = label;
  const input = document.createElement("input");
  input.type = inputType;
  input.value = value ?? "";
  if (inputType === "number") input.min = "1";
  else input.maxLength = label === "개념" ? 100 : 180;
  input.addEventListener("input", () => { update(input.value); changed(true); });
  wrapper.append(input);
  return wrapper;
}
const descriptions = {
  concepts: "문서에서 다루는 용어를 정리합니다.",
  relations: "개념끼리 연결합니다. 편집한 관계는 검색에 반영되며 답변 근거는 PDF에서 확인합니다.",
  synonyms: "같은 개념의 다른 표현을 쉼표로 구분해 입력하세요.",
};
function renderDictionary() {
  if (!dict) return;
  status("dictionary-help", descriptions[type]);
  const add = el("dictionary-add");
  add.hidden = type === "synonyms";
  add.textContent = type === "relations" ? "관계 추가" : "개념 추가";
  const box = el("dictionary-rows");
  box.replaceChildren();
  const filter = el("dictionary-filter").value.trim().toLowerCase();
  const entries = type === "relations" ? dict.relations : dict.concepts;
  for (const entry of entries) {
    if (filter && !Object.values(entry).join(" ").toLowerCase().includes(filter)) continue;
    const row = document.createElement("div");
    row.className = "dictionary-row";
    if (type === "concepts") {
      row.append(field("개념", entry.term, value => {
        for (const relation of dict.relations) if (relation.subject === entry.term) relation.subject = value;
        entry.term = value;
      }));
      const proof = dict.relations.find(relation => relation.subject === entry.term && relation.page);
      if (proof) row.append(linkTo(dict.id, "PDF " + proof.page + "쪽", proof.page));
    } else if (type === "synonyms") {
      row.append(field(entry.term || "새 개념", entry.aliases.join(", "), value => {
        entry.aliases = value.split(",").map(alias => alias.trim()).filter(Boolean);
      }));
    } else {
      row.classList.add("relation-row");
      for (const [label, name] of [["개념", "subject"], ["관계", "predicate"], ["대상", "object"]]) {
        row.append(field(label, entry[name], value => { entry[name] = value; }));
      }
      row.append(field("PDF 쪽", entry.page, value => { entry.page = value === "" ? null : Number(value); }, "number"));
      if (entry.quote && entry.page) row.append(linkTo(dict.id, "PDF " + entry.page + "쪽", entry.page));
    }
    box.append(row);
  }
  if (!box.childElementCount) box.textContent = filter ? "검색 결과가 없어요." : "이 사전에 표시할 항목이 없어요.";
}
for (const button of dialog.querySelectorAll("[data-dictionary]")) {
  button.addEventListener("click", () => {
    type = button.dataset.dictionary;
    for (const tab of dialog.querySelectorAll("[data-dictionary]")) tab.setAttribute("aria-pressed", String(tab === button));
    el("dictionary-filter").value = "";
    renderDictionary();
  });
}
el("dictionary-filter").addEventListener("input", renderDictionary);
el("dictionary-add").addEventListener("click", () => {
  if (!dict) return;
  if (type === "concepts") dict.concepts.unshift({ term: "", aliases: [] });
  if (type === "relations") dict.relations.unshift({ subject: "", predicate: "", object: "", page: null });
  el("dictionary-filter").value = "";
  renderDictionary();
  el("dictionary-rows").querySelector("input")?.focus();
  changed(true);
});
el("dictionary-save").addEventListener("click", async event => {
  if (!dict) return;
  const current = dict;
  event.currentTarget.disabled = true;
  el("dictionary-tools").inert = true;
  status("dictionary-status", "저장 중…");
  try {
    const saved = await json(dictURL(current.id), {
      method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(current),
    });
    if (dict !== current) return;
    dict = { id: current.id, ...saved };
    changed(false);
    renderDictionary();
    status("dictionary-status", "변경 내용을 저장했어요.");
  } catch (error) {
    if (dict === current) { changed(true); status("dictionary-status", error.message); }
  } finally {
    el("dictionary-tools").inert = false;
  }
});

function storeVoice() {
  voice = { profile: el("voice-profile").value, speed: Number(el("voice-speed").value), tts: el("tts-provider").value, stt: el("stt-provider").value };
  status("voice-speed-value", voice.speed.toFixed(2) + "배");
  localStorage.setItem(voiceKey, JSON.stringify(voice));
}
export function showModels(result) {
  el("stt-provider").value = voice.stt || "local";
  el("stt-provider").querySelector('option[value="naver"]').disabled = !result.naver_stt_configured;
  if (!result.naver_stt_configured) el("stt-provider").value = "local";
  status("naver-stt-state", result.naver_stt_configured ? "인증키 설정됨 · 연결 확인 전" : "네이버 STT 인증키 미설정");
  el("tts-provider").value = voice.tts || "local";
  el("tts-provider").querySelector('option[value="naver"]').disabled = !result.naver_tts_configured;
  if (!result.naver_tts_configured) el("tts-provider").value = "local";
  status("naver-tts-state", result.naver_tts_configured ? "인증키 설정됨 · 연결 확인 전" : "네이버 TTS 인증키 미설정");
  const profiles = result.voice_profiles || [];
  const select = el("voice-profile");
  select.replaceChildren(...profiles.map(name => new Option(voiceNames[name] || name, name)));
  select.value = profiles.includes(voice.profile) ? voice.profile : profiles[0] || "";
  el("voice-speed").value = Number.isFinite(voice.speed) ? voice.speed : 1.05;
  select.disabled = el("voice-speed").disabled = el("voice-preview").disabled = !profiles.length;
  status("language-model-label", result.language_model || "Qwen3 · 준비 중");
  storeVoice();
}
el("voice-profile").addEventListener("change", storeVoice);
el("tts-provider").addEventListener("change", storeVoice);
el("stt-provider").addEventListener("change", storeVoice);
el("voice-speed").addEventListener("input", storeVoice);
el("voice-preview").addEventListener("click", async event => {
  const button = event.currentTarget;
  const player = el("voice-audio");
  button.disabled = true;
  status("voice-status", "미리 듣기 준비 중…");
  try {
    const response = await fetch("/api/voice/preview?" + new URLSearchParams(voice));
    if (!response.ok) throw new Error("미리 듣기 음성을 만들지 못했어요.");
    if (preview) URL.revokeObjectURL(preview);
    preview = URL.createObjectURL(await response.blob());
    player.src = preview;
    player.hidden = false;
    if (dialog.open) await player.play().catch(() => {});
    status("voice-status", "");
    if (voice.tts === "naver") status("naver-tts-state", "네이버 TTS 연결 확인됨");
  } catch (error) {
    if (voice.tts === "naver") status("naver-tts-state", "네이버 TTS 연결 실패");
    status("voice-status", error.message);
  } finally {
    button.disabled = false;
  }
});

const logVoice = el("logs-voice-enabled");
const logKey = "nolrun.voice-log";
let logType = "travel";
function updateLogTabs() {
  for (const tab of dialog.querySelectorAll("[data-log]")) {
    tab.setAttribute("aria-pressed", String(tab.dataset.log === logType));
  }
}
let logRequest = 0;
logVoice.checked = localStorage.getItem(logKey) === "on";
export const voiceLogging = () => logVoice.checked;
logVoice.addEventListener("change", () => {
  localStorage.setItem(logKey, logVoice.checked ? "on" : "off");
  status("logs-status", "새 음성 상담부터 적용됩니다.");
});
el("logs-refresh").addEventListener("click", loadLogs);
for (const button of dialog.querySelectorAll("[data-log]")) {
  button.addEventListener("click", () => {
    logType = button.dataset.log;
    updateLogTabs();
    void loadLogs();
  });
}

const logDate = new Intl.DateTimeFormat("ko-KR", {
  timeZone: "Asia/Seoul", month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit", second: "2-digit",
  hourCycle: "h23",
});
function eventTime(utc) {
  const time = new Date(utc);
  return utc && Number.isFinite(time.valueOf()) ? logDate.format(time) : "";
}
function entryFields(fields) {
  const list = document.createElement("dl");
  list.className = "log-fields";
  for (const [name, value] of fields) {
    if (value == null || value === "") continue;
    const label = document.createElement("dt");
    const text = document.createElement("dd");
    label.textContent = name;
    text.textContent = value;
    list.append(label, text);
  }
  return list;
}
const seconds = ms => Number.isFinite(ms) && ms >= 0 ? (ms / 1000).toFixed(2) + "초" : null;
const gap = (a, b) => Number.isFinite(a) && Number.isFinite(b) ? seconds(a - b) : null;

function lookupRow(row) {
  const details = document.createElement("details");
  details.className = "log-entry";
  const title = document.createElement("summary");
  const question = document.createElement("strong");
  question.textContent = row.question || "질문";
  const meta = document.createElement("span");
  const t = row.timing || {};
  const amount = row.run === "text-lookup" ? seconds(t.server_reply_ms) : seconds(t.answer_audio);
  meta.textContent = [eventTime(row.utc), amount || "시간 기록 없음"].join(" · ");
  title.append(question, meta);
  const intents = {
    propose: "시간 제안", change_date: "날짜 변경", clarify_date: "날짜 재확인",
    clarify_confirmation: "예약 의사 재확인", clarify_booking: "예약·변경 의사 재확인",
    confirm: "예약 확정", unheard: "발화 재요청",
  };
  const fields = [
    ["상담", row.topic === "salon" ? "미용실 예약" : row.document],
    ["인식 방식", row.stt_provider === "naver" ? "네이버" : "로컬"],
    ["합성 방식", row.tts_provider === "naver" ? "네이버" : "로컬"],
    ["예약 의도", row.intent ? intents[row.intent] : null],
    ["제안한 시간", row.proposal?.starts_at ? row.proposal.starts_at.replace("T", " ").slice(0, 16) : null],
    ["저장된 예약", row.booking?.starts_at
      ? row.booking.starts_at.replace("T", " ").slice(0, 16) + " · " + row.booking.id
      : row.topic === "salon" ? "이 발화에서 저장 없음" : null],
    ["답변", row.answer],
    ["Zipformer 첫 인식", row.zipformer],
    ["네이버 음성 인식", row.naver],
    ["네이버 인식 종료 대기", seconds(t.naver_stt_ms)],
    ["Zipformer 재인식", row.zipformer_candidate],
    ["Whisper", row.whisper_called == null ? null : (row.whisper_called ? row.whisper || "실행 · 결과 없음" : "건너뜀")],
    ["발화 종료 → 첫 답변 재생", seconds(t.answer_audio)],
    ["발화 종료 → 인식 확정 수신", seconds(t.stt_received)],
    ["발화 종료 감지 대기", seconds(t.endpoint_ms)],
    ["Zipformer 최종 처리", seconds(t.zipformer_finalize_ms)],
    ["Zipformer 재인식", seconds(t.zipformer_retry_ms)],
    ["Whisper 처리", seconds(t.whisper_ms)],
    ["인식 확정 → 답변 문구 수신", gap(t.reply_received, t.stt_received)],
    ["서버 답변 준비", seconds(t.server_reply_ms)],
    ["첫 음성 합성", seconds(t.synthesis_ms)],
    ["첫 음성 수신 → 브라우저 재생", gap(t.answer_audio, t.wav_received)],
    ["발화 종료 → 대기 안내 재생", seconds(t.preview_audio)],
  ];
  details.append(title, entryFields(fields));
  for (const source of row.sources || []) {
    if (!source.url || !/^\/api\/documents\/(nol|[a-f0-9]{64})\/pdf$/.test(source.url)) continue;
    const anchor = document.createElement("a");
    anchor.href = source.url + "#page=" + source.page;
    anchor.textContent = [source.label, source.page + "페이지"].join(" · ");
    anchor.target = "_blank";
    anchor.rel = "noopener";
    details.append(anchor);
  }
  return details;
}
function serverRow(row) {
  const line = document.createElement("div");
  line.className = "log-entry server-log-entry";
  const time = document.createElement("time");
  time.textContent = eventTime(row.utc);
  const text = document.createElement("span");
  text.textContent = [row.level, row.component, row.message].filter(Boolean).join(" · ");
  line.append(time, text);
  return line;
}
async function loadLogs() {
  const request = ++logRequest;
  const current = logType;
  const list = el("logs-rows");
  list.replaceChildren();
  const isServer = current === "server";
  el("logs-record").hidden = isServer;
  const descriptions = {
    travel: "약관 상담의 질문, 근거와 응답 시간을 확인합니다.",
    salon: "미용실 상담의 인식 결과, 제안 시간과 예약 저장 여부를 확인합니다.",
    server: "서버 시작, 모델 준비, PDF 등록, 처리 오류를 확인합니다.",
  };
  status("logs-help", descriptions[current]);
  status("logs-status", "로그를 불러오는 중…");
  try {
    const path = isServer ? "server" : "lookup?" + new URLSearchParams({ topic: current });
    const rows = await json("/api/settings/logs/" + path);
    if (request !== logRequest) return;
    list.replaceChildren(...rows.map(isServer ? serverRow : lookupRow));
    const empty = current === "salon" ? "아직 미용실 예약 로그가 없어요." : "아직 남은 로그가 없어요.";
    status("logs-status", rows.length ? "" : empty);
  } catch (error) {
    if (request === logRequest) status("logs-status", error.message);
  }
}
