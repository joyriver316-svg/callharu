"""The timing record of a phone call: kept beside the call, never inside it."""
import asyncio
import os
import unittest
from unittest.mock import patch

from admin import call_timing
from measure import speech
from measure.kat_client import Caller
from measure.report import CHAIN
from measure.stub_server import SECRET, Server

PROJECT = dict(company="측정주차장", category="주차장", greeting="안녕하세요, 측정주차장입니다.",
               notes=[dict(title="요금", kind="요금", text="기본 요금은 30분에 1000원입니다.")])
QUESTION = "기본 요금이 얼마인가요"


async def call(server):
    async with Caller(server.url, SECRET) as line:
        await line.burst(wait=30)
        pressed = await line.press("0000")
        await line.burst(after=pressed, wait=30)
        await asyncio.sleep(.35)
        server.script.append(QUESTION)
        line.say(speech.pcm(QUESTION), 0)
        await line.burst(after=await line.spoken(0), wait=30)
        await asyncio.sleep(.35)


class Timing(unittest.TestCase):
    def one(self):
        speech.ensure([QUESTION])
        with Server() as server:
            pid = server.project(PROJECT)
            asyncio.run(call(server))
            for _ in range(100):
                if server.calls(pid):
                    break
                asyncio.run(asyncio.sleep(.1))
            cid = server.calls(pid)[0]["id"]
            return server.call(pid, cid), server.timing(cid), call_timing.load()

    def test_record(self):
        saved, record, _ = self.one()
        # The transcript carries nothing of the record.
        self.assertEqual({key for turn in saved["turns"] for key in turn} & {name for name, _ in CHAIN}, set())
        self.assertNotIn("speech_end", str(saved))
        heard, said = record["inputs"][0], record["outputs"]
        self.assertEqual([o["kind"] for o in said], ["greeting", "answer"])
        self.assertEqual((said[0]["input"], said[1]["input"]), (None, 0))
        self.assertEqual((heard["kind"], heard["route"], heard["action"], heard["quiet_frames"]), ("voice", "승인 답변", "답함", 28))
        marks = dict(heard, **{k: v for k, v in said[1].items() if k not in ("n", "kind", "input")})
        times = [marks[name] for name, _ in CHAIN if marks.get(name) is not None]
        self.assertEqual(times, sorted(times))
        self.assertGreater(len(times), 10)
        self.assertNotIn(QUESTION, str(record))     # times and names only
        self.assertNotIn("요금", str(record))
        self.assertGreater(record["call"]["saved"], record["call"]["save_start"])

    def test_off(self):
        with patch.dict(os.environ, CG_CALL_TIMING="0"):
            saved, record, everything = self.one()
        self.assertIsNone(record)
        self.assertEqual(everything, {})
        self.assertEqual(saved["turns"][1]["text"], QUESTION.replace(" ", ""))


if __name__ == "__main__":
    unittest.main()
