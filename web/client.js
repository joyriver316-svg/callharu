import { loadDocuments, pdfURL, selectedDocument, selectedVoice, showModels, voiceLogging, naverSttConnected } from "./settings.js?v=log-topics-1";

const byId = (id) => document.getElementById(id);
const transcript = byId("transcript");
const partial = byId("partial");
const callButton = byId("call");
const textButton = byId("text-mode");
const form = byId("text-input");
const formatTime = new Intl.DateTimeFormat("ko-KR", {
  timeZone: "Asia/Seoul", month: "long", day: "numeric", weekday: "short",
  hour: "numeric", minute: "2-digit",
});

let active = null;
let voiceReady = null;
let policyReady = null;
let hasPolicyModel = false;
let topic = "salon";
const topics = {
  salon: {
    name: "온결 헤어", location: "온결 헤어 · 가상 미용실",
    title: "여보세요, 온결 헤어입니다.",
    subtitle: "미용실에 전화하듯 편하게 말씀해 보세요. 대화 중에 날짜를 바꿀 수도 있어요.",
    prompt: "날짜와 시간을 편하게 말씀해 주세요.",
    placeholder: "예: 내일 오후 3시에 커트 돼요?",
  },
  travel: {
    name: "국내여행 약관 상담", location: "국내여행약관 · 2021년 3월 1일 시행",
    title: "선택한 문서에 대해 물어보세요.",
    subtitle: "선택한 PDF에서 관련 근거를 찾아 답변합니다.",
    prompt: "약관에 대해 편하게 물어보세요.",
    placeholder: "예: 여행을 이틀 전에 취소하면 어떻게 돼요?",
  },
};

function state(label, message, animate = false) {
  byId("call-state").textContent = label;
  byId("phone-message").textContent = message;
  byId("visual").classList.toggle("active", animate);
}

function clock() {
  const seconds = active?.started ? Math.floor((performance.now() - active.started) / 1000) : 0;
  const pad = (number) => String(number).padStart(2, "0");
  byId("timer").textContent = pad(Math.floor(seconds / 60)) + ":" + pad(seconds % 60);
}

function controls() {
  callButton.disabled = !active && (voiceReady === false || (topic === "travel" && policyReady === false));
  textButton.disabled = topic === "travel" && policyReady === false;
  callButton.classList.toggle("danger", Boolean(active));
  byId("call-label").textContent = active ? "통화 종료" : "음성 통화 시작";
  textButton.hidden = Boolean(active);
  form.hidden = !(active?.mode === "text" && active.started);
}

function stopAudio(session) {
  for (const source of session.sources) {
    source.stop();
    source.disconnect();
  }
  session.sources.clear();
  session.playhead = 0;
  session.audioChain = Promise.resolve();
  session.audioFinished = false;
}

function finish(session, message = "예약 상담을 다시 시작할 수 있어요.") {
  if (active !== session) return;
  active = null;
  if (session.socket && session.socket.readyState < WebSocket.CLOSING) session.socket.close();
  session.node?.disconnect();
  session.stream?.getTracks().forEach((track) => track.stop());
  stopAudio(session);
  if (session.context && session.context.state !== "closed") void session.context.close();
  partial.textContent = "";
  if (byId("reservation-label").textContent === "확인 대기") showReservation(null, null);
  controls();
  updateSelectedDocument();
  state("통화 종료", message);
}

function appendLine(speaker, words, sources = [], recognition = null) {
  transcript.querySelector(".empty")?.remove();
  const line = document.createElement("div");
  line.className = speaker === "user" ? "line user" : "line";
  const label = document.createElement("strong");
  label.textContent = speaker === "user" ? "나" : topics[topic].name;
  line.append(label, document.createTextNode(words));
  if (sources.length) {
    const links = document.createElement("div");
    links.className = "source-links";
    for (const source of sources) {
      const link = document.createElement("a");
      link.href = (source.url || "/api/policy/document") + "#page=" + source.page;
      const names = [source.document, source.label].filter(Boolean);
      if (source.document && source.document.replace(/\.pdf$/i, "") === source.label) names.pop();
      link.textContent = [...names, source.page + "페이지"].join(" · ");
      link.target = "_blank";
      link.rel = "noopener";
      if (source.quote) link.title = source.quote;
      links.append(link);
    }
    line.append(links);
    const quotes = sources.filter((source) => source.quote);
    if (quotes.length) {
      const details = document.createElement("details");
      const summary = document.createElement("summary");
      summary.textContent = "근거 원문";
      details.append(summary);
      for (const source of quotes) {
        const excerpt = document.createElement("blockquote");
        excerpt.textContent = "PDF " + source.page + "페이지 · " + source.quote;
        details.append(excerpt);
      }
      line.append(details);
    }
  }
  if (recognition) {
    const details = document.createElement("details");
    const summary = document.createElement("summary");
    summary.textContent = "음성 인식 비교";
    const first = document.createElement("div");
    const second = document.createElement("div");
    first.textContent = "Zipformer" + (recognition.zipformer_hints ? " (여행 용어 힌트)" : "")
      + " · " + (recognition.zipformer || "인식된 문장 없음");
    second.textContent = "Whisper · " + (recognition.whisper || (recognition.rechecked ? "인식된 문장 없음" : "건너뜀"));
    details.append(summary, first);
    if (recognition.zipformer_candidate) {
      const retry = document.createElement("div");
      retry.textContent = "Zipformer 재인식 " + (recognition.zipformer_retry ? "채택" : "후보")
        + " · " + recognition.zipformer_candidate;
      details.append(retry);
    }
    details.append(second);
    line.append(details);
  }
  transcript.append(line);
  transcript.scrollTop = transcript.scrollHeight;
  return label;
}

function showReservation(proposal, booking) {
  const display = booking || proposal;
  byId("reservation").hidden = !display;
  byId("reservation-label").textContent = booking ? "테스트 예약 완료" : (proposal ? "확인 대기" : "");
  byId("reservation-time").textContent = display
    ? formatTime.format(new Date(display.starts_at)) + " · " + display.service : "";
  byId("reservation-code").textContent = booking?.id || "";
}

async function loadBookings() {
  try {
    const response = await fetch("/api/bookings", { cache: "no-store" });
    if (!response.ok) throw new Error("예약 내역 요청 실패");
    const records = await response.json();
    const rows = records.map((booking) => {
      const row = document.createElement("li");
      row.textContent = formatTime.format(new Date(booking.starts_at)) + " · "
        + booking.service + " · " + booking.id;
      return row;
    });
    byId("bookings").replaceChildren(...rows);
    byId("bookings-status").textContent = rows.length ? "" : "저장된 테스트 예약이 없습니다.";
  } catch {
    byId("bookings-status").textContent = "예약 내역을 불러오지 못했습니다.";
  }
}

function finishPlayback(session) {
  if (session.socket?.readyState === WebSocket.OPEN) {
    session.socket.send("playback_ended:" + session.turn);
  }
  state("말씀해 주세요", topics[topic].prompt);
}

function audibleOffset(buffer) {
  const samples = buffer.getChannelData(0);
  const block = Math.max(1, Math.round(buffer.sampleRate * .01));
  for (let first = 0; first + block <= samples.length; first += block) {
    let energy = 0;
    for (let i = first; i < first + block; i++) energy += samples[i] ** 2;
    if (Math.sqrt(energy / block) >= .003) return first / buffer.sampleRate;
  }
  return 0;
}

function reportStage(session, event, phase, time = performance.now()) {
  const measurement = session.latency;
  if (active !== session || !measurement || measurement.turn !== event.turn
      || (event.utterance && event.utterance !== measurement.utterance)
      || measurement.sent.has(phase) || session.socket?.readyState !== WebSocket.OPEN) return;
  const elapsed = time - measurement.speechEnd;
  if (elapsed < 0 || !Number.isFinite(elapsed)) return;
  measurement.sent.add(phase);
  session.socket.send("latency:" + JSON.stringify({
    turn: event.turn, utterance: measurement.utterance, phase, elapsed_ms: elapsed,
  }));
}

function reportPlayback(session, event, sourceStart, buffer) {
  const measurement = session.latency;
  if (!measurement || measurement.turn !== event.turn) return;
  const phase = event.preview ? "preview_audio" : "answer_audio";
  if (measurement.sent.has(phase)) return;
  const context = session.context;
  const position = sourceStart + audibleOffset(buffer);
  const stamp = context.getOutputTimestamp?.();
  const estimate = stamp?.performanceTime > 0
    ? stamp.performanceTime + (position - stamp.contextTime) * 1000
    : performance.now() + (position - context.currentTime + (context.baseLatency || 0)
      + (context.outputLatency || 0)) * 1000;
  setTimeout(() => {
    if (session.turn === event.turn) reportStage(session, event, phase, estimate);
  }, Math.max(0, estimate - performance.now()));
}

function playAudio(session, event) {
  const { context } = session;
  const turn = event.turn;
  session.audioChain = session.audioChain.then(async () => {
    if (active !== session || turn !== session.turn) return;
    const wav = Uint8Array.from(atob(event.wav), (character) => character.charCodeAt(0));
    const buffer = await context.decodeAudioData(wav.buffer);
    if (active !== session || turn !== session.turn) return;
    const source = context.createBufferSource();
    source.buffer = buffer;
    source.connect(context.destination);
    session.sources.add(source);
    const start = Math.max(context.currentTime + .012, session.playhead);
    source.start(start);
    if (session.measure) reportPlayback(session, event, start, buffer);
    session.playhead = start + buffer.duration;
    if (!event.preview) state("AI 응답 중", "답변 도중에도 말씀하실 수 있어요.", true);
    source.onended = () => {
      source.disconnect();
      session.sources.delete(source);
      if (active === session && turn === session.turn && session.audioFinished && !session.sources.size) {
        finishPlayback(session);
      }
    };
  }).catch(() => {
    if (active === session && session.turn === turn) {
      state("음성 재생 오류", "화면에서 상담 내용을 확인해 주세요.");
    }
  });
}

function onEvent(session, event) {
  if (active !== session || (event.turn ?? 0) < session.turn) return;
  switch (event.type) {
    case "stt_connected":
      naverSttConnected();
      break;
    case "ready":
      session.started = performance.now();
      controls();
      if (session.mode === "text") byId("message").focus();
      state("연결됨", topics[topic].name + "에 연결됐어요.");
      break;
    case "interrupt":
      if (session.lastBot && session.mode === "voice" && (session.sources.size || !session.audioFinished)) {
        session.lastBot.textContent = topics[topic].name + " · 응답 중단";
      }
      session.lastBot = null;
      stopAudio(session);
      session.turn = event.turn;
      break;
    case "listening":
      state("듣고 있어요", "이어서 말씀해 주세요.", true);
      break;
    case "partial":
      partial.textContent = event.text;
      break;
    case "transcript":
      partial.textContent = "";
      appendLine("user", event.text, [], event.recognition);
      if (session.measure && Number.isFinite(event.recognition?.speech_end_ms)) {
        session.latency = { turn: event.turn, utterance: event.utterance,
          speechEnd: event.recognition.speech_end_ms, sent: new Set() };
        reportStage(session, event, "stt_received");
      }
      break;
    case "searching":
      session.searching = true;
      form.querySelector("button").disabled = true;
      state("약관 확인 중", "등록된 약관에서 근거를 찾고 있어요.");
      break;
    case "reply":
      if (session.measure && event.utterance) reportStage(session, event, "reply_received");
      session.searching = false;
      form.querySelector("button").disabled = false;
      partial.textContent = "";
      session.lastBot = appendLine("bot", event.text, event.sources || []);
      if (event.proposal || event.booking || byId("reservation").hidden
          || byId("reservation-label").textContent === "확인 대기") {
        showReservation(event.proposal, event.booking);
      }
      if (event.booking) void loadBookings();
      if (session.mode === "voice") state("답변 준비 중", "답변을 준비하고 있어요.");
      else state("연결됨", topics[topic].name + "에 연결됐어요.");
      break;
    case "audio":
      if (session.measure && event.utterance && !event.preview) reportStage(session, event, "wav_received");
      playAudio(session, event);
      break;
    case "audio_end":
      void session.audioChain.then(() => {
        if (active !== session || session.turn !== event.turn) return;
        session.audioFinished = true;
        if (!session.sources.size) finishPlayback(session);
      });
      break;
    case "unheard":
      partial.textContent = "";
      if (byId("reservation-label").textContent === "확인 대기") showReservation(null, null);
      state("다시 말씀해 주세요", event.text);
      break;
    case "voice_error":
      state("음성 재생 오류", event.text);
      break;
    case "ended":
    case "error":
      finish(session, event.text);
      break;
  }
}

async function start(mode) {
  if (active) return;
  const session = {
    mode, document: topic === "travel" ? selectedDocument() : null, voice: selectedVoice(), turn: 0, sources: new Set(), audioChain: Promise.resolve(), playhead: 0,
    audioFinished: false,
    measure: mode === "voice"
      ? (new URLSearchParams(location.search).get("measure") || (voiceLogging() ? "voice-" + crypto.randomUUID().slice(0, 12) : null))
      : null,
  };
  active = session;
  transcript.replaceChildren();
  showReservation(null, null);
  controls();
  clock();
  state("연결 중", mode === "voice" ? "마이크와 음성을 준비하고 있어요." : topics[topic].name + "에 연결하고 있어요.");
  try {
    if (mode === "voice") {
      if (!navigator.mediaDevices?.getUserMedia || !window.AudioContext) {
        throw new Error("localhost 또는 HTTPS에서 마이크를 사용할 수 있어요.");
      }
      session.context = new AudioContext();
      const resumed = session.context.resume();
      void resumed.catch(() => {});
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
      if (active !== session) {
        stream.getTracks().forEach((track) => track.stop());
        return;
      }
      session.stream = stream;
      await resumed;
      await session.context.audioWorklet.addModule("/pcm.js");
      if (active !== session) return;
      const mic = session.context.createMediaStreamSource(stream);
      session.node = new AudioWorkletNode(session.context, "pcm");
      session.node.port.onmessage = ({ data }) => {
        if (!session.searching && session.socket?.readyState === WebSocket.OPEN) {
          if (session.socket.bufferedAmount > 32000) {
            finish(session, "연결이 지연됐어요. 통화를 다시 시작해 주세요.");
            return;
          }
          if (session.measure) {
            const packet = new ArrayBuffer(data.byteLength + 8);
            new DataView(packet).setFloat64(0, performance.now(), true);
            new Uint8Array(packet, 8).set(new Uint8Array(data));
            session.socket.send(packet);
          } else {
            session.socket.send(data);
          }
        }
      };
      mic.connect(session.node).connect(session.context.destination);
    }
    const url = new URL("/ws", location.href);
    url.protocol = location.protocol === "https:" ? "wss:" : "ws:";
    url.searchParams.set("mode", mode);
    url.searchParams.set("topic", topic);
    if (session.document) url.searchParams.set("document", session.document.id);
    if (mode === "voice") {
      if (session.voice.profile) url.searchParams.set("profile", session.voice.profile);
      url.searchParams.set("speed", String(session.voice.speed));
      url.searchParams.set("tts", session.voice.tts || "local");
      url.searchParams.set("stt", session.voice.stt || "local");
    }
    if (session.measure) url.searchParams.set("measure", session.measure);
    session.socket = new WebSocket(url);
    session.socket.onmessage = ({ data }) => onEvent(session, JSON.parse(data));
    session.socket.onclose = () => finish(session, "연결이 종료됐어요. 다시 시도할 수 있어요.");
    session.socket.onerror = () => finish(session, "데모 서버에 연결할 수 없어요.");
  } catch (error) {
    const message = error.name === "NotAllowedError"
      ? "브라우저의 마이크 권한을 허용하거나 텍스트로 체험해 주세요."
      : (error.name === "NotFoundError" ? "연결된 마이크를 찾지 못했어요." : error.message);
    finish(session, message);
  }
}

function selectTopic(selected) {
  if (selected === topic) return;
  if (active) finish(active);
  topic = selected;
  updateSelectedDocument();
  const config = topics[topic];
  byId("greeting-title").textContent = config.title;
  byId("subtitle").textContent = config.subtitle;
  byId("message").placeholder = config.placeholder;
  byId("salon-mode").setAttribute("aria-pressed", String(topic === "salon"));
  byId("travel-mode").setAttribute("aria-pressed", String(topic === "travel"));
  byId("salon-history").hidden = byId("salon-try").hidden = topic !== "salon";
  byId("travel-try").hidden = topic !== "travel";
  showReservation(null, null);
  const placeholder = document.createElement("p");
  placeholder.className = "empty";
  placeholder.textContent = "통화를 시작하면 대화가 여기에 표시됩니다.";
  transcript.replaceChildren(placeholder);
  clock();
  controls();
  state("통화 대기", topic === "travel" && policyReady === false ? "등록된 약관을 찾을 수 없어요."
    : topic === "travel" ? "약관 상담을 시작해 보세요." : "예약 상담을 시작해 보세요.");
}

function updateSelectedDocument() {
  const selected = active?.document || selectedDocument();
  const label = byId("consulting-document");
  label.hidden = topic !== "travel" || !selected;
  label.textContent = selected ? "답변 기준 · " + selected.name : "";
  const link = byId("current-pdf");
  if (selected) link.href = pdfURL(selected.id);
  link.hidden = !selected;
  const nol = selected?.id === "nol";
  byId("nol-examples").hidden = !nol;
  byId("travel-try-heading").textContent = nol ? "이렇게 물어보세요" : "답변 근거 문서";
  byId("location").textContent = topic === "travel" && !nol ? "문서 상담" : topics[topic].location;
  policyReady = Boolean(hasPolicyModel && selectedDocument());
  controls();
}

window.addEventListener("consulting-document-changed", updateSelectedDocument);
byId("salon-mode").addEventListener("click", () => selectTopic("salon"));
byId("travel-mode").addEventListener("click", () => selectTopic("travel"));
callButton.addEventListener("click", () => active ? finish(active) : void start("voice"));
textButton.addEventListener("click", () => void start("text"));
byId("refresh").addEventListener("click", () => void loadBookings());
form.addEventListener("submit", (event) => {
  event.preventDefault();
  const input = byId("message");
  if (!active?.searching && active?.socket?.readyState === WebSocket.OPEN && input.value.trim()) {
    active.socket.send(input.value.trim());
    input.value = "";
  }
});
window.addEventListener("pagehide", () => { if (active) finish(active); });
setInterval(() => { if (active?.started) clock(); }, 250);
void loadBookings();
if (new URLSearchParams(location.search).get("topic") === "travel") selectTopic("travel");
fetch("/api/status").then((response) => response.json()).then((status) => {
  voiceReady = status.voice_ready;
  hasPolicyModel = Boolean(status.language_model);
  showModels(status);
  return loadDocuments();
}).then(() => {
  updateSelectedDocument();
  if (!active && topic === "travel" && !policyReady) {
    state("문서 준비 필요", "설정에서 PDF를 등록하거나 모델 상태를 확인해 주세요.");
  } else if (!voiceReady && !active) {
    state("음성 모델 대기", "음성 모델 설치 후 서버를 다시 시작해 주세요.");
  } else if (!active && topic === "travel") {
    state("통화 대기", "선택한 문서로 상담을 시작해 보세요.");
  }
}).catch(() => state("연결 오류", "데모 서버를 다시 시작해 주세요."));

