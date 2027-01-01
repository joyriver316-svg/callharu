import json
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from phone.kat import kat_phone as kat
from app.settings import shop_claims


class Call(unittest.IsolatedAsyncioTestCase):
    async def test_private_announcement_only_on_signed_kat_stream(self):
        ws = SimpleNamespace(headers={'x-kat-call-id':'123'}, close=AsyncMock(), accept=AsyncMock(),
                             receive_text=AsyncMock(return_value=json.dumps(dict(event='start', start=dict(
                                 streamSid='sid', customParameters=dict(cb='claim.secret'))))),
                             send_text=AsyncMock(), app=SimpleNamespace(state=SimpleNamespace()))
        with patch.object(kat, 'signed', return_value=False) as signed, \
                patch.object(shop_claims, 'voice_code', return_value='104789') as take, \
                patch.object(kat, 'announce', return_value=bytes(320)) as speak, \
                patch('phone.callback.callback_call.answer', new_callable=AsyncMock) as trial:
            await kat.stream(ws)
            take.assert_not_called()
            signed.return_value = True
            await kat.stream(ws)
            trial.assert_not_called()
            self.assertEqual(take.call_args.args[1:], ('claim.secret', '123'))
            self.assertIn('일, 공, 사, 칠, 팔, 구', speak.call_args.args[0])
            self.assertTrue(ws.send_text.await_count > 0)
