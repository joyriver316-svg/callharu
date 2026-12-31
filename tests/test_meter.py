import unittest
from unittest.mock import AsyncMock
from core.usage.meter import Meter


class MeterTest(unittest.IsolatedAsyncioTestCase):
    async def test_cancelled_prediction(self):
        ws,peer=AsyncMock(),AsyncMock()
        m=Meter(ws)
        await m.start(peer,0,"prediction")
        await m.observe(peer,{"type":"response.created","response":{"id":"r1"}})
        peer.recv.return_value='{"type":"response.done","response":{"id":"r1","status":"cancelled","usage":{"input_tokens":10}}}'
        await m.cancel(peer)
        row=ws.send_json.call_args.args[0]
        self.assertEqual((row["status"],row["source"],row["usage"]["input_tokens"]),("cancelled","prediction",10))
        await m.observe(peer,{"type":"response.done","response":{}})
        self.assertEqual(ws.send_json.await_count,2)

    async def test_missing(self):
        ws,peer=AsyncMock(),AsyncMock()
        meter=Meter(ws)
        await meter.start(peer,1,"turn")
        peer.recv.side_effect=ConnectionError()
        await meter.cancel(peer)
        self.assertEqual(ws.send_json.call_args.args[0]["status"],"unconfirmed")

if __name__=="__main__":
    unittest.main()
