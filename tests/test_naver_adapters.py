import base64
import os
import unittest
import queue
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs

from voice.tts import naver_voice
from labs.naver_stt import SpeechStream


class NaverVoiceTests(unittest.TestCase):
    def test_wav_request_and_authentication(self):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = b"RIFF\x00\x00\x00\x00WAVEaudio"
        with patch.dict(os.environ, {"NAVER_CLOVA_CLIENT_ID": "id", "NAVER_CLOVA_CLIENT_SECRET": "secret"}), patch("voice.tts.naver_voice.urlopen", return_value=response) as open_url:
            result = naver_voice.speak("안녕하세요", 1.05)
        request = open_url.call_args.args[0]
        self.assertEqual(base64.b64decode(result), b"RIFF\x00\x00\x00\x00WAVEaudio")
        self.assertEqual(parse_qs(request.data.decode())["text"], ["안녕하세요"])
        self.assertEqual(request.get_header("X-ncp-apigw-api-key"), "secret")

    def test_missing_credentials_do_not_send_request(self):
        with patch.dict(os.environ, {}, clear=True), patch("voice.tts.naver_voice.urlopen") as open_url:
            with self.assertRaises(RuntimeError):
                naver_voice.speak("안녕하세요")
            open_url.assert_not_called()

    def test_stt_reassembles_positioned_results(self):
        stream = SpeechStream.__new__(SpeechStream)
        stream.queue = queue.Queue()
        stream.thread = MagicMock()
        stream.thread.is_alive.return_value = False
        stream.channel = MagicMock()
        stream.error = None
        stream.parts = {0: "안녕", 2: "하세요"}
        self.assertEqual(stream.finish(), "안녕하세요")
        stream.channel.close.assert_called_once()

    def test_stt_reports_timeout_and_closes_channel(self):
        stream = SpeechStream.__new__(SpeechStream)
        stream.queue = queue.Queue()
        stream.thread = MagicMock()
        stream.thread.is_alive.return_value = True
        stream.channel = MagicMock()
        stream.error = None
        with self.assertRaises(RuntimeError):
            stream.finish()
        stream.channel.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
