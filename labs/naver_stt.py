"""A bounded, per-utterance CLOVA Speech streaming session."""
import json
import os
import queue
import threading


def configured():
    return bool(os.getenv("NAVER_CLOVA_SPEECH_SECRET"))


class SpeechStream:
    def __init__(self):
        import grpc
        from labs import nest_pb2
        from labs import nest_pb2_grpc
        self.grpc, self.pb = grpc, nest_pb2
        self.queue = queue.Queue(maxsize=1000)
        self.parts = {}
        self.error = None
        self.channel = grpc.secure_channel("clovaspeech-gw.ncloud.com:50051", grpc.ssl_channel_credentials())
        self.stub = nest_pb2_grpc.NestServiceStub(self.channel)
        self.thread = threading.Thread(target=self._receive, daemon=True)
        self.thread.start()

    def _requests(self):
        yield self.pb.NestRequest(type=self.pb.CONFIG, config=self.pb.NestConfig(config=json.dumps({"transcription": {"language": "ko"}})))
        while True:
            chunk = self.queue.get()
            if chunk is None:
                yield self.pb.NestRequest(type=self.pb.DATA, data=self.pb.NestData(chunk=b"", extra_contents='{"seqId":1,"epFlag":true}'))
                return
            yield self.pb.NestRequest(type=self.pb.DATA, data=self.pb.NestData(chunk=chunk, extra_contents='{"seqId":0,"epFlag":false}'))

    def _receive(self):
        try:
            responses = self.stub.recognize(self._requests(), metadata=(("authorization", "Bearer " + os.environ["NAVER_CLOVA_SPEECH_SECRET"]),), timeout=30)
            for response in responses:
                data = json.loads(response.contents)
                if "transcription" in data:
                    item = data["transcription"]
                    self.parts[int(item.get("position", 0))] = item.get("text", "")
                if "recognize" in data and data["recognize"].get("status") not in (None, "Success", "success", "200"):
                    raise RuntimeError("네이버 음성 인식 요청이 거절되었습니다.")
        except Exception:
            self.error = True

    def feed(self, pcm):
        try:
            self.queue.put_nowait(pcm)
        except queue.Full:
            self.error = True
            self.channel.close()

    def finish(self):
        try:
            self.queue.put_nowait(None)
            self.thread.join(8)
            if self.thread.is_alive() or self.error:
                raise RuntimeError("네이버 음성 인식에 실패했습니다.")
            text = ""
            for pos, value in sorted(self.parts.items()):
                text = text[:pos] + value
            return text.strip()
        finally:
            self.channel.close()

    def close(self):
        try:
            self.queue.put_nowait(None)
        except queue.Full:
            pass
        self.channel.close()
