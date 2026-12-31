import json
import unittest
from unittest.mock import MagicMock, patch

from scripts.diagnostics import bench_siliconflow as bench


class BenchmarkTest(unittest.TestCase):
    def test_content_only(self):
        conn = MagicMock()
        response = conn.getresponse.return_value.__enter__.return_value
        response.status = 200
        response.__iter__.return_value = [
            b': ping', b'data: {"choices":[{"delta":{"role":"assistant"}}]}',
            b'data: {"choices":[{"delta":{"reasoning_content":"ignore"}}]}',
            b'data: {"choices":[{"delta":{"content":"2"}}]}',
            b'data: {"choices":[],"usage":{"prompt_tokens":100}}', b'data: [DONE]']
        with patch.object(bench.time, 'perf_counter', side_effect=[1, 1.1, 1.3, 1.5]):
            result = bench.ask(conn, "test-secret", 0)
        self.assertEqual(result["ttft_ms"], 300)
        self.assertEqual(result["total_ms"], 500)
        self.assertTrue(result["correct"])
        self.assertNotIn("test-secret", json.dumps(result))
        body = json.loads(conn.request.call_args.args[2])
        self.assertFalse(body["enable_thinking"])
        self.assertEqual(body["max_tokens"], 1)

    def test_rejection(self):
        conn = MagicMock()
        conn.getresponse.return_value.__enter__.return_value.status = 401
        result = bench.ask(conn, "fake", 0)
        self.assertEqual(result["status"], "HTTP_401")
        self.assertIsNone(result["ttft_ms"])
        self.assertEqual(bench.summarize([result])["valid"], 0)

    def test_percentiles(self):
        rows = [dict(status="ok", correct=i != 1, ttft_ms=i, total_ms=i+2)
                for i in range(1, 25)]
        summary = bench.summarize(rows)
        self.assertEqual(summary["ttft_ms"], {"p50": 12, "p95": 23})
        self.assertEqual(summary["correct"], 23)
