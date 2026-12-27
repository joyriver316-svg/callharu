import io
import json
import sys
import unittest
from unittest.mock import Mock,patch

from portal import callharu_portal as portal


class Model:
    made=0
    def __init__(self,startup_timeout=0):
        Model.made+=1
        self.url,self.token=f'http://127.0.0.1:{Model.made}','t'
        self.process=Mock()
        self.process.poll.return_value=None


class ModelRestartTests(unittest.TestCase):
    """The model server can be killed for memory; the next request must not keep calling its dead address."""
    def setUp(self):
        Model.made=0
        self.speech=portal.Speech()
        answer=lambda req,timeout:io.BytesIO(json.dumps(dict(choices=[dict(message=dict(content=req.full_url))])).encode())
        for p in (patch.dict(sys.modules,{'shared.setup_policy':Mock(LocalModel=Model)}),patch.object(portal,'urlopen',answer)):
            p.start(); self.addCleanup(p.stop)

    def test_running_model_is_kept(self):
        self.speech._complete({}); self.speech._complete({})
        self.assertEqual(Model.made,1)

    def test_exited_model_is_started_again(self):
        self.speech._complete({})
        self.speech.model.process.poll.return_value=-9
        self.speech.model.process.returncode=-9
        with self.assertLogs('portal.callharu_portal','WARNING'):
            self.assertIn(':2/',self.speech._complete({}))
        self.assertEqual(Model.made,2)


if __name__=='__main__':
    unittest.main()
