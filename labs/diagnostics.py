"""Local diagnostics for the settings screen."""
from collections import deque
from datetime import datetime, timezone
import json
import logging
from threading import Lock

lock = Lock()


def append(path, event):
    with lock, path.open("a", encoding="utf-8") as file:
        file.write(json.dumps(event, ensure_ascii=False) + "\n")


def recent(path, maximum=2500):
    if not path.is_file():
        return []
    with lock, path.open(encoding="utf-8") as file:
        lines = deque(file, maxlen=maximum)
    records = []
    for line in lines:
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return records


class ServerEvents(logging.Handler):
    def __init__(self, path):
        super().__init__(logging.INFO)
        self.path = path

    def emit(self, record):
        # Receives selected application loggers only. Tracebacks, request
        # bodies, query strings, and model credentials are never copied.
        if record.name == "uvicorn.error" and not record.getMessage().startswith((
            "Started server", "Application startup", "Waiting for application", "Uvicorn running",
            "Local ", "Voice ", "Second-pass ", "Policy ", "Shutting down",
        )):
            return
        try:
            append(self.path, {
                "utc": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
                "level": record.levelname, "component": record.name, "message": record.getMessage(),
            })
        except OSError:
            self.handleError(record)


def lookups(records, limit=100, topic=None):
    grouped = {}
    latest = {}
    ordered = []
    for record in records:
        key = (record.get("call"), record.get("turn"))
        uid = record.get("utterance")
        phase = record.get("phase")
        if phase == "transcript":
            row = {
                "utc": record.get("utc"), "run": record.get("run"), "question": record.get("text"),
                "topic": record.get("topic") or "travel",
                "document": record.get("document"), "zipformer": record.get("zipformer"),
                "zipformer_candidate": record.get("zipformer_candidate") or record.get("zipformer_retry"),
                "whisper": record.get("whisper"), "whisper_called": record.get("rechecked"),
                "naver": record.get("naver"), "stt_provider": record.get("stt_provider", "local"),
                "tts_provider": record.get("tts_provider", "local"),
                "timing": {field: record[field] for field in
                           ("endpoint_ms", "zipformer_finalize_ms", "zipformer_retry_ms", "whisper_ms", "naver_stt_ms")
                           if record.get(field) is not None},
            }
            if topic is None or row['topic'] == topic:
                ordered.append(row)
            latest[key] = row
            if uid is not None:
                grouped[(key, uid)] = row
            continue
        row = grouped.get((key, uid)) if uid is not None else latest.get(key)
        if row is None:
            continue
        if phase == "reply" and "answer" not in row:
            row["answer"] = record.get("text")
            row["sources"] = record.get("sources", [])
            for field in ("intent", "proposal", "booking"):
                if field in record:
                    row[field] = record[field]
            if record.get("server_reply_ms") is not None:
                row["timing"]["server_reply_ms"] = record["server_reply_ms"]
        elif phase == "unheard":
            row["intent"] = "unheard"
            row["answer"] = record.get("text")
        elif phase == "audio_sent":
            row["timing"].setdefault("synthesis_ms", record.get("synthesis_ms"))
        elif phase in {"stt_received", "reply_received", "wav_received", "answer_audio", "preview_audio"}:
            row["timing"].setdefault(phase, record.get("elapsed_ms"))
    return ordered[-limit:][::-1]
