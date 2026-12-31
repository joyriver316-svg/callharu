import base64
from collections import deque
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
import io
import logging
import threading
from time import perf_counter
import wave

import numpy as np
from faster_whisper import WhisperModel
from supertonic import TTS
import sherpa_onnx
import webrtcvad

from voice.tts.reference_voice import RATE as REFERENCE_RATE, REFERENCE, ReferenceVoice
from shared.setup_models import TTS_PATH, ASR_PATH, WHISPER_PATH

SAMPLE_RATE = 16000
FRAME_BYTES = 640
HANGOVER_FRAMES = 37
MAX_SPEECH_FRAMES = 750
LOGGER = logging.getLogger(__name__)
CALIBRATION = '안녕하세요. 문의하신 내용을 확인하고 차분하게 안내해 드릴게요.'


def make_zipformer(travel=False, beams=2, score=1.5, bias=True, hotwords_path=None):
    options = {}
    if travel:
        vocab = ASR_PATH / "bpe.vocab"
        if not vocab.is_file():
            raise FileNotFoundError("Run setup_models.py --asr-only to prepare the Korean Zipformer vocabulary")
        options = {
            "decoding_method": "modified_beam_search",
            "max_active_paths": beams,
            "modeling_unit": "bpe",
            "bpe_vocab": str(vocab),
            "hotwords_score": score,
        }
        if bias:
            options["hotwords_file"] = str(hotwords_path or Path(__file__).with_name("travel_hotwords.txt"))
    return sherpa_onnx.OnlineRecognizer.from_transducer(
        tokens=str(ASR_PATH / "tokens.txt"),
        encoder=str(ASR_PATH / "encoder-epoch-99-avg-1.int8.onnx"),
        decoder=str(ASR_PATH / "decoder-epoch-99-avg-1.onnx"),
        joiner=str(ASR_PATH / "joiner-epoch-99-avg-1.int8.onnx"),
        num_threads=2,
        **options,
    )


def policy_hotword_lines(words):
    original = Path(__file__).with_name("travel_hotwords.txt").read_text(encoding="utf-8").splitlines()
    existing = {line.split(" :")[0] for line in original}
    # Keep additional hints weak. The existing travel tuning still takes precedence.
    return [*original, *(f"{word} :1.5" for word in words if word not in existing)]


def make_zipformer_retry(original=None):
    original = original or Path(__file__).with_name("travel_hotwords.txt")
    phrases = {"여행 잔금", "여행잔금", "여행 잔금은", "여행잔금은", "폭설", "폭설이", "폭설로", "폭설이 오는데"}
    lines = original.read_text(encoding="utf-8").splitlines()
    with TemporaryDirectory() as directory:
        boosted = Path(directory) / original.name
        tuned = [f"{term} :5.0" if (term := line.split(" :")[0]) in phrases else line for line in lines]
        boosted.write_text("\n".join(tuned) + "\n", encoding="utf-8")
        return make_zipformer(travel=True, beams=8, hotwords_path=boosted)


def replay_zipformer(model, pcm):
    listener = Listener(model)
    for offset in range(0, len(pcm), FRAME_BYTES):
        frame = pcm[offset:offset + FRAME_BYTES].ljust(FRAME_BYTES, b"\0")
        event = listener.push(frame)
        if event and event[0] == "transcript":
            return event[1].text
    return ""


def replay_complete_zipformer(model, pcm):
    """Decode the retained utterance in one stream without a second VAD cut."""
    samples = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768
    if not samples.size:
        return ""
    peak = np.quantile(np.abs(samples), .98)
    if 0 < peak < .1:
        samples = np.clip(samples * min(3.0, .15 / peak), -1, 1)
    stream = model.create_stream()
    stream.accept_waveform(SAMPLE_RATE, np.pad(samples, (0, SAMPLE_RATE // 2)))
    stream.input_finished()
    while model.is_ready(stream):
        model.decode_stream(stream)
    return model.get_result(stream).strip()


@dataclass
class Recognition:
    text: str
    pcm: bytes
    voiced_frames: int
    speech_end_ms: float | None = None
    endpoint_ms: float | None = None
    finalize_ms: float | None = None


class Voice:
    def __init__(self, use_reference=True, policy_words=()):
        self.asr = make_zipformer()
        self.travel_asr = self.asr
        self.travel_retry_asr = None
        if (ASR_PATH / "bpe.vocab").is_file():
            with TemporaryDirectory() as directory:
                hints = Path(directory) / "travel_hotwords.txt"
                hints.write_text("\n".join(policy_hotword_lines(policy_words)) + "\n", encoding="utf-8")
                self.travel_asr = make_zipformer(travel=True, hotwords_path=hints)
                self.travel_retry_asr = make_zipformer_retry(hints)
        self.whisper = WhisperModel(
            str(WHISPER_PATH), device="cpu", compute_type="int8", cpu_threads=4, local_files_only=True,
        )
        self.tts = TTS(model_dir=TTS_PATH, auto_download=False, intra_op_num_threads=4)
        self.style = self.tts.get_voice_style("F1")
        self.lock = threading.Lock()
        self.reference = None
        if use_reference and REFERENCE.is_file():
            try:
                self.reference = ReferenceVoice(REFERENCE, self.base_speech(CALIBRATION), self.tts.sample_rate)
            except Exception:
                LOGGER.exception("Reference voice could not be initialized; using the preset voice")

    @property
    def profiles(self):
        return (["reference"] if self.reference else []) + list(self.tts.voice_style_names)

    @lru_cache(maxsize=2)
    def document_recognizers(self, words, travel_policy):
        if self.travel_asr is self.asr:
            return self.asr, None
        if not words:
            return (self.travel_asr, self.travel_retry_asr) if travel_policy else (self.asr, None)
        with TemporaryDirectory() as directory:
            hints = Path(directory) / "travel_hotwords.txt"
            lines = policy_hotword_lines(words) if travel_policy else [f"{word} :1.5" for word in words]
            hints.write_text("\n".join(lines) + "\n", encoding="utf-8")
            return make_zipformer(travel=True, hotwords_path=hints), make_zipformer_retry(hints) if travel_policy else None

    @lru_cache(maxsize=12)
    def voice_style(self, profile):
        return self.tts.get_voice_style(profile)

    def base_speech(self, text, profile=None, speed=1.05):
        style = self.voice_style(profile) if profile and profile != "reference" else self.style
        wave, _ = self.tts.synthesize(text, voice_style=style, lang="ko", speed=speed, total_steps=5)
        return np.asarray(wave, dtype=np.float32).reshape(-1)

    def transcribe(self, pcm, hotwords=None):
        samples = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768
        segments, _ = self.whisper.transcribe(
            samples, language="ko", beam_size=1, temperature=0.0,
            condition_on_previous_text=False, without_timestamps=True, hotwords=hotwords,
        )
        return " ".join(
            segment.text.strip() for segment in segments
            if segment.avg_logprob >= -0.9 and segment.no_speech_prob < 0.65
        )

    @lru_cache(maxsize=128)
    def speak(self, text, profile=None, speed=1.05):
        started = perf_counter()
        with self.lock:
            acquired = perf_counter()
            wav = self.base_speech(text, profile, speed)
            base_done = perf_counter()
            sample_rate = self.tts.sample_rate
            if self.reference and profile in (None, "reference"):
                wav = self.reference.convert(wav, sample_rate)
                sample_rate = REFERENCE_RATE
            converted = perf_counter()
        LOGGER.info("Voice timing: lock_ms=%.1f base_ms=%.1f conversion_ms=%.1f profile=%s",
                    (acquired-started)*1000, (base_done-acquired)*1000,
                    (converted-base_done)*1000, profile or "default")
        samples = (np.clip(wav, -1.0, 1.0) * 32767).astype("<i2").tobytes()
        output = io.BytesIO()
        with wave.open(output, "wb") as audio:
            audio.setparams((1, 2, sample_rate, 0, "NONE", "not compressed"))
            audio.writeframes(samples)
        return base64.b64encode(output.getvalue()).decode("ascii")


class Listener:
    def __init__(self, model):
        self.model = model
        self.detector = webrtcvad.Vad(2)
        self.reset()

    def reset(self):
        self.recent = deque(maxlen=16)
        self.votes = deque(maxlen=4)
        self.recognizer = None
        self.silence = self.frames = 0
        self.partial = ""
        self.pcm = bytearray()
        self.voiced = 0
        self.peak_rms = 0.0
        self.speech_end_ms = None

    def decode(self, frame):
        self.pcm.extend(frame)
        samples = np.frombuffer(frame, dtype="<i2").astype(np.float32) / 32768
        self.recognizer.accept_waveform(SAMPLE_RATE, samples)

    def decode_ready(self):
        while self.model.is_ready(self.recognizer):
            self.model.decode_stream(self.recognizer)
        return self.model.get_result(self.recognizer).strip()

    def push(self, frame, capture_ms=None):
        voiced = self.detector.is_speech(frame, SAMPLE_RATE)
        if voiced and capture_ms is not None:
            samples = np.frombuffer(frame, dtype="<i2").astype(np.float32) / 32768
            rms = float(np.sqrt(np.mean(samples ** 2)))
            self.peak_rms = max(rms, self.peak_rms)
            if rms >= min(.02, max(.0015, self.peak_rms * .08)):
                self.speech_end_ms = capture_ms
        if self.recognizer is None:
            self.recent.append(frame)
            self.votes.append(voiced)
            if sum(self.votes) < 3:
                return None
            self.recognizer = self.model.create_stream()
            self.voiced = sum(self.votes)
            for buffered in self.recent:
                self.decode(buffered)
            self.recent.clear()
            return ("speech_start", None)

        self.decode(frame)
        self.frames += 1
        self.voiced += int(voiced)
        self.silence = 0 if voiced else self.silence + 1
        if self.silence >= HANGOVER_FRAMES or self.frames >= MAX_SPEECH_FRAMES:
            self.recognizer.accept_waveform(SAMPLE_RATE, np.zeros(6400, dtype=np.float32))
            self.recognizer.input_finished()
            finalized = perf_counter()
            text = self.decode_ready()
            endpoint_ms = capture_ms - self.speech_end_ms if capture_ms is not None and self.speech_end_ms is not None else None
            result = Recognition(text, bytes(self.pcm), self.voiced, self.speech_end_ms,
                                 endpoint_ms, (perf_counter() - finalized) * 1000)
            self.reset()
            return ("transcript", result)
        if self.frames % 6 == 0:
            partial = self.decode_ready()
            if partial and partial != self.partial:
                self.partial = partial
                return ("partial", partial)
        return None

